#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p dist
python3 - <<'PY'
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
root = next(Path(".").glob("*.sdPlugin"))
with ZipFile("dist/GoogleHome.zip", "w", ZIP_DEFLATED) as z:
    z.write(root)
    for path in sorted((root / "icons").glob("*.svg")):
        z.write(path)
    for name in ("manifest.json", "launch", "plugin.py", "discovery.py", "inspector.html",
                 "control.svg", "control.png", "control@2x.png",
                 "icon.svg", "icon.png", "icon@2x.png"):
        z.write(root / name)
PY
