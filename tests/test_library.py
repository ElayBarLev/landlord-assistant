"""Run with a Python that has landlord-library installed (and xlwt, for the old Excel test)."""
import base64, hashlib, io, json, os, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
from PIL import Image, ImageDraw


def snapshot(folder):
    return {str(p): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns, p.stat().st_mode)
            for p in folder.rglob("*") if p.is_file() and not p.is_symlink()} | {
            str(p): (p.stat().st_mtime_ns,) for p in folder.rglob("*") if p.is_dir()}


class Library(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.base = Path(t.name).resolve(); self.docs = self.base / "Documents"; self.vault = self.docs / "My Properties"
        self.vault.mkdir(parents=True); self.out = self.base / "outside"; self.out.mkdir()
        self.env = dict(os.environ, LANDLORD_LIBRARY_HOME=str(self.base / "app"), HOME=str(self.base))

    def cli(self, *args, ok=True):
        r = subprocess.run([sys.executable, "-m", "landlord_library.main", *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr); return r.stdout + r.stderr

    def put(self, name, data):
        p = self.docs / name; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode()); return p

    def setup_lib(self): return self.cli("setup", "--vault", str(self.vault), "--root", str(self.docs), "--no-schedule")

    def choose(self, *lines): (self.vault / "library/folders.txt").write_text("\n".join(lines))

    def cards(self): return sorted((self.vault / "library/cards").rglob("*.md"))

    def card(self, text): return next(c for c in self.cards() if text in c.read_text())

    def scan(self, lines):
        im = Image.new("RGB", (1240, 900), "white"); d = ImageDraw.Draw(im)
        d.text((80, 120), lines, fill="black", font_size=48); b = io.BytesIO(); im.save(b, "PDF", resolution=150); return b.getvalue()

    def test_nothing_is_read_until_chosen_and_originals_never_change(self):
        self.put("Houses/Main St/lease 1998.txt", "Lease of unit 2A, rent 450")
        self.put("Houses/Main St/scan.pdf", self.scan("INSURANCE POLICY 2004"))
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as a: a.writestr("word/document.xml", "<w:p>Roof contract 1999</w:p>")
        self.put("Houses/roof.docx", z.getvalue())
        im = Image.new("RGB", (900, 600), "blue"); ex = im.getexif(); ex[306] = "2011:05:06 10:00:00"
        b = io.BytesIO(); im.save(b, "JPEG", exif=ex); self.put("Houses/photo.jpg", b.getvalue())
        self.put("Private/diary.txt", "secret diary"); before = {k: v for k, v in snapshot(self.docs).items() if "My Properties" not in k and k != str(self.vault)}
        self.setup_lib(); self.assertEqual(self.cards(), [])
        m = (self.vault / "library/MAP.md").read_text(); self.assertIn("Main St", m); self.assertNotIn("rent 450", m)
        self.choose(f"+ {self.docs / 'Houses'}"); self.cli("run"); self.assertEqual(len(self.cards()), 4)
        self.assertIn('taken: "2011-05-06"', self.card("photo.jpg").read_text())
        self.assertIn("Roof contract 1999", self.card("roof.docx").read_text())
        self.assertIn("library/previews/", self.card("scan.pdf").read_text())
        everything = "".join(p.read_text(errors="replace") for p in (self.vault / "library").rglob("*") if p.is_file())
        self.assertNotIn("secret diary", everything)
        self.cli("run"); after = {k: v for k, v in snapshot(self.docs).items() if "My Properties" not in k and k != str(self.vault)}
        self.assertEqual(before, after)

    def test_descriptions_survive_moves_and_reruns(self):
        p = self.put("H/a.txt", "lease text here"); self.setup_lib(); self.choose(f"+ {self.docs}"); self.cli("run")
        c = self.cards()[0]; t = c.read_text().replace('status: "guessed"', "status: described").replace('summary: ""', "summary: Lease of 2A\ntags:\n  - x")
        c.write_text(t + "\nmy note\n"); (self.docs / "New").mkdir(); p.rename(self.docs / "New/b.txt"); self.cli("run")
        t = self.cards()[0].read_text(); self.assertEqual(len(self.cards()), 1)
        for part in ("summary: Lease of 2A", "my note", "  - x", "New/b.txt", 'state: "present"'): self.assertIn(part, t)
        self.assertIn("Lease of 2A", (self.vault / "library/index/general.md").read_text())

    def test_duplicates_share_a_card_and_deleted_is_marked(self):
        a = self.put("a.txt", "same"); self.put("b.txt", "same"); self.setup_lib(); self.choose(f"+ {self.docs}"); self.cli("run")
        self.assertEqual(len(self.cards()), 1); self.assertIn("b.txt", self.cards()[0].read_text())
        a.unlink(); (self.docs / "b.txt").unlink(); self.put("c.txt", "c"); self.cli("run")
        self.assertIn('state: "not found', self.card('"a.txt"').read_text())

    def test_unavailable_drive_does_not_mark_everything_missing(self):
        self.put("a.txt", "x"); self.setup_lib(); self.choose(f"+ {self.docs}"); self.cli("run")
        cfg = json.loads((self.base / "app/config.json").read_text()); cfg["roots"].append(str(self.base / "gone"))
        (self.base / "app/config.json").write_text(json.dumps(cfg)); (self.docs / "a.txt").rename(self.out / "a.txt"); self.cli("run")
        self.assertIn('state: "present"', self.cards()[0].read_text())

    def test_cannot_escape_roots(self):
        (self.out / "x.txt").write_text("outside secret"); self.put("ok.txt", "fine"); os.symlink(self.out, self.docs / "link")
        self.setup_lib(); self.choose(f"+ {self.out}", f"+ {self.docs}/../outside", f"+ {self.docs}"); self.cli("run")
        self.assertEqual(len(self.cards()), 1)

    def test_refuses_to_write_through_links(self):
        self.put("ok.txt", "fine"); self.setup_lib(); self.choose(f"+ {self.docs}")
        os.symlink(self.out, self.vault / "library/cards"); self.cli("run", ok=False); self.assertEqual(list(self.out.iterdir()), [])

    def test_private_names_and_numbers(self):
        self.put("passport scan.txt", "P1234567"); self.put("pay.txt", "card 4111 1111 1111 1111 iban PT50 0002 0123 1234 5678 9015 4 tel 912345678")
        self.setup_lib(); self.choose(f"+ {self.docs}"); self.cli("run"); self.assertEqual(len(self.cards()), 1)
        t = self.cards()[0].read_text(); self.assertNotIn("4111", t); self.assertNotIn("0002 0123", t); self.assertIn("912345678", t)
        self.assertNotIn("passport", (self.vault / "library/MAP.md").read_text())

    def test_bad_files_do_not_stop_it(self):
        self.put("bad.pdf", b"%PDF-1.4 garbage"); self.put("bad.jpg", b"nope"); self.put("bad.docx", b"PK"); self.put("ok.txt", "fine")
        self.setup_lib(); self.choose(f"+ {self.docs}"); self.assertIn("4 new", self.cli("run"))

    def test_folder_with_odd_names(self):
        self.put("חוזים [ישן] & co/חוזה 1995.txt", "שכירות"); self.setup_lib()
        f = self.docs / "חוזים [ישן] & co"; self.assertIn(str(f), (self.vault / "library/MAP.md").read_text())
        self.choose(f"+ {f}"); self.cli("run"); self.assertIn("שכירות", self.cards()[0].read_text())

    def test_windows_folder_of_a_landlord_is_not_system(self):
        self.put("Windows/quote.txt", "new windows"); self.setup_lib(); self.choose(f"+ {self.docs}"); self.cli("run"); self.assertEqual(len(self.cards()), 1)

    def test_exclude_wins_inside_include_and_limit_resumes(self):
        for i in range(5): self.put(f"H/{i}.txt", f"t{i}")
        self.put("H/no/x.txt", "x"); self.setup_lib(); self.choose(f"+ {self.docs}/H", f"- {self.docs}/H/no")
        self.assertIn("3 waiting", self.cli("run", "--limit", "2")); self.cli("run"); self.assertEqual(len(self.cards()), 5)

    def field(self, card, key):
        return json.loads(next(l for l in card.read_text().splitlines() if l.startswith(key + ":")).split(":", 1)[1])

    def test_french_and_german_names_give_building_type_and_date(self):
        self.put("Immeubles/Rue Victor Hugo/Baux/bail Dupont 01.03.2015.txt", "Contrat de location")
        self.put("Immeubles/Rue Victor Hugo/Factures/facture.txt", "Paris, le 12 mars 1998. Facture plomberie")
        self.put("Häuser/Berlin/Mietvertrag Müller.txt", "Berlin, den 3. März 2009")
        self.put("Häuser/Berlin/IMG_1.jpg", self.jpeg())
        self.setup_lib(); self.choose(f"+ {self.docs / 'Immeubles/Rue Victor Hugo'} = Victor Hugo", f"+ {self.docs / 'Häuser/Berlin'} = berlin")
        self.cli("run")
        bail, facture, miet = self.card("bail Dupont"), self.card('"facture.txt"'), self.card("Mietvertrag")
        self.assertEqual([self.field(bail, k) for k in ("building", "type", "date", "status")], ["victor-hugo", "lease", "2015-03-01", "guessed"])
        self.assertEqual([self.field(facture, k) for k in ("type", "date")], ["invoice", "1998-03-12"])
        self.assertEqual([self.field(miet, k) for k in ("building", "type", "date")], ["berlin", "lease", "2009-03-03"])
        self.assertEqual(self.field(self.card("IMG_1"), "type"), "photo")
        queue = (self.vault / "library/queue.md").read_text(); self.assertIn("bail-Dupont", queue); self.assertNotIn("facture", queue)
        self.assertIn("1998-03-12", (self.vault / "library/index/victor-hugo.md").read_text())
        self.assertIn("| victor-hugo |", (self.vault / "library/MAP.md").read_text())

    def test_descriptions_are_never_replaced_by_guesses(self):
        self.put("H/bail 2001.txt", "bail"); self.setup_lib(); self.choose(f"+ {self.docs / 'H'} = h"); self.cli("run")
        c = self.cards()[0]; c.write_text(c.read_text().replace('status: "guessed"', 'status: "described"').replace('type: "lease"', 'type: "letter"'))
        self.choose(f"+ {self.docs / 'H'} = other"); self.cli("run")
        self.assertEqual([self.field(c, k) for k in ("type", "building")], ["letter", "h"])

    def jpeg(self):
        b = io.BytesIO(); Image.new("RGB", (600, 400), "green").save(b, "JPEG"); return b.getvalue()

    def test_spreadsheets_and_old_office_files(self):
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as a:
            a.writestr("xl/sharedStrings.xml", '<sst xmlns="x"><si><t>Loyer</t></si><si><r><t>Dupont</t></r></si></sst>')
            a.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="x"><sheetData><row><c t="s"><v>0</v></c><c t="s"><v>1</v></c>'
                       '<c><v>950.5</v></c></row></sheetData></worksheet>')
        self.put("H/loyers.xlsx", z.getvalue())
        self.put("H/old.doc", (Path(__file__).parent / "sample.doc").read_bytes())
        try:
            import xlwt
            book = xlwt.Workbook(); sheet = book.add_sheet("Mieten"); sheet.write(0, 0, "Miete"); sheet.write(0, 1, 720)
            b = io.BytesIO(); book.save(b); self.put("H/alt.xls", b.getvalue())
        except ImportError:
            pass
        self.setup_lib(); self.choose(f"+ {self.docs}"); self.cli("run")
        self.assertIn("Loyer Dupont 950.5", self.card("loyers.xlsx").read_text())
        self.assertIn("I am a test document", self.card("old.doc").read_text())
        if (self.docs / "H/alt.xls").exists():
            self.assertIn("Miete 720", self.card("alt.xls").read_text())

    def test_french_and_german_id_numbers_are_removed(self):
        self.put("ids.txt", "NIR 2 55 08 14 168 025 38, Steuer-ID 86095742719, IBAN DE89 3704 0044 0532 0130 00, "
                            "Tel 0170 1234567, Ref 12345678901")
        self.setup_lib(); self.choose(f"+ {self.docs}"); self.cli("run"); t = self.cards()[0].read_text()
        for gone in ("168 025", "86095742719", "3704 0044"): self.assertNotIn(gone, t)
        for kept in ("0170 1234567", "12345678901"): self.assertIn(kept, t)

    def test_backup_and_status(self):
        self.put("a.txt", "x"); (self.vault / "HOME.md").write_text("home"); dest = self.base / "cloud"
        self.cli("setup", "--vault", str(self.vault), "--root", str(self.docs), "--no-schedule", "--backup", str(dest))
        self.choose(f"+ {self.docs}"); self.cli("run"); self.assertIn("Backup written", self.cli("backup"))
        zips = list(dest.glob("*.zip")); self.assertEqual(len(zips), 1)
        names = zipfile.ZipFile(zips[0]).namelist(); self.assertIn("HOME.md", names)
        self.assertTrue(any(n.startswith("library/cards/") for n in names)); self.assertFalse(any(n.startswith("library/text/") for n in names))
        out = self.cli("status"); self.assertIn("Last run:", out); self.assertIn("Last backup: 20", out)

    def test_task_definition_is_valid(self):
        from xml.etree import ElementTree
        from landlord_library.main import task_xml
        root = ElementTree.fromstring(task_xml(r"C:\Users\Zoé & co\.local\bin\landlord-library-quiet.exe").encode("utf-16"))
        ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
        self.assertEqual(root.find("t:Settings/t:DisallowStartIfOnBatteries", ns).text, "false")
        self.assertIn("Zoé & co", root.find("t:Actions/t:Exec/t:Command", ns).text)


