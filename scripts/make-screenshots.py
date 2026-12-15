#!/usr/bin/env python3
"""Write assets/screenshots/manifest.json: {folder: [filenames]} for every `screenshots:` folder in index.html's MAGAZINES list.

Usage: python3 scripts/make-screenshots.py
Static hosting can't list directories, so index.html reads this manifest instead.
"""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"}

src = (ROOT / "index.html").read_text(encoding="utf-8")
block = src.split("const MAGAZINES = [", 1)[1].split("\n  ];", 1)[0]
block = "\n".join(l for l in block.splitlines() if not l.strip().startswith("//"))
manifest = {}
for folder in re.findall(r'\bscreenshots:\s*"([^"]*)"', block):
    d = ROOT / folder
    files = sorted((f.name for f in d.iterdir() if f.suffix.lower() in EXTS), key=str.lower) if d.is_dir() else []
    if files:
        manifest[folder] = files
    print(f"{len(files):3d}  {folder}")

out = ROOT / "assets" / "screenshots" / "manifest.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
