#!/usr/bin/env python3
"""Build assets/thumbs/<id>.webp for every entry in index.html's MAGAZINES list.

Usage: python3 scripts/make-thumbs.py [--force] [id ...]
Skips thumbs that already exist unless --force. Needs Pillow and pdftoppm (poppler).
Sources, in order: assets/covers/<id>.jpg, PDF page 1, READMEOW.png, archive.org cover.
"""
import io, re, subprocess, sys, urllib.parse, urllib.request
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "thumbs"
WIDTH = 480
QUALITY = 78


def entries():
    src = (ROOT / "index.html").read_text(encoding="utf-8")
    block = src.split("const MAGAZINES = [", 1)[1].split("\n  ];", 1)[0]
    block = "\n".join(l for l in block.splitlines() if not l.strip().startswith("//"))
    for obj in re.findall(r"\{[^{}]*\}", block):
        field = lambda k: (re.search(r'\b%s:\s*"([^"]*)"' % k, obj) or [None, None])[1]
        if field("id"):
            yield {"id": field("id"), "type": field("type"), "pdf": field("pdfUrl"), "html": field("htmlPath")}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "portfolio-thumbs/1.0"})
    return urllib.request.urlopen(req, timeout=30).read()


def source_image(e):
    cover = ROOT / "assets" / "covers" / f"{e['id']}.jpg"
    if cover.exists():
        return Image.open(cover)
    if e["type"] == "pdf":
        pdf = ROOT / urllib.parse.unquote(e["pdf"])
        png = subprocess.run(
            ["pdftoppm", "-f", "1", "-l", "1", "-png", "-scale-to-x", str(WIDTH * 2), "-scale-to-y", "-1", str(pdf)],
            check=True, capture_output=True).stdout
        return Image.open(io.BytesIO(png))
    if e["type"] == "html":
        return Image.open(ROOT / "assets" / "READMEOW.png")
    id_ = urllib.parse.quote(e["id"])
    for url in (f"https://archive.org/download/{id_}/page/cover_w600_h600.jpg", f"https://archive.org/services/img/{id_}"):
        try:
            return Image.open(io.BytesIO(fetch(url)))
        except Exception:
            continue
    raise RuntimeError("no cover found")


def main():
    args = sys.argv[1:]
    force = "--force" in args
    only = {a for a in args if not a.startswith("--")}
    OUT.mkdir(parents=True, exist_ok=True)
    for e in entries():
        if only and e["id"] not in only:
            continue
        dest = OUT / f"{e['id']}.webp"
        if dest.exists() and not force:
            print(f"skip  {e['id']}")
            continue
        try:
            img = source_image(e).convert("RGB")
            img.thumbnail((WIDTH, WIDTH * 2), Image.LANCZOS)
            img.save(dest, "WEBP", quality=QUALITY, method=6)
            print(f"ok    {e['id']}  {img.width}x{img.height}  {dest.stat().st_size // 1024} KB")
        except Exception as ex:
            print(f"FAIL  {e['id']}: {ex}")


main()
