#!/usr/bin/env python3
"""Build a 3D box (box.glb) for a game from its box scans.

Usage: python3 scripts/make-box.py                       (every SNES-style folder in assets/games/ that has box scans)
       python3 scripts/make-box.py assets/games/terranigma
       [--size 1280]   width in pixels the front panel gets in the texture (default 1280)

Standard format - just drop three upright scans in assets/games/<game>/ (no config needed):
  Box Front.jpg   the front face
  Box Back.jpg    the back face
  Box Spine.jpg   the long edge of the box (title, logo), used for the top and the bottom;
                  its height relative to its width sets the box's depth.
The two short sides have no scan, so they get a flat colour sampled from the spine.
Optional box.json next to them: {"depth": 0.25} (box depth as a fraction of its height, overrides the spine)
                                {"inset": 3}    (pixels trimmed from every scan edge, default 3)

Special case - a die-cut scan (Earthbound, Super Puyo Puyo 2): drop the two flat scans as Box Front.jpg and
Box Back.jpg with no Box Spine.jpg. scripts/boxpanels.py finds the six faces and writes box.json (run automatically
when box.json is missing; run it yourself with --preview to check, and hand-edit box.json if an edge is off).
box.json is a "panels" map that says where each face sits inside the two scans. Rectangles are [file, x0, y0, x1, y1] in scan pixels, upright as they appear in the scan:
front/back/left/right have the top of the box at the top, "top" is the lid panel hinged above the back face,
"bottom" is the panel hinged below the front face. Box proportions come from the panel sizes.

  { "panels": {
      "front":  ["Box Front.jpg",   35, 1106, 2510, 5580],
      "right":  ["Box Front.jpg", 2512, 1106, 3195, 5580],
      "bottom": ["Box Front.jpg",   35, 5580, 2510, 6280],
      "back":   ["Box Back.jpg",    14, 1141, 2493, 5600],
      "left":   ["Box Back.jpg",  2495, 1141, 3162, 5600],
      "top":    ["Box Back.jpg",    14,  441, 2493, 1141] } }

Writes box.glb next to the scans, then refreshes assets/games/manifest.json.
"""
import argparse, io, json, struct, subprocess, sys
from pathlib import Path
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent.parent
GAMES = ROOT / "assets" / "games"
INSET = 14        # die-cut scans: pixels trimmed from every panel edge (creases, scanner bed)
STD_INSET = 3     # standard scans: same, but they are already cropped to the face
GUTTER = 8        # atlas padding between panels (px)
NEED = ("front", "back", "left", "right", "top", "bottom")