class Originals(unittest.TestCase):
    setUp, cli, put, setup_lib, choose, scan = Library.setUp, Library.cli, Library.put, Library.setup_lib, Library.choose, Library.scan

    def start(self):
        p = subprocess.Popen([sys.executable, "-m", "landlord_library.main", "originals"], env=self.env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(lambda: (p.stdin.close(), p.wait(timeout=30), p.stdout.close(), p.stderr.close()))
        self.proc, self.n = p, 0
        r = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        self.assertEqual(r["result"]["protocolVersion"], "2025-06-18")
        self.proc.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')

    def rpc(self, method, params=None):
        self.n += 1
        self.proc.stdin.write((json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n").encode())
        self.proc.stdin.flush(); return json.loads(self.proc.stdout.readline())

    def tool(self, name, **args):
        r = self.rpc("tools/call", {"name": name, "arguments": args})["result"]; return r["isError"], r["content"]

    def test_reads_only_approved_folders_and_cannot_write(self):
        lease = self.put("Biens/Rue A/bail Martin.txt", "Loyer 800 EUR, IBAN FR76 3000 6000 0112 3456 7890 189")
        self.put("Biens/Rue A/scan.pdf", self.scan("ETAT DES LIEUX"))
        secret = self.put("Perso/journal.txt", "secret"); self.put("Biens/Rue A/passeport.txt", "P123")
        (self.out / "x.txt").write_text("outside"); os.symlink(self.out, self.docs / "Biens/link")
        self.setup_lib(); self.choose(f"+ {self.docs / 'Biens'} = rue-a"); before = snapshot(self.docs)
        self.start()
        names = [t["name"] for t in self.rpc("tools/list")["result"]["tools"]]
        self.assertEqual(sorted(names), ["find_originals", "list_folder", "read_original", "view_page"])
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in self.rpc("tools/list")["result"]["tools"]))
        failed, content = self.tool("find_originals", words="martin")
        self.assertFalse(failed); self.assertIn("bail Martin.txt", content[0]["text"])
        failed, content = self.tool("read_original", path=str(lease))
        self.assertFalse(failed); self.assertIn("Loyer 800", content[0]["text"]); self.assertNotIn("3000 6000", content[0]["text"])
        failed, content = self.tool("view_page", path=str(self.docs / "Biens/Rue A/scan.pdf"))
        self.assertFalse(failed); self.assertEqual(content[1]["mimeType"], "image/jpeg"); base64.b64decode(content[1]["data"])
        for path in (secret, self.docs / "Biens/link/x.txt", self.docs / "Biens/Rue A/passeport.txt", self.docs / "Biens/Rue A/../../Perso/journal.txt"):
            failed, content = self.tool("read_original", path=str(path)); self.assertTrue(failed, path)
        failed, content = self.tool("list_folder", path=str(self.docs / "Biens/Rue A"))
        self.assertIn("bail Martin.txt", content[0]["text"]); self.assertNotIn("passeport", content[0]["text"])
        self.assertTrue(self.tool("write_file", path=str(lease), content="x")[0])
        failed, content = self.tool("find_originals", query="martin"); self.assertTrue(failed); self.assertIn("words", content[0]["text"])
        self.assertIn("error", self.rpc("server/discover"))
        self.assertEqual(before, snapshot(self.docs))

    def test_approval_takes_effect_without_restart(self):
        f = self.put("Later/a.txt", "hello"); self.setup_lib(); self.start()
        self.assertTrue(self.tool("read_original", path=str(f))[0])
        self.choose(f"+ {self.docs / 'Later'}"); self.assertFalse(self.tool("read_original", path=str(f))[0])


unittest.main()
