# Scripts

Run these from the portfolio folder. Ctr+Shift+V to format README in VSCode**

**Make a slow scanned PDF fast** (puts the original in `~/pdf-backups/` first):
```
python3 scripts/optimize-pdf.py "Some Magazine.pdf"
python3 scripts/optimize-pdf.py "Some Magazine.pdf" --check
```
`--check` only reports whether the PDF needs it.

**Make thumbnails** for every entry in `data.js` (skips ones that already exist):
```
python3 scripts/make-thumbs.py
python3 scripts/make-thumbs.py --force
python3 scripts/make-thumbs.py entry-id
```

**Update the asset list** after adding or removing images in an entry's `assets/games/<game>` folder (the entry needs `screenshots: "assets/games/<game>"` in `data.js`):
```
python3 scripts/make-screenshots.py
```
For `console: "SNES"` entries, `label.png` (or `.jpg`/`.jpeg`) goes on the 3D cartridge, and the box comes from `box.glb` (below) or, failing that, a flat `boxart.png`. Click either one for a full screen view you can rotate (click outside it or press Esc to close). Clicking a listed image opens it full screen the same way. Every other image is listed under them with its filename.

## Build a 3D box

Put the scans in `assets/games/<game>/` and run `python3 scripts/make-box.py` (or add the folder path for just one game). It writes `box.glb` and refreshes the asset list. It picks the format from the files:

- **`Box Front`, `Box Back`, `Box Spine`** (upright scans of each face; the spine sets the depth): the standard box, e.g. Terranigma. Optional `box.json`: `{"depth": 0.25, "inset": 3}`.
- **`Box Front` and `Box Back` only** (flat unfolded scans of the whole box): the faces are detected and saved to `box.json`, e.g. Earthbound, Super Puyo Puyo 2. Check with `python3 scripts/boxpanels.py assets/games/<game> --preview /tmp/panels`; if an edge is off, edit `box.json` by hand (it is only re-detected when missing).

Options: `--size` (texture width, default 1280), `--quality` (JPEG, default 86).

`scripts/snes-viewer/` holds the cartridge model and the viewer code (adapted from `snes-viewer/`).