def sub(a, b): return [a[i] - b[i] for i in range(3)]
def cross(a, b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def dot(a, b): return sum(x * y for x, y in zip(a, b))


def find_scan(folder, stem):
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.stem.lower() == stem and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            return f
    return None


def open_rgb(path):
    return Image.open(path).convert("RGB")


def die_cut_panels(folder, spec):
    scans = {}

    def crop(key):
        name, x0, y0, x1, y1 = spec["panels"][key]
        if name not in scans:
            p = folder / name
            if not p.is_file():
                sys.exit(f"{folder.name}: scan not found: {name}")
            scans[name] = open_rgb(p)
        return scans[name].crop((x0 + INSET, y0 + INSET, x1 - INSET, y1 - INSET))

    raw = {k: crop(k) for k in NEED}
    W = (raw["front"].width + raw["back"].width + raw["top"].width + raw["bottom"].width) / 4
    H = (raw["front"].height + raw["back"].height + raw["left"].height + raw["right"].height) / 4
    D = (raw["left"].width + raw["right"].width + raw["top"].height + raw["bottom"].height) / 4
    return raw, (W, H, D)


def standard_panels(folder, spec):
    files = {k: find_scan(folder, "box " + k) for k in ("front", "back", "spine")}
    missing = [f"Box {k.title()}.jpg" for k, v in files.items() if not v]
    if missing:
        sys.exit(f"{folder.name}: missing {', '.join(missing)}")
    inset = spec.get("inset", STD_INSET)
    img = {}
    for k, f in files.items():
        im = open_rgb(f)
        img[k] = im.crop((inset, inset, im.width - inset, im.height - inset)) if inset else im
    front, back, spine = img["front"], img["back"], img["spine"]
    W = (front.width + back.width) / 2
    H = (front.height + back.height) / 2
    D = H * spec["depth"] if "depth" in spec else spine.height * W / spine.width
    # flat colour for the sides nobody scanned: median of the spine's middle band (its printed background)
    band = spine.crop((spine.width // 4, spine.height // 8, spine.width * 3 // 4, spine.height * 3 // 8)).resize((1, 1), Image.BOX)
    side = Image.new("RGB", (8, 8), band.getpixel((0, 0)))
    return {"front": front, "back": back, "top": spine, "bottom": spine, "left": side, "right": side}, (W, H, D)


def build_atlas(folder, spec, size):
    raw, (W, H, D) = die_cut_panels(folder, spec) if "panels" in spec else standard_panels(folder, spec)
    s = size / W
    pw, ph, pd = round(W * s), round(H * s), round(D * s)
    sizes = {"front": (pw, ph), "back": (pw, ph), "right": (pd, ph), "left": (pd, ph), "top": (pw, pd), "bottom": (pw, pd)}
    places = {"front": (0, 0), "back": (pw + GUTTER, 0), "right": (2 * pw + 2 * GUTTER, 0),
              "left": (2 * pw + pd + 3 * GUTTER, 0), "top": (0, ph + GUTTER), "bottom": (pw + GUTTER, ph + GUTTER)}
    aw = 2 * pw + 2 * pd + 3 * GUTTER
    ah = ph + pd + GUTTER
    atlas = Image.new("RGB", (aw, ah), (255, 255, 255))
    rects = {}
    g = GUTTER // 2
    for k in NEED:
        w, h = sizes[k]
        x, y = places[k]
        img = raw[k].resize((w, h), Image.LANCZOS)
        atlas.paste(img, (x, y))
        # smear the outermost pixel row/column into the gutter so mipmapping doesn't pull in white
        atlas.paste(img.crop((0, 0, 1, h)).resize((g, h)), (x - g, y))
        atlas.paste(img.crop((w - 1, 0, w, h)).resize((g, h)), (x + w, y))
        atlas.paste(img.crop((0, 0, w, 1)).resize((w, g)), (x, y - g))
        atlas.paste(img.crop((0, h - 1, w, h)).resize((w, g)), (x, y + h))
        rects[k] = (x, y, w, h)
    return atlas, rects, (W, H, D)


def build_glb(atlas, rects, dims, quality):
    W, H, D = dims
    k = 1.0 / H
    hx, hy, hz = W * k / 2, 0.5, D * k / 2
    aw, ah = atlas.size

    # face: (normal, top-left, top-right, bottom-left, bottom-right) as seen from outside, upright in the scan
    faces = {
        "front":  ((0, 0, 1),  (-hx, hy, hz),  (hx, hy, hz),   (-hx, -hy, hz),  (hx, -hy, hz)),
        "back":   ((0, 0, -1), (hx, hy, -hz),  (-hx, hy, -hz), (hx, -hy, -hz),  (-hx, -hy, -hz)),
        "right":  ((1, 0, 0),  (hx, hy, hz),   (hx, hy, -hz),  (hx, -hy, hz),   (hx, -hy, -hz)),
        "left":   ((-1, 0, 0), (-hx, hy, -hz), (-hx, hy, hz),  (-hx, -hy, -hz), (-hx, -hy, hz)),
        "top":    ((0, 1, 0),  (hx, hy, hz),   (-hx, hy, hz),  (hx, hy, -hz),   (-hx, hy, -hz)),
        "bottom": ((0, -1, 0), (-hx, -hy, hz), (hx, -hy, hz),  (-hx, -hy, -hz), (hx, -hy, -hz)),
    }
    pos, nor, uv, idx = [], [], [], []
    for name, (n, tl, tr, bl, br) in faces.items():
        x, y, w, h = rects[name]
        e = 0.5  # half-pixel inset so edges sample inside the panel
        u0, u1 = (x + e) / aw, (x + w - e) / aw
        v0, v1 = (y + e) / ah, (y + h - e) / ah
        base = len(pos)
        for p, (u, v) in ((tl, (u0, v0)), (tr, (u1, v0)), (bl, (u0, v1)), (br, (u1, v1))):
            pos.append(p); nor.append(n); uv.append((u, v))
        tris = [(0, 2, 3), (0, 3, 1)]
        if dot(cross(sub(bl, tl), sub(br, tl)), n) < 0:  # keep triangles counter-clockwise seen from outside
            tris = [(0, 3, 2), (0, 1, 3)]
        for t in tris:
            idx.extend(base + i for i in t)

    jpg = io.BytesIO()
    atlas.save(jpg, "JPEG", quality=quality, optimize=True, subsampling=2)
    jpg = jpg.getvalue()

    def pad(b, c=b"\0"): return b + c * (-len(b) % 4)
    b_pos = b"".join(struct.pack("<3f", *p) for p in pos)
    b_nor = b"".join(struct.pack("<3f", *n) for n in nor)
    b_uv = b"".join(struct.pack("<2f", *t) for t in uv)
    b_idx = pad(b"".join(struct.pack("<H", i) for i in idx))
    parts = [b_pos, b_nor, b_uv, b_idx, pad(jpg)]
    offs, o = [], 0
    for p in parts:
        offs.append(o); o += len(p)
    binary = b"".join(parts)

    gltf = {
        "asset": {"version": "2.0", "generator": "scripts/make-box.py"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "box"}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2}, "indices": 3, "material": 0}]}],
        "materials": [{"name": "box", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0.0, "roughnessFactor": 0.85}}],
        "textures": [{"sampler": 0, "source": 0}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "images": [{"bufferView": 4, "mimeType": "image/jpeg"}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": offs[0], "byteLength": len(b_pos), "target": 34962},
            {"buffer": 0, "byteOffset": offs[1], "byteLength": len(b_nor), "target": 34962},
            {"buffer": 0, "byteOffset": offs[2], "byteLength": len(b_uv), "target": 34962},
            {"buffer": 0, "byteOffset": offs[3], "byteLength": len(idx) * 2, "target": 34963},
            {"buffer": 0, "byteOffset": offs[4], "byteLength": len(jpg)},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3",
             "min": [-hx, -hy, -hz], "max": [hx, hy, hz]},
            {"bufferView": 1, "componentType": 5126, "count": len(nor), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": len(uv), "type": "VEC2"},
            {"bufferView": 3, "componentType": 5123, "count": len(idx), "type": "SCALAR"},
        ],
    }
    js = pad(json.dumps(gltf, separators=(",", ":")).encode(), b" ")
    total = 12 + 8 + len(js) + 8 + len(binary)
    return (struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js +
            struct.pack("<I4s", len(binary), b"BIN\0") + binary)


