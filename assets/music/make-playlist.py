#!/usr/bin/env python3
"""Download the Spotify playlist named in data.js's PLAYER and write its playlist.json.

Usage: python3 assets/music/make-playlist.py [update] [--force] [--prune] [--dry-run]
Does nothing for type 'song' except check the mp3 exists. For type 'playlist' it downloads
to assets/music/playlists/<id>/ with spotdl (pipx install spotdl; needs ffmpeg) unless that
folder already has mp3s (--force re-downloads), then rebuilds playlist.json, which is what
the site's player reads. Commit the folder afterwards.

update: re-reads the playlist from Spotify, downloads only the songs you don't have yet,
renames files to match the new order, and rewrites playlist.json. Songs removed from the
playlist are listed; --prune deletes their files. --dry-run only prints what it would do.
"""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

MUSIC = Path(__file__).resolve().parent
ROOT = MUSIC.parent.parent
TEMPLATE = "{list-position} - {artists} - {title}.{output-ext}"
SONG_TEMPLATE = "{artists} - {title}.{output-ext}"


def player():
    src = (ROOT / "data.js").read_text(encoding="utf-8")
    block = src.split("const PLAYER = {", 1)[1].split("};", 1)[0]
    block = "\n".join(l for l in block.splitlines() if not l.strip().startswith("//"))
    field = lambda k: (re.search(r"\b%s:\s*'([^']*)'" % k, block) or [None, None])[1]
    return field("type"), field("source")


def position(p):
    m = re.match(r"(\d+)", p.name)
    return (int(m.group(1)) if m else 0, p.name)


def spotdl():
    exe = shutil.which("spotdl")
    if not exe:
        sys.exit("spotdl not found. Install it with: pipx install spotdl")
    return exe


# `spotdl save` re-fetches every track one by one (minutes for a big playlist); this only reads the list.
LIST_SONGS = """
import json, sys
from spotdl.utils.config import DEFAULT_CONFIG
from spotdl.types.options import SpotifyOptions
from spotdl.utils.spotify import SpotifyClient
from spotdl.utils.search import get_simple_songs
SpotifyClient.init(**{k: DEFAULT_CONFIG[k] for k in SpotifyOptions.__annotations__ if k in DEFAULT_CONFIG})
songs = get_simple_songs([sys.argv[1]])
data = [{"name": s.name, "artists": s.artists, "song_id": s.song_id, "url": s.url} for s in songs]
json.dump(data, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
"""


