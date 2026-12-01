"""Read one file and return its text, a small preview and basic facts. Opens originals read-only."""
import html
import io
import multiprocessing
import os
import re
import shutil
import struct
import subprocess
import zipfile
from email import message_from_binary_file, policy
from pathlib import Path
from xml.etree import ElementTree

PDF = {".pdf"}
IMAGE = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif", ".webp", ".heic", ".heif"}
OFFICE = {".docx": r"word/document\.xml", ".pptx": r"ppt/slides/slide\d+\.xml", ".odt": r"content\.xml", ".ods": r"content\.xml"}
SHEET = {".xlsx", ".xlsm"}
OLD_OFFICE = {".doc", ".xls"}
TEXT = {".txt", ".csv", ".md", ".htm", ".html", ".rtf"}
NAME_ONLY = {".ppt", ".msg", ".dwg", ".pages", ".numbers", ".wpd", ".wps", ".mdb", ".accdb"}
MAIL = {".eml"}
KNOWN = PDF | IMAGE | set(OFFICE) | SHEET | OLD_OFFICE | TEXT | NAME_ONLY | MAIL
MAX_TEXT, MAX_BYTES, PREVIEW = 200_000, 200_000_000, 1100
MAX_XML = 50_000_000


def kind(path):
    ext = Path(path).suffix.lower()
    if ext in PDF:
        return "pdf"
    if ext in IMAGE:
        return "image"
    return "document"


def jpeg(image, size=PREVIEW):
    image = image.convert("RGB")
    image.thumbnail((size, size))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=72)
    return out.getvalue()


def tesseract():
    """Tesseract's Windows installer does not add itself to PATH, so look where it installs too."""
    found = shutil.which("tesseract")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base and os.path.isfile(candidate := os.path.join(base, "Tesseract-OCR", "tesseract.exe")):
            return candidate
    return None


