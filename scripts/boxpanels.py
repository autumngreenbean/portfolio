#!/usr/bin/env python3
"""Find the six faces of a die-cut box in its two flat scans and write box.json for make-box.py.

Usage: python3 scripts/boxpanels.py assets/games/puyopuyo2          (writes box.json, prints the rectangles)
       python3 scripts/boxpanels.py assets/games/puyopuyo2 --preview /tmp/panels   (also saves checking images)
       python3 scripts/boxpanels.py                                  (every game folder with Box Front/Back but no Box Spine)

Works for the standard SNES retail box template (Earthbound and Super Puyo Puyo 2 are two examples): Box Front.jpg
holds the front face with the right side strip beside it and the bottom face below; Box Back.jpg holds the back face
with the left side strip beside it and the top lid above. The faces are found from landmarks that survive different
art: the cardboard showing above the front and below the back, the fold creases, and the edge between a face and
its side strip. Always look at the --preview images, and hand-edit box.json if an edge is off by more than a few
pixels (make-box.py trims 14px off every edge, so small errors do not show).
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent.parent
GAMES = ROOT / "assets" / "games"
S = 4  # analysis scale: 1/4 of the scan


def load(path):
    im = Image.open(path).convert("RGB")
    a = np.asarray(im.resize((im.width // S, im.height // S), Image.BOX)).astype(float)
    return im, a


def runs(mask):
    out, s = [], None
    for i, v in enumerate(mask):
        if v and s is None:
            s = i
        elif not v and s is not None:
            out.append((s, i)); s = None
    if s is not None:
        out.append((s, len(mask)))
    return out


def cardboard_rows(a):
    """Row runs (1/4 px) where the middle of the scan is bare grey cardboard."""
    lo, hi = int(a.shape[1] * .3), int(a.shape[1] * .55)
    b = a[:, lo:hi]
    mx, mn = b.max(2), b.min(2)
    card = ((mx - mn) / (mx + 1) < .14) & (mx < 215) & (mx > 120)
    merged = []
    for s, e in runs(card.mean(1) > .5):
        if merged and s - merged[-1][1] <= 15:  # a fold line inside the cardboard doesn't end it
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    return merged


def row_creases(g, x0, x1, k=3, t=2.0):
    """Per row: how consistently a thin horizontal line (a fold) crosses columns x0..x1."""
    c = g[k:-k, x0:x1] - .5 * (g[:-2 * k, x0:x1] + g[2 * k:, x0:x1])
    sc = np.zeros(g.shape[0])
    sc[k:-k] = np.abs((c > t).mean(1) - (c < -t).mean(1))
    return sc


def col_edges(g, y0, y1, k=3, t=3.0):
    """Per column: how consistently a vertical edge runs through rows y0..y1."""
    c = g[y0:y1, 2 * k:] - g[y0:y1, :-2 * k]
    sc = np.zeros(g.shape[1])
    sc[k:-k] = np.abs((c > t).mean(0) - (c < -t).mean(0))
    return sc


def peak(sc, lo, hi):
    """Centre of the strongest feature in sc[lo:hi] (a fold shows up as a pair of edges, so average the top ones)."""
    lo, hi = max(0, int(lo)), min(len(sc), int(hi))
    w = sc[lo:hi]
    if not len(w) or w.max() <= 0:
        sys.exit("could not find a fold/edge where one was expected; hand-write box.json")
    idx = np.nonzero(w >= w.max() * .93)[0]
    return lo + int(round(idx.mean()))


def panel_left(a, y0, y1):
    """First column that isn't scanner-bed white, measured in the strip y0..y1."""
    b = a[y0:y1].min(2).mean(0)
    cols = np.nonzero(b < 235)[0]
    return int(cols[0]) if len(cols) else 0