def fetch_songs(exe, url):
    try:
        with open(exe, "rb") as f:
            first = f.readline().decode("utf-8", "replace")
        python = first[2:].split() if first.startswith("#!") else [sys.executable]
    except OSError:
        python = [sys.executable]
    print("Reading the playlist from Spotify (about 10 seconds)...", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "songs.json"
        subprocess.run(python + ["-c", LIST_SONGS, url, str(out)], check=True)
        return json.loads(out.read_text(encoding="utf-8"))


def strip_position(name):
    return re.sub(r"^(?:_new\d+_)?(?:\d+ - )?", "", name)


def norm(text):
    return re.sub(r"[\W_]+", "", text.casefold())


def song_key(song):
    artists = song.get("artists") or [song.get("artist", "")]
    return norm(", ".join(artists) + " " + song["name"])


def read_ids(folder):
    try:
        return json.loads((folder / "playlist.json").read_text(encoding="utf-8")).get("ids", {})
    except (OSError, ValueError):
        return {}


def write_manifest(folder, tracks, ids):
    ids = {i: f for i, f in ids.items() if f in tracks}
    (folder / "playlist.json").write_text(json.dumps({"tracks": tracks, "ids": ids}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {folder.relative_to(ROOT)}/playlist.json ({len(tracks)} tracks)")


def update(url, folder, prune, dry_run):
    exe = spotdl()
    songs = fetch_songs(exe, url)
    if not songs:
        sys.exit("spotdl returned an empty playlist, not touching anything")

    files = {p.name for p in folder.glob("*.mp3")}
    ids = read_ids(folder)
    by_name = {norm(strip_position(f)[:-4]): f for f in files}

    plan, claimed = [], set()
    for s in songs:
        f = ids.get(s["song_id"])
        if f not in files:
            f = by_name.get(song_key(s))
        if f in claimed:
            f = None
        if f:
            claimed.add(f)
        plan.append([s, f])

    new = [(s, f) for s, f in plan if f is None]
    print(f"{len(songs)} songs in playlist, {len(songs) - len(new)} already downloaded, {len(new)} to download")
    for s, _ in new:
        print(f"  to download: {', '.join(s.get('artists') or [])} - {s['name']}")
    for f in sorted(files - {f for _, f in plan if f}):
        print(f"  file not matched to any playlist song: {f}")
    if dry_run:
        return

    with tempfile.TemporaryDirectory() as tmp:
        for n, entry in enumerate(plan):
            s, f = entry
            if f is not None:
                continue
            dest = Path(tmp) / str(n)
            dest.mkdir()
            print(f"downloading: {', '.join(s.get('artists') or [])} - {s['name']}")
            r = subprocess.run([exe, "download", s["url"], "--output", str(dest / SONG_TEMPLATE)])
            got = list(dest.glob("*.mp3"))
            if r.returncode != 0 or not got:
                print("  failed, skipping")
                continue
            keep = f"_new{n}_{got[0].name}"
            shutil.move(str(got[0]), folder / keep)
            entry[1] = keep
            claimed.add(keep)

    plan = [(s, f) for s, f in plan if f]
    # two passes so a reorder never overwrites a file that hasn't moved yet
    staged = []
    for n, (s, f) in enumerate(plan, 1):
        final = f"{n} - {strip_position(f)}"
        tmp_name = f"_ren{n}.mp3"
        (folder / f).rename(folder / tmp_name)
        staged.append((s, tmp_name, final))
    tracks, new_ids = [], {}
    for s, tmp_name, final in staged:
        (folder / tmp_name).rename(folder / final)
        tracks.append(final)
        new_ids[s["song_id"]] = final

    stale = sorted(files - claimed)
    for f in stale:
        if prune:
            (folder / f).unlink()
        print(("removed: " if prune else "no longer in playlist (use --prune to delete): ") + f)
    write_manifest(folder, tracks, new_ids)


def main():
    args = sys.argv[1:]
    force = "--force" in args
    kind, source = player()
    if kind == "song":
        if not (MUSIC / source).is_file():
            sys.exit(f"assets/music/{source} not found")
        print(f"song: assets/music/{source} OK, nothing to do")
        return
    if kind != "playlist":
        sys.exit(f"PLAYER.type must be 'song' or 'playlist', got {kind!r}")

    m = re.search(r"playlist[/:]([A-Za-z0-9]+)", source or "")
    if not m:
        sys.exit(f"not a Spotify playlist link: {source!r}")
    url = f"https://open.spotify.com/playlist/{m.group(1)}"
    folder = MUSIC / "playlists" / m.group(1)

    if "update" in args and list(folder.glob("*.mp3")):
        update(url, folder, "--prune" in args, "--dry-run" in args)
        return

    if force or not list(folder.glob("*.mp3")):
        folder.mkdir(parents=True, exist_ok=True)
        subprocess.run([spotdl(), "download", url, "--output", str(folder / TEMPLATE)], check=True)
    else:
        print(f"{folder.relative_to(ROOT)} already has mp3s (use 'update' to sync changes, --force to re-download)")

    tracks = [p.name for p in sorted(folder.glob("*.mp3"), key=position)]
    if not tracks:
        sys.exit(f"no mp3s in {folder}")
    write_manifest(folder, tracks, read_ids(folder))


if __name__ == "__main__":
    main()