def ocr(data, languages, tessdata=None):
    program = tesseract()
    if not program:
        return ""
    command = [program, "stdin", "stdout", "-l", languages]
    if tessdata and all(Path(tessdata, f"{name}.traineddata").is_file() for name in languages.split("+")):
        command[1:1] = ["--tessdata-dir", str(tessdata)]
    try:
        result = subprocess.run(command, input=data, capture_output=True, timeout=120,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.decode("utf-8", "replace") if result.returncode == 0 else ""


def strip_tags(text):
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    return html.unescape(re.sub(r"<[^>]+>", " ", text))


def gray_png(image):
    buffer = io.BytesIO()
    image.convert("L").save(buffer, "PNG")
    return buffer.getvalue()


def read_pdf(path, languages, tessdata):
    import pypdfium2
    out = {"text": "", "previews": [], "pages": 0}
    with open(path, "rb") as handle:
        document = pypdfium2.PdfDocument(handle)
        out["pages"] = len(document)
        for number in range(len(document)):
            if len(out["text"]) > MAX_TEXT:
                break
            page = document[number].get_textpage().get_text_bounded()
            if page.strip():
                out["text"] += f"\n[page {number + 1}]\n{page}"
        if len(re.sub(r"\[page \d+\]|\s", "", out["text"])) < 40 * min(out["pages"], 3):
            for number in range(min(out["pages"], 3)):
                page = document[number]
                image = page.render(scale=min(2.5, 2400 / max(page.get_size()))).to_pil()
                out["previews"].append(jpeg(image.copy()))
                words = ocr(gray_png(image), languages, tessdata)
                if words.strip():
                    out["text"] += f"\n[page {number + 1}, read by OCR]\n{words}"
    return out


def read_image(path, languages, tessdata):
    from PIL import Image, ImageOps
    if Path(path).suffix.lower() in (".heic", ".heif"):
        import pillow_heif
        pillow_heif.register_heif_opener()
    out = {"text": "", "previews": []}
    with Image.open(path) as image:
        exif = image.getexif()
        taken = exif.get_ifd(0x8769).get(36867) or exif.get(306)
        if taken:
            match = re.match(r"(\d{4}):(\d\d):(\d\d)", str(taken))
            out["taken"] = "-".join(match.groups()) if match else ""
        try:
            gps = exif.get_ifd(0x8825)
            if gps:
                def degrees(value, ref):
                    d, m, s = (float(x) for x in value)
                    return round((d + m / 60 + s / 3600) * (-1 if ref in ("S", "W") else 1), 5)
                out["place"] = f"{degrees(gps[2], gps[1])}, {degrees(gps[4], gps[3])}"
        except (KeyError, ValueError, TypeError, ZeroDivisionError):
            pass
        image = ImageOps.exif_transpose(image)
        out["previews"].append(jpeg(image.copy()))
        image.thumbnail((2400, 2400))
        data = gray_png(image)
    out["text"] = ocr(data, languages, tessdata)
    return out


def read_office(path):
    text, size = [], 0
    with zipfile.ZipFile(path) as archive:
        for item in archive.infolist():
            if re.fullmatch(OFFICE[Path(path).suffix.lower()], item.filename):
                size += item.file_size
                if size > MAX_XML:
                    break
                text.append(strip_tags(re.sub(r"</(w:p|a:p|text:p|table:table-row)>", "\n", archive.read(item).decode("utf-8", "replace"))))
    return {"text": "\n".join(text)}


def local(tag):
    return tag.rsplit("}", 1)[-1]


def read_xlsx(path):
    """Every sheet, row by row, with numbers as well as text."""
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if sum(archive.getinfo(n).file_size for n in names if n.startswith("xl/")) > MAX_XML:
            return {"note": "spreadsheet too large to read"}
        shared = []
        if "xl/sharedStrings.xml" in names:
            for item in ElementTree.fromstring(archive.read("xl/sharedStrings.xml")):
                shared.append("".join(t.text or "" for t in item.iter() if local(t.tag) == "t"))
        sheets = sorted((n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                        key=lambda n: int(re.search(r"(\d+)\.xml$", n)[1]))
        lines, size = [], 0
        for number, name in enumerate(sheets, 1):
            lines.append(f"[sheet {number}]")
            for row in ElementTree.fromstring(archive.read(name)).iter():
                if local(row.tag) != "row":
                    continue
                cells = []
                for cell in row:
                    if local(cell.tag) != "c":
                        continue
                    kind_, value = cell.get("t"), None
                    for part in cell:
                        if local(part.tag) == "v":
                            value = part.text or ""
                        elif local(part.tag) == "is":
                            value = "".join(t.text or "" for t in part.iter() if local(t.tag) == "t")
                    if value is None:
                        continue
                    if kind_ == "s" and value.isdigit() and int(value) < len(shared):
                        value = shared[int(value)]
                    cells.append(value.strip())
                if any(cells):
                    lines.append("\t".join(cells))
                    size += len(lines[-1])
                if size > MAX_TEXT:
                    return {"text": "\n".join(lines)}
    return {"text": "\n".join(lines)}


def read_xls(path):
    import xlrd
    book = xlrd.open_workbook(path, on_demand=True)
    lines, size = [], 0
    try:
        for sheet in book.sheets():
            lines.append(f"[sheet {sheet.name}]")
            for row in range(sheet.nrows):
                cells = []
                for cell in sheet.row(row):
                    value = cell.value
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        try:
                            value = xlrd.xldate.xldate_as_datetime(value, book.datemode).strftime("%Y-%m-%d")
                        except (ValueError, OverflowError):
                            pass
                    elif isinstance(value, float) and value.is_integer():
                        value = int(value)
                    cells.append(str(value).strip())
                if any(cells):
                    lines.append("\t".join(cells))
                    size += len(lines[-1])
                if size > MAX_TEXT:
                    return {"text": "\n".join(lines)}
    finally:
        book.release_resources()
    return {"text": "\n".join(lines)}


def read_doc(path):
    """Word 97-2003: follow the piece table, so text comes out in order."""
    import olefile
    with olefile.OleFileIO(str(path)) as ole:
        word = ole.openstream("WordDocument").read()
        if len(word) < 0x01AA or struct.unpack_from("<H", word, 0)[0] != 0xA5EC:
            return {"note": "old Word format not readable"}
        flags = struct.unpack_from("<H", word, 0x0A)[0]
        if flags & 0x0100:
            return {"note": "protected by a password"}
        table = ole.openstream("1Table" if flags & 0x0200 else "0Table").read()
    fc_clx, lcb_clx = struct.unpack_from("<II", word, 0x01A2)
    clx, pos = table[fc_clx:fc_clx + lcb_clx], 0
    while pos < len(clx) and clx[pos] == 1:
        pos += 3 + struct.unpack_from("<H", clx, pos + 1)[0]
    if pos >= len(clx) or clx[pos] != 2:
        return {"note": "old Word format not readable"}
    size = struct.unpack_from("<I", clx, pos + 1)[0]
    plc = clx[pos + 5:pos + 5 + size]
    count = (size - 4) // 12
    cps = struct.unpack_from(f"<{count + 1}I", plc, 0)
    parts, total = [], 0
    for i in range(count):
        fc = struct.unpack_from("<I", plc, 4 * (count + 1) + 8 * i + 2)[0]
        chars = max(0, cps[i + 1] - cps[i])
        if fc & 0x40000000:
            start = (fc & ~0x40000000) // 2
            parts.append(word[start:start + chars].decode("cp1252", "replace"))
        else:
            parts.append(word[fc:fc + 2 * chars].decode("utf-16-le", "replace"))
        total += chars
        if total > MAX_TEXT:
            break
    text = re.sub(r"\x13[^\x14\x15]*\x14?|\x15", "", "".join(parts))
    return {"text": re.sub(r"[\r\x07\x0b\x0c]", "\n", text)}


def read_text(path):
    with open(path, "rb") as handle:
        raw = handle.read(MAX_TEXT * 2)
    text = raw.decode("latin-1")
    for encoding in ("utf-8-sig", "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    ext = Path(path).suffix.lower()
    if ext in (".htm", ".html"):
        text = strip_tags(text)
    elif ext == ".rtf":
        text = re.sub(r"\\'[0-9a-f]{2}|\\[a-z]+-?\d* ?|[{}]", "", text)
    return {"text": text}


def read_mail(path):
    with open(path, "rb") as handle:
        message = message_from_binary_file(handle, policy=policy.default)
    body = message.get_body(preferencelist=("plain", "html"))
    text = body.get_content() if body else ""
    if body and body.get_content_type() == "text/html":
        text = strip_tags(text)
    head = "\n".join(f"{name}: {message[name]}" for name in ("From", "To", "Date", "Subject") if message[name])
    return {"text": f"{head}\n\n{text}"}


def extract(path, languages, tessdata=None):
    ext = Path(path).suffix.lower()
    if ext in PDF:
        return read_pdf(path, languages, tessdata)
    if ext in IMAGE:
        return read_image(path, languages, tessdata)
    if ext in OFFICE:
        return read_office(path)
    if ext in SHEET:
        return read_xlsx(path)
    if ext == ".xls":
        return read_xls(path)
    if ext == ".doc":
        return read_doc(path)
    if ext in TEXT:
        return read_text(path)
    if ext in MAIL:
        return read_mail(path)
    return {"note": "this file type is listed by name only"}


def page_image(path, page):
    """One page of a PDF, or an image, as a JPEG that is readable on screen."""
    ext = Path(path).suffix.lower()
    if ext in PDF:
        import pypdfium2
        with open(path, "rb") as handle:
            document = pypdfium2.PdfDocument(handle)
            if not 1 <= page <= len(document):
                return {"error": f"this document has {len(document)} pages"}
            sheet = document[page - 1]
            image = sheet.render(scale=min(2.5, 1800 / max(sheet.get_size()))).to_pil()
            return {"image": jpeg(image, 1600), "pages": len(document)}
    if ext in IMAGE:
        from PIL import Image, ImageOps
        if ext in (".heic", ".heif"):
            import pillow_heif
            pillow_heif.register_heif_opener()
        with Image.open(path) as image:
            return {"image": jpeg(ImageOps.exif_transpose(image), 1600), "pages": 1}
    return {"error": "only PDFs and images have pages to show"}


def _serve(pipe, languages, tessdata):
    while (request := pipe.recv()) is not None:
        action, path, *more = request
        try:
            pipe.send(extract(path, languages, tessdata) if action == "read" else page_image(path, *more))
        except Exception as error:  # a bad file must not stop the run
            pipe.send({"error": f"{type(error).__name__}: {error}"[:200]})


class Reader:
    """Reads files in a helper process, so a damaged file can be skipped instead of stopping everything."""

    def __init__(self, languages="eng", timeout=300, tessdata=None):
        self.languages, self.timeout, self.tessdata, self.process = languages, timeout, tessdata, None

    def ask(self, *request):
        if self.process is None or not self.process.is_alive():
            context = multiprocessing.get_context("spawn")
            self.pipe, child = context.Pipe()
            self.process = context.Process(target=_serve, args=(child, self.languages, self.tessdata), daemon=True)
            self.process.start()
            child.close()
        try:
            self.pipe.send(request)
            if self.pipe.poll(self.timeout):
                return self.pipe.recv()
            problem = "took too long"
        except (EOFError, OSError):
            problem = "damaged file"
        self.close()
        return {"error": problem}

    def read(self, path):
        return self.ask("read", str(path))

    def page(self, path, page):
        return self.ask("page", str(path), page)

    def close(self):
        if self.process:
            self.process.kill()
            self.process.join()
            self.pipe.close()
            self.process = None
