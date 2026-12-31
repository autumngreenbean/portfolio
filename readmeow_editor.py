#!/usr/bin/env python3
"""Edit READMEOW in the browser, styled by the real READMEOW.html.

Usage:
    python3 readmeow_editor.py /path/to/portfolio     (the gh-pages checkout)
    python3 readmeow_editor.py                        (from inside that folder)

Formatting: highlight text, then Ctrl/Cmd + B, I, U, K (link), Shift+X (strike)
or \\ (clear). Enter makes a line break.

Saving writes READMEOW.json and READMEOW-terminal.json in that folder. The first
time you save formatting the page can't display, it asks to update READMEOW.html.
The script never runs git, so you review and commit the changes yourself.
Previous versions are copied to ~/.readmeow-backups/. Standard library only.
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
import time
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PAGE = "READMEOW.html"
FILES = {"page": "READMEOW.json", "terminal": "READMEOW-terminal.json"}
BOOT_MARKER = "Promise.all(["   # where READMEOW.html starts loading the live page
BACKUPS = Path.home() / ".readmeow-backups"
TOKEN = secrets.token_urlsafe(24)

# Small changes that let READMEOW.html show <b> <i> <u> <s> (and links in "now playing").
# Each entry: (original text in the page, replacement)
UNESCAPE = r".replace(/&lt;(\/?)(b|i|u|s)&gt;/gi, '<$1$2>')"
PATCHES = [
    ("const md = s => esc(s)", "const md = s => esc(s)" + UNESCAPE),
    ('<div class="out">${esc(d.playing)}</div>', '<div class="out">${md(d.playing)}</div>'),
    ("each(d.favorites, fav)", "each(d.favorites, x => fav(x)" + UNESCAPE + ")"),
]


class NeedsPatch(Exception):
    pass


def patch(html):
    for old, new in PATCHES:
        if new in html:
            continue
        if old not in html:
            raise ValueError(f"{PAGE} has changed: could not find '{old}'")
        html = html.replace(old, new, 1)
    return html


def uses_formatting(page, terminal):
    tag = re.compile(r"</?[bius]>", re.I)
    prose = [page.get(k, "") for k in ("intro", "updated", "about")] + page.get("favorites", [])
    for reply in terminal.get("eggs", {}).values():
        prose += reply if isinstance(reply, list) else [reply]
    playing = page.get("playing", "")
    return (any(tag.search(str(t)) for t in prose + [playing])
            or bool(re.search(r"<br|\]\((https?://|\.?/|[\w-]+/)", playing)))

EDITOR = r"""
<style>
  .ed { display: block; width: 100%; margin: 0; padding: 1px 4px; font: inherit; letter-spacing: inherit;
        line-height: inherit; color: inherit; background: transparent; border: 1px dashed currentColor;
        border-radius: 0; resize: none; overflow: hidden; }
  .ed:focus { outline: 2px solid #ffb000; border-color: transparent; }
  .ed::placeholder { color: inherit; opacity: .5; }
  .rich { white-space: pre-wrap; overflow: visible; overflow-wrap: anywhere; min-height: 1.6em; cursor: text; }
  .stack { flex: 1; min-width: 0; }
  .row { display: flex; gap: 6px; align-items: flex-start; }
  .row .ed { flex: 1; min-width: 0; }
  .favs > div.row { text-indent: 0; padding: 4px 14px; }
  .btn { font: inherit; font-size: 14px; cursor: pointer; padding: 0 8px; color: #000; background: #fff;
         border: 1.5px solid #1f3a93; }
  .btn:hover { background: #ffe14d; }
  .label { font-size: 14px; font-style: italic; }
  #bar { position: fixed; left: 0; right: 0; bottom: 0; z-index: 10; display: flex; gap: 10px;
         align-items: center; justify-content: center; flex-wrap: wrap; padding: 8px;
         background: #1b3f9f; color: #fff; border-top: 1.5px solid #fff; }
  #bar .btn { font-size: 16px; padding: 3px 14px; }
</style>
<div id="bar">
  <button class="btn fmt" data-cmd="bold" title="bold (Ctrl/Cmd+B)"><b>B</b></button>
  <button class="btn fmt" data-cmd="italic" title="italic (Ctrl/Cmd+I)"><i>I</i></button>
  <button class="btn fmt" data-cmd="underline" title="underline (Ctrl/Cmd+U)"><u>U</u></button>
  <button class="btn fmt" data-cmd="strikeThrough" title="strikethrough (Ctrl/Cmd+Shift+X)"><s>S</s></button>
  <button class="btn fmt" data-cmd="link" title="link (Ctrl/Cmd+K)">link</button>
  <button class="btn fmt" data-cmd="clear" title="clear formatting (Ctrl/Cmd+\)">clear</button>
  <button class="btn" id="save">save (Ctrl/Cmd+S)</button>
  <button class="btn" id="preview">preview</button>
  <button class="btn" id="theme">light/dark</button>
  <span id="status" role="status">loading...</span>
</div>
<script>
(() => {
  const TOKEN = '__TOKEN__';
  const app = document.getElementById('app');
  const status = document.getElementById('status');
  let data, term, errors, eggs, versions, dirty = false, previewing = false;

  const say = t => { status.textContent = t; };
  const changed = () => { dirty = true; say('unsaved changes'); };

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  const fit = t => { t.style.height = 'auto'; t.style.height = (t.scrollHeight + 2) + 'px'; };

  // A text box bound to obj[key]. enter: what the Enter key inserts ('' = nothing).
  function box(obj, key, label, enter = '') {
    const t = el('textarea', 'ed');
    t.rows = 1;
    t.value = obj[key] ?? '';
    t.placeholder = label;
    t.title = label;
    t.setAttribute('aria-label', label);
    t.addEventListener('input', () => { obj[key] = t.value; fit(t); changed(); });
    t.addEventListener('keydown', e => {
      if (e.key !== 'Enter' || e.isComposing || enter === null) return;
      e.preventDefault();
      if (enter) { t.setRangeText(enter, t.selectionStart, t.selectionEnd, 'end'); t.dispatchEvent(new Event('input')); }
    });
    return t;
  }

  // Stored text (<br>, <b>, [text](url)) <-> what you see in a rich box
  const toHTML = s => md(String(s ?? '').replace(/\s*\n\s*/g, ' ').replace(/\s*<br\s*\/?>\s*/gi, '<br>'))
    .replace(/&lt;(\/?)(b|i|u|s)&gt;/gi, '<$1$2>');
  const TAGS = { B: 'b', STRONG: 'b', I: 'i', EM: 'i', U: 'u', S: 's', STRIKE: 's', DEL: 's' };

  function toText(node) {
    let out = '';
    for (const n of node.childNodes) {
      if (n.nodeType === 3) { out += n.data.replace(/\u00a0/g, ' ').replace(/\n/g, '<br>'); continue; }
      if (n.nodeType !== 1) continue;
      if (n.tagName === 'BR') { out += '<br>'; continue; }
      if ((n.tagName === 'DIV' || n.tagName === 'P') && out && !out.endsWith('<br>')) out += '<br>';
      let inner = toText(n);
      if (!inner) continue;
      const st = n.style, line = st.textDecoration || st.textDecorationLine || '';
      const tags = new Set([TAGS[n.tagName],
        (st.fontWeight === 'bold' || +st.fontWeight >= 600) && 'b',
        st.fontStyle === 'italic' && 'i',
        line.includes('underline') && 'u',
        line.includes('line-through') && 's'].filter(Boolean));
      if (n.tagName === 'A') inner = '[' + inner + '](' + n.getAttribute('href') + ')';
      for (const t of tags) inner = '<' + t + '>' + inner + '</' + t + '>';
      out += inner;
    }
    return out;
  }

  // mode 'full': styles, links and line breaks. mode 'style': styles only.
  function rich(obj, key, label, mode = 'full') {
    const d = el('div', 'ed rich');
    d.contentEditable = 'true';
    d.dataset.mode = mode;
    d.title = label;
    d.setAttribute('role', 'textbox');
    d.setAttribute('aria-label', label);
    d.innerHTML = toHTML(obj[key]);
    // Untouched boxes keep their original text; only edited ones are rewritten
    d.addEventListener('input', () => { obj[key] = toText(d).replace(/<br>$/, ''); changed(); });
    d.addEventListener('keydown', e => {
      if (e.key !== 'Enter' || e.isComposing) return;
      e.preventDefault();
      if (mode === 'full') document.execCommand('insertLineBreak');
    });
    d.addEventListener('paste', e => {   // paste as plain text
      e.preventDefault();
      e.clipboardData.getData('text/plain').split(/\r?\n/).forEach((line, i) => {
        if (i) document.execCommand(mode === 'full' ? 'insertLineBreak' : 'insertText', false, ' ');
        if (line) document.execCommand('insertText', false, line);
      });
    });
    d.addEventListener('drop', e => e.preventDefault());
    return d;
  }

  const current = () => document.activeElement?.closest?.('.rich');

  function editLink(box) {
    if (box.dataset.mode !== 'full') return say('links are not supported in this box');
    const sel = getSelection();
    if (!sel.rangeCount) return;
    let range = sel.getRangeAt(0).cloneRange();
    const near = n => (n.nodeType === 1 ? n : n.parentElement).closest('a');
    const a = near(range.startContainer) || near(range.endContainer);
    if (a) { range.selectNodeContents(a); }
    else if (range.collapsed) return say('highlight some text first');
    if (/[\[\]]/.test(range.toString())) return say('link text cannot contain [ or ]');
    let url = prompt('Link address (leave empty to remove the link)', a ? a.getAttribute('href') : 'https://');
    box.focus();
    sel.removeAllRanges();
    sel.addRange(range);
    if (url === null) return;
    url = url.trim();
    if (!url || url === 'https://') { if (a) document.execCommand('unlink'); return; }
    if (/^(mailto|javascript|data):/i.test(url)) return say('your page only shows web and relative links');
    if (!/^(https?:\/\/|\.?\/)/i.test(url) && !/^[\w-]+\//.test(url)) url = 'https://' + url;
    url = url.replace(/\s/g, '%20').replace(/\(/g, '%28').replace(/\)/g, '%29');
    document.execCommand('createLink', false, url);
  }

  function format(cmd) {
    const box = current();
    if (!box) return say('click into the intro, about, now playing, favorites or egg replies first');
    document.execCommand('styleWithCSS', false, false);
    if (cmd === 'link') return editLink(box);
    if (cmd === 'clear') { document.execCommand('removeFormat'); document.execCommand('unlink'); return; }
    document.execCommand(cmd);
  }

  document.querySelectorAll('.fmt').forEach(b => {
    b.addEventListener('mousedown', e => e.preventDefault());   // keep the highlight
    b.addEventListener('click', () => format(b.dataset.cmd));
  });
  addEventListener('keydown', e => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || !current()) return;
    const k = e.key.toLowerCase();
    const cmd = e.shiftKey ? (k === 'x' && 'strikeThrough')
      : { b: 'bold', i: 'italic', u: 'underline', k: 'link', '\\': 'clear' }[k];
    if (cmd) { e.preventDefault(); format(cmd); }
  });

  function button(text, label, fn) {
    const b = el('button', 'btn', text);
    b.type = 'button';
    b.title = label;
    b.setAttribute('aria-label', label);
    b.addEventListener('click', fn);
    return b;
  }

  // Editable list with move, delete and add. fields(item, i) returns the boxes for one row.
  function list(host, items, fields, blank) {
    const draw = () => {
      host.textContent = '';
      items.forEach((item, i) => {
        const row = el('div', 'row');
        const move = d => { const j = i + d; if (j < 0 || j >= items.length) return;
          [items[i], items[j]] = [items[j], items[i]]; changed(); redraw(); };
        row.append(...fields(item, i),
          button('↑', 'move up', () => move(-1)),
          button('↓', 'move down', () => move(1)),
          button('x', 'delete', () => { items.splice(i, 1); changed(); redraw(); }));
        host.append(row);
      });
      const last = el('div', 'row');
      last.append(button('+ add', 'add entry', () => { items.push(blank()); changed(); redraw(); }));
      host.append(last);
    };
    const redraw = () => { const y = scrollY; draw(); host.querySelectorAll('textarea').forEach(fit); scrollTo(0, y); };
    draw();
  }

  // The output block that follows a given command line in the rendered page
  const after = start => [...app.querySelectorAll('.cmd')]
    .find(c => c.textContent.includes(start))?.nextElementSibling;

  function replace(node, ...children) {
    if (!node) return;
    node.textContent = '';
    node.append(...children);
  }

  function section(command, cls = 'out') {
    const c = el('div', 'cmd');
    c.innerHTML = PS1 + esc(command);
    const out = el('div', cls);
    app.querySelector('.term').append(c, out);
    return out;
  }

  function draw() {
    app.innerHTML = render(data);
    document.getElementById('live').remove();

    replace(app.querySelector('.banner h1'), box(data, 'title', 'title'));
    replace(app.querySelector('.banner .muted'), rich(data, 'intro', 'intro'));
    replace(app.querySelector('.banner .up'), rich(data, 'updated', 'last updated line'));
    replace(after('cat about.txt'), rich(data, 'about', 'about'));
    replace(after('echo $NOW_PLAYING'), rich(data, 'playing', 'now playing'));

    const img = data.collection && data.collection.image;
    if (img) replace(after('display "'),
      el('div', 'label', 'image path'), box(img, 'src', 'image path'),
      el('div', 'label', 'image description'), box(img, 'alt', 'image description'),
      el('div', 'label', 'caption'), box(img, 'caption', 'caption'));

    const favs = app.querySelector('.out.favs');
    data.favorites = data.favorites || [];
    list(favs, data.favorites, (_, i) => [rich(data.favorites, i, 'Name [title][title] (PLATFORM)', 'style')], () => '');

    // Parts of the JSON that the page does not display
    if (data.attributes) {
      const out = section('cat attributes  # saved in the JSON, not shown on the page', 'out favs');
      list(out, data.attributes, a => [box(a, 'label', 'label'), box(a, 'value', 'value')],
           () => ({ label: '', value: '' }));
    }

    const first = section('cat terminal/first-reply');
    first.append(box(term, 'first', 'reply to the first unknown command'));
    list(section('cat terminal/errors', 'out favs'), errors,
         (_, i) => [box(errors, i, 'error reply')], () => '');
    list(section('cat terminal/eggs  # command, then its replies, shown in turn', 'out favs'), eggs,
         e => {
           const name = box(e, 'command', 'command');
           name.style.flex = '0 0 12ch';
           const replies = el('div', 'stack');
           list(replies, e.replies, (_, i) => [rich(e.replies, i, 'reply')], () => '');
           return [name, replies];
         },
         () => ({ command: '', replies: [''], wasList: false }));

    app.querySelectorAll('textarea').forEach(fit);
  }

  function collect() {
    const page = structuredClone(data);
    page.favorites = page.favorites.filter(s => s.trim());
    if (page.attributes) page.attributes = page.attributes.filter(a => a.label.trim() || a.value.trim());
    const out = {};
    for (const e of eggs) {
      const name = e.command.trim();
      const lines = e.replies.filter(s => s.trim());
      if (!name && !lines.length) continue;
      if (!name || !lines.length) throw new Error('every egg needs a command and a reply');
      if (Object.hasOwn(out, name)) throw new Error('duplicate egg command: ' + name);
      out[name] = (lines.length > 1 || e.wasList) ? lines : lines[0];
    }
    return { page, terminal: { ...term, errors: errors.filter(s => s.trim()), eggs: out } };
  }

  async function save(allowPatch = false) {
    try {
      say('saving...');
      const r = await fetch('/__save', { method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Token': TOKEN },
        body: JSON.stringify({ ...collect(), versions, patch: allowPatch }) });
      const res = await r.json();
      if (res.needsPatch) {
        if (confirm('READMEOW.html cannot show this formatting yet. Make the small update to it and save?'))
          return save(true);
        return say('NOT saved');
      }
      if (!r.ok) throw new Error(res.error);
      versions = res.versions;
      dirty = false;
      say(res.saved.length ? 'saved ' + res.saved.join(' and ') : 'nothing changed');
    } catch (e) { say('NOT saved: ' + e.message); }
  }

  document.getElementById('save').addEventListener('click', () => save());
  document.getElementById('theme').addEventListener('click', () => {
    const root = document.documentElement;
    root.dataset.theme = root.dataset.theme === 'light' ? 'dark' : 'light';
  });
  document.getElementById('preview').addEventListener('click', e => {
    previewing = !previewing;
    e.target.textContent = previewing ? 'back to editing' : 'preview';
    if (previewing) {
      try { app.innerHTML = render(collect().page); } catch (err) { say(err.message); }
      app.querySelector('#live')?.addEventListener('submit', ev => ev.preventDefault());
    } else draw();
    scrollTo(0, 0);
  });
  addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); save(); }
  });
  addEventListener('beforeunload', e => { if (dirty) e.preventDefault(); });
  addEventListener('resize', () => app.querySelectorAll('textarea').forEach(fit));

  fetch('/__data', { headers: { 'X-Token': TOKEN }, cache: 'no-store' })
    .then(async r => { const res = await r.json(); if (!r.ok) throw new Error(res.error); return res; })
    .then(res => {
      data = res.page;
      term = res.terminal;
      versions = res.versions;
      errors = [...(term.errors || [])];
      eggs = Object.entries(term.eggs || {}).map(([command, v]) =>
        ({ command, replies: [].concat(v), wasList: Array.isArray(v) }));
      draw();
      document.fonts.ready.then(() => app.querySelectorAll('textarea').forEach(fit));
      say('ready');
    })
    .catch(e => say('could not load: ' + e.message));
})();
</script>
"""


def editor_html(root):
    """READMEOW.html with its live boot code swapped for the editor."""
    html = (root / PAGE).read_text(encoding="utf-8")
    start = html.rfind(BOOT_MARKER)
    end = html.find("</script>", start)
    if start < 0 or end < 0:
        raise ValueError(f"{PAGE} has changed: could not find '{BOOT_MARKER}'")
    html = html[:start] + html[end:]
    body = html.rfind("</body>")
    html = patch(html)   # so preview shows formatting before the file is updated
    body = html.rfind("</body>")
    return html[:body] + EDITOR.replace("__TOKEN__", TOKEN) + html[body:]


def read_json(path):
    raw = path.read_bytes()
    return json.loads(raw.decode("utf-8-sig")), hashlib.sha256(raw).hexdigest()


def save(root, payload):
    pending = []
    # Check both files before writing either one
    for key, name in FILES.items():
        current, version = read_json(root / name)
        if version != payload["versions"][key]:
            raise ValueError(f"{name} changed on disk since you opened it. "
                             "Copy your edits, then reload the page.")
        if not isinstance(payload[key], dict):
            raise ValueError("bad data")
        if current != payload[key]:
            pending.append((root / name, payload[key]))

    page_path, new_html = root / PAGE, None
    if uses_formatting(payload["page"], payload["terminal"]):
        html = page_path.read_bytes().decode("utf-8")
        if patch(html) != html:
            if not payload.get("patch"):
                raise NeedsPatch
            new_html = patch(html)

    if new_html:
        BACKUPS.mkdir(exist_ok=True)
        shutil.copy2(page_path, BACKUPS / f"READMEOW-{time.time_ns()}.html")
        page_path.write_bytes(new_html.encode("utf-8"))

    for path, value in pending:
        BACKUPS.mkdir(exist_ok=True)
        shutil.copy2(path, BACKUPS / f"{path.stem}-{time.time_ns()}.json")
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
        os.replace(tmp, path)

    return {"saved": [p.name for p, _ in pending] + ([PAGE] if new_html else []),
            "versions": {k: read_json(root / n)[1] for k, n in FILES.items()}}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, root, **kwargs):
        self.root = root
        super().__init__(*args, directory=str(root), **kwargs)

    def log_message(self, *args):
        pass

    def send(self, code, body, kind):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def send_data(self, code, value):
        self.send(code, json.dumps(value), "application/json")

    def local(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        path = self.path.split("?")[0]
        try:
            if path == "/":
                return self.send(200, editor_html(self.root), "text/html")
            if path == "/__data":
                if self.headers.get("X-Token") != TOKEN:
                    return self.send_data(403, {"error": "reload the page"})
                out = {"versions": {}}
                for key, name in FILES.items():
                    out[key], out["versions"][key] = read_json(self.root / name)
                return self.send_data(200, out)
        except (OSError, ValueError) as e:
            return self.send_data(500, {"error": str(e)})
        super().do_GET()   # fonts and images

    def do_POST(self):
        if not self.local() or self.path != "/__save" or self.headers.get("X-Token") != TOKEN:
            return self.send_data(403, {"error": "editor was restarted: copy your edits and reload"})
        try:
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_data(200, save(self.root, payload))
        except NeedsPatch:
            self.send_data(409, {"needsPatch": True})
        except (OSError, ValueError, KeyError) as e:
            self.send_data(400, {"error": str(e)})


def main():
    ap = argparse.ArgumentParser(description="Edit READMEOW in the browser.")
    ap.add_argument("folder", nargs="?", default=".", help="portfolio checkout (gh-pages branch)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    root = Path(args.folder).expanduser().resolve()
    missing = [n for n in (PAGE, *FILES.values()) if not (root / n).is_file()]
    if missing:
        sys.exit(f"{root} is missing {', '.join(missing)}.\n"
                 "Point me at your portfolio folder with the gh-pages branch checked out.")

    handler = partial(Handler, root=root)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)   # port busy: pick another
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Editing {root}\nOpen {url}\nPress Ctrl+C to stop.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
