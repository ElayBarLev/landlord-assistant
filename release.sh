#!/usr/bin/env bash
# Publish a change: ./release.sh "what changed"
# Checks everything, raises the version, commits, tags and pushes. Pushes nothing if a check fails.
set -euo pipefail
cd "$(dirname "$0")"
msg=${1:?usage: ./release.sh \"what changed\"}
[ "$(git branch --show-current)" = main ] || { echo "Switch to main first"; exit 1; }
git fetch -q --tags origin
git merge-base --is-ancestor origin/main HEAD || { echo "Run git pull first"; exit 1; }
claude plugin validate .
claude plugin validate plugins/landlord
python3 tests/test_ledger.py
[ -x .venv/bin/python ] || { python3 -m venv .venv && .venv/bin/pip install -q -e librarian; }
.venv/bin/python tests/test_library.py
m=plugins/landlord/.claude-plugin/plugin.json
v=$(python3 - "$m" <<'P'
import json, re, subprocess, sys
p = sys.argv[1]; d = json.load(open(p))
# Count from the highest published version, so undoing a change still moves forward.
# A version set by hand in plugin.json above every tag (for example 1.2.0) is used as it is.
tags = subprocess.run(["git", "tag", "-l", "v*"], capture_output=True, text=True, check=True).stdout.split()
top = max([tuple(map(int, t.lstrip("v").split("."))) for t in tags] or [(0, 0, 0)])
here = tuple(map(int, d["version"].split(".")))
a, b, c = here if here > top else (top[0], top[1], top[2] + 1)
d["version"] = v = f"{a}.{b}.{c}"
open(p, "w").write(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
# The library program and the setup script carry the same version, so the setup installs this exact release.
for path, pattern, value in [("librarian/pyproject.toml", r'(?m)^version = "[^"]*"', f'version = "{v}"'),
                             ("setup/install.ps1", r"\$Version = '[^']*'", f"$Version = 'v{v}'")]:
    text = open(path, encoding="utf-8").read()
    new, n = re.subn(pattern, lambda _: value, text, count=1)
    assert n == 1, path
    open(path, "w", encoding="utf-8").write(new)
print(v)
P
)
git add -A
git commit -q --allow-empty -m "$msg (v$v)"  # empty when the version was already set by hand
git tag "v$v"
git push -q --atomic origin main "v$v"
echo "Published v$v"