def main():
    ap = argparse.ArgumentParser(description="Build box.glb from flat box scans listed in box.json.")
    ap.add_argument("folder", nargs="*", help="game folder(s), default: every assets/games/* with a box.json")
    ap.add_argument("--size", type=int, default=1280, help="front panel width in the texture (default 1280)")
    ap.add_argument("--quality", type=int, default=86, help="texture JPEG quality (default 86)")
    args = ap.parse_args()

    def has_scans(d):
        return (d / "box.json").is_file() or all(find_scan(d, "box " + k) for k in ("front", "back"))

    folders = [Path(f).resolve() for f in args.folder] or sorted(d for d in GAMES.iterdir() if d.is_dir() and has_scans(d))
    if not folders:
        sys.exit("no game folder in assets/games/ has Box Front/Back scans (see the top of this file)")
    for folder in folders:
        cfg = folder / "box.json"
        if not cfg.is_file() and not find_scan(folder, "box spine") and (folder / "Box Front.jpg").is_file() and (folder / "Box Back.jpg").is_file():
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import boxpanels
            boxpanels.process(folder, None)
        spec = json.loads(cfg.read_text(encoding="utf-8")) if cfg.is_file() else {}
        missing = [k for k in NEED if k not in spec.get("panels", {})] if "panels" in spec else []
        if missing:
            sys.exit(f"{cfg}: missing panels: {', '.join(missing)}")
        atlas, rects, dims = build_atlas(folder, spec, args.size)
        glb = build_glb(atlas, rects, dims, args.quality)
        (folder / "box.glb").write_bytes(glb)
        W, H, D = dims
        print(f"{folder.name}: box.glb {len(glb) / 1e6:.1f} MB, atlas {atlas.width}x{atlas.height}, proportions W:H:D = {W / H:.3f}:1:{D / H:.3f}")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make-screenshots.py")], check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