def detect(front_path, back_path):
    fim, fa = load(front_path)
    bim, ba = load(back_path)
    fg, bg = fa.mean(2), ba.mean(2)
    Hs = fa.shape[0]

    # --- front scan: front face (+ bottom face below it, right side strip beside it)
    top = [r for r in cardboard_rows(fa) if r[0] < Hs * .05]
    if not top:
        sys.exit("Box Front: no bare cardboard above the front face; is this the die-cut template? (hand-write box.json)")
    fy0 = max(top, key=lambda r: r[1] - r[0])[1]
    cx0, cx1 = int(fa.shape[1] * .03), int(fa.shape[1] * .72)
    fsc = row_creases(fg, cx0, cx1)
    fy1 = peak(fsc, fy0 + .645 * Hs, fy0 + .685 * Hs)
    fy2 = peak(fsc, fy1 + .093 * Hs, fy1 + .117 * Hs)
    H, D = fy1 - fy0, fy2 - fy1
    esc = col_edges(fg, fy0 + int(H * .1), fy1 - int(H * .1))
    fx0 = panel_left(fa, fy0 + 20, fy0 + 120)
    fx1 = peak(esc, fa.shape[1] * .70, fa.shape[1] * .86)

    # --- back scan: back face (+ top lid above it, left side strip beside it)
    bot = [r for r in cardboard_rows(ba) if r[1] > ba.shape[0] * .95]
    if not bot:
        sys.exit("Box Back: no bare cardboard below the back face; is this the die-cut template? (hand-write box.json)")
    by1 = min(r[0] for r in bot)
    bsc = row_creases(bg, int(ba.shape[1] * .03), int(ba.shape[1] * .72))
    by0 = peak(bsc, by1 - H - .012 * Hs, by1 - H + .012 * Hs)
    bly = peak(bsc, by0 - D - .012 * Hs, by0 - D + .012 * Hs)
    besc = col_edges(bg, by0 + int(H * .1), by1 - int(H * .1))
    bx0 = panel_left(ba, by0 + 20, by0 + 120)
    bx1 = peak(besc, ba.shape[1] * .70, ba.shape[1] * .86)

    # right edge of the side strips: scanner white again, or the scan's edge
    def strip_end(a, x1, y0, y1):
        col = a[y0:y1, x1 + 4:].min(2).mean(0)
        # the first long run of pure scanner white after the strip ends the strip
        for s, e in runs(col >= 238):
            if e - s > 6 and s > 20:
                return x1 + 4 + s
        return a.shape[1]

    fx2 = strip_end(fa, fx1, fy0 + 20, fy1 - 20)
    bx2 = strip_end(ba, bx1, by0 + 20, by1 - 20)

    f = lambda *v: [int(x * S) for x in v]
    return {
        "front":  ["Box Front.jpg"] + f(fx0, fy0, fx1, fy1),
        "right":  ["Box Front.jpg"] + f(fx1, fy0, fx2, fy1),
        "bottom": ["Box Front.jpg"] + f(fx0, fy1, fx1, fy2),
        "back":   ["Box Back.jpg"] + f(bx0, by0, bx1, by1),
        "left":   ["Box Back.jpg"] + f(bx1, by0, bx2, by1),
        "top":    ["Box Back.jpg"] + f(bx0, bly, bx1, by0),
    }, {"Box Front.jpg": fim, "Box Back.jpg": bim}


COLORS = {"front": "#ff3b30", "right": "#34c759", "bottom": "#007aff", "back": "#ff3b30",
          "left": "#34c759", "top": "#af52de"}


def preview(panels, scans, out_dir, name):
    out_dir.mkdir(parents=True, exist_ok=True)
    for scan, im in scans.items():
        sm = im.copy()
        sm.thumbnail((900, 1800))
        k = sm.width / im.width
        d = ImageDraw.Draw(sm)
        for face, (file, x0, y0, x1, y1) in panels.items():
            if file != scan:
                continue
            d.rectangle([x0 * k, y0 * k, x1 * k, y1 * k], outline=COLORS[face], width=3)
            d.text((x0 * k + 6, y0 * k + 4), face, fill=COLORS[face])
        p = out_dir / f"{name}-{scan.split()[1].split('.')[0].lower()}.png"
        sm.save(p)
        print("  preview:", p)


def process(folder, preview_dir):
    front, back = folder / "Box Front.jpg", folder / "Box Back.jpg"
    for p in (front, back):
        if not p.is_file():
            sys.exit(f"{folder.name}: {p.name} not found")
    panels, scans = detect(front, back)
    cfg = folder / "box.json"
    old = json.loads(cfg.read_text(encoding="utf-8")) if cfg.is_file() else {}
    old["panels"] = panels
    cfg.write_text("{\n  \"panels\": {\n" + ",\n".join(f"    {json.dumps(k)}: {json.dumps(v)}" for k, v in panels.items()) + "\n  }\n}\n", encoding="utf-8")
    print(f"{folder.name}: wrote {cfg.relative_to(ROOT)}")
    for k, v in panels.items():
        print(f"  {k:7s} {v[0]}  x {v[1]}..{v[3]}  y {v[2]}..{v[4]}")
    if preview_dir:
        preview(panels, scans, preview_dir, folder.name)


def main():
    ap = argparse.ArgumentParser(description="Detect die-cut box faces and write box.json.")
    ap.add_argument("folder", nargs="*")
    ap.add_argument("--preview", metavar="DIR", help="also save images of the scans with the faces outlined")
    args = ap.parse_args()
    if args.folder:
        folders = [Path(f).resolve() for f in args.folder]
    else:
        folders = sorted(d for d in GAMES.iterdir() if d.is_dir() and (d / "Box Front.jpg").is_file()
                         and (d / "Box Back.jpg").is_file() and not (d / "Box Spine.jpg").is_file())
    if not folders:
        sys.exit("no game folder with Box Front/Back scans and no Box Spine")
    for folder in folders:
        process(folder, Path(args.preview) if args.preview else None)


if __name__ == "__main__":
    main()
