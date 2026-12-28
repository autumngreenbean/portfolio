#!/usr/bin/env python3
"""Make a scanned PDF in pdfs/ fast to page through in the viewer.

Usage: python3 scripts/optimize-pdf.py "Some Magazine.pdf"
       python3 scripts/optimize-pdf.py "Some Magazine.pdf" --check     (just report, change nothing)

pdf.js decodes JPEG 2000 / JBIG2 / masked 300 dpi scans (typical of Internet Archive PDFs) very slowly.
This re-renders every page to one plain JPEG (130 dpi) and rebuilds the PDF, which decodes almost instantly.
The original is copied to ~/pdf-backups/ first. The rebuilt PDF has no hidden text layer.
Needs: Ghostscript (gs), poppler (pdfinfo, pdfimages), Pillow.
"""
import argparse, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKUP_DIR = Path.home() / "pdf-backups"
SAMPLE_PAGES = 40
SLOW_ENCODINGS = {"jpx", "jbig2"}
MAX_IMAGE_HEIGHT = 2000


def die(msg):
    sys.exit(f"error: {msg}")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def mb(path):
    return Path(path).stat().st_size / (1 << 20)


def find_pdf(folder, name):
    pdfs = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".pdf")
    for cand in (name, name + ".pdf"):
        if (folder / cand).is_file():
            return folder / cand
    lower = [p for p in pdfs if p.name.lower() in (name.lower(), name.lower() + ".pdf")]
    if lower:
        return lower[0]
    listing = "\n  ".join(p.name for p in pdfs) or "(none)"
    die(f'no "{name}" in {folder}\nPDFs there:\n  {listing}')


def page_count(pdf):
    m = re.search(r"^Pages:\s+(\d+)", run(["pdfinfo", str(pdf)]).stdout, re.M)
    if not m:
        die("couldn't read the page count (is it a valid PDF?)")
    return int(m.group(1))


def diagnose(pdf):
    """Returns (slow, reasons) from the first few pages' image encodings and sizes."""
    out = run(["pdfimages", "-list", "-f", "1", "-l", str(SAMPLE_PAGES), str(pdf)]).stdout.splitlines()[2:]
    encs, masks, tallest = set(), 0, 0
    for line in out:
        p = line.split()
        if len(p) < 9:
            continue
        if p[2] == "smask":
            masks += 1
        encs.add(p[8])
        tallest = max(tallest, int(p[4]))
    reasons = []
    for e in sorted(encs & SLOW_ENCODINGS):
        reasons.append(f"{e.upper()} images (slow to decode in the browser)")
    if masks:
        reasons.append("separate mask layers")
    if tallest > MAX_IMAGE_HEIGHT:
        reasons.append(f"very large page images ({tallest}px tall)")
    return bool(reasons), reasons, sorted(encs), tallest


def render_pages(pdf, pages, dpi, tmp):
    """Render with gs in parallel chunks; returns PNG paths in page order."""
    workers = max(1, (os.cpu_count() or 2) - 2)
    size = -(-pages // workers)
    chunks = [(i, s, min(s + size - 1, pages)) for i, s in enumerate(range(1, pages + 1, size))]

    def job(c):
        i, a, b = c
        r = run(["gs", "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=png16m", f"-r{dpi}",
                 "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4", f"-dFirstPage={a}", f"-dLastPage={b}",
                 f"-sOutputFile={tmp}/c{i:03d}_%04d.png", str(pdf)])
        if r.returncode:
            die(f"Ghostscript failed on pages {a}-{b}:\n{r.stderr.strip()}")

    print(f"Rendering {pages} pages at {dpi} dpi ({len(chunks)} parallel jobs)...")
    with ThreadPoolExecutor(len(chunks)) as ex:
        list(ex.map(job, chunks))
    files = sorted(Path(tmp).glob("c*_*.png"))
    if len(files) != pages:
        die(f"expected {pages} rendered pages, got {len(files)}")
    return files


def build_pdf(files, out, dpi, quality):
    from PIL import Image
    ims = [Image.open(f).convert("RGB") for f in files]
    try:
        ims[0].save(out, save_all=True, append_images=ims[1:], resolution=float(dpi),
                    quality=quality, optimize=True, subsampling=2)
    finally:
        for im in ims:
            im.close()


def main():
    ap = argparse.ArgumentParser(description="Flatten a scanned PDF in pdfs/ so it pages quickly in the viewer.")
    ap.add_argument("name", help='PDF file name inside pdfs/, e.g. "Famitsu_0555_Aug_06_1999.pdf"')
    ap.add_argument("--check", action="store_true", help="only report whether it needs optimizing")
    ap.add_argument("--force", action="store_true", help="rebuild even if it already looks fast")
    ap.add_argument("--dpi", type=int, default=130, help="page resolution (default 130)")
    ap.add_argument("--quality", type=int, default=48, help="starting JPEG quality (default 48)")
    ap.add_argument("--max-mb", type=float, default=48, help="shrink quality until the file is under this (default 48; GitHub warns at 50)")
    ap.add_argument("--dir", default=str(ROOT / "pdfs"), help=argparse.SUPPRESS)
    args = ap.parse_args()

    missing = [t for t in ("gs", "pdfinfo", "pdfimages") if not shutil.which(t)]
    if missing:
        die("missing tools: " + ", ".join(missing) + " (install ghostscript and poppler-utils)")
    try:
        import PIL  # noqa: F401
    except ImportError:
        die("Pillow is required: pip install pillow")

    pdf = find_pdf(Path(args.dir), args.name)
    pages = page_count(pdf)
    slow, reasons, encs, tallest = diagnose(pdf)
    print(f"{pdf.name}: {pages} pages, {mb(pdf):.1f} MB, image types: {', '.join(encs) or 'none'}")
    if slow:
        print("Looks slow because of: " + "; ".join(reasons))
    else:
        print("Looks fine already (plain JPEG-style images, reasonable size).")
    if args.check:
        return
    if not slow and not args.force:
        print("Nothing to do. Use --force to rebuild anyway.")
        return

    BACKUP_DIR.mkdir(exist_ok=True)
    backup = BACKUP_DIR / pdf.name
    if backup.exists():
        backup = BACKUP_DIR / f"{pdf.stem}.{time.strftime('%Y%m%d-%H%M%S')}{pdf.suffix}"
    shutil.copy2(pdf, backup)
    print(f"Backed up original to {backup}")

    with tempfile.TemporaryDirectory(prefix="optimize-pdf-") as tmp:
        files = render_pages(pdf, pages, args.dpi, tmp)
        out = Path(tmp) / "out.pdf"
        quality = args.quality
        while True:
            print(f"Building PDF at JPEG quality {quality}...")
            build_pdf(files, out, args.dpi, quality)
            if mb(out) <= args.max_mb or quality <= 30:
                break
            print(f"  {mb(out):.1f} MB is over {args.max_mb:g} MB, retrying lower")
            quality -= 4
        shutil.copyfile(out, pdf.with_suffix(".pdf.tmp"))
    os.replace(pdf.with_suffix(".pdf.tmp"), pdf)
    print(f"Done: {pdf.name} is now {mb(pdf):.1f} MB (was {mb(backup):.1f} MB).")
    if mb(pdf) > 50:
        print("Warning: over 50 MB, GitHub will warn on push. Try --dpi 110 or --quality 40.")


if __name__ == "__main__":
    main()
