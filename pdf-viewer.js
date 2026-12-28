// PDF viewer: an inline one-page preview (page back/forward, full view, download) and a full-screen
// two-page "book" view with a 3D page flip. index.html owns the preview markup; the full view is built here.
(() => {
  'use strict';

  pdfjsLib.GlobalWorkerOptions.workerSrc = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';

  const $ = id => document.getElementById(id);
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const MAX_DOCS = 3;
  const MAX_PIXELS = 48e6;
  const DEBUG = /[?&]debug\b/.test(location.search);

  let pdfDoc = null;
  let numPages = 0;
  let curPage = 1;
  let aspect = 0.72;
  let pdfUrl = '';
  let pdfTitle = '';
  let loadToken = 0;
  let infoProvider = null;
  let spreadWanted = false;

  /* ---------- Documents ---------- */
  const docCache = new Map();

  // Range requests + no background auto-fetch: only the pages actually viewed are downloaded, not the whole (up to 68MB) file
  const openPdf = url => pdfjsLib.getDocument({ url, disableAutoFetch: true, rangeChunkSize: 1 << 20 }).promise;

  function cacheDoc(url, doc) {
    if (docCache.has(url)) return;
    if (docCache.size >= MAX_DOCS) docCache.delete(docCache.keys().next().value);
    docCache.set(url, doc);
  }

  function prefetchPdf(url) {
    if (!url || docCache.has(url)) return;
    openPdf(url).then(doc => cacheDoc(url, doc)).catch(() => {});
  }

  /* ---------- Page bitmaps: rendered once into offscreen canvases, then blitted wherever a page is shown ---------- */
  const bitmaps = new Map();
  const pending = new Map();
  const bucket = px => Math.max(64, Math.ceil(px / 64) * 64);

  function releaseCanvas(c) { c.width = c.height = 0; }

  function clearBitmaps() {
    bitmaps.forEach(releaseCanvas);
    bitmaps.clear();
    pending.clear();
  }

  function getBitmap(n, px) {
    const doc = pdfDoc;
    const h = bucket(px);
    const key = n + '@' + h;
    const hit = bitmaps.get(key);
    if (hit) { bitmaps.delete(key); bitmaps.set(key, hit); return Promise.resolve(hit); }
    if (pending.has(key)) return pending.get(key);

    const p = (async () => {
      const t0 = performance.now();
      const page = await doc.getPage(n);
      const t1 = performance.now();
      const base = page.getViewport({ scale: 1 });
      const viewport = page.getViewport({ scale: h / base.height });
      const c = document.createElement('canvas');
      c.width = Math.ceil(viewport.width);
      c.height = Math.ceil(viewport.height);
      await page.render({ canvasContext: c.getContext('2d'), viewport }).promise;
      if (DEBUG) console.log(`[pdf] page ${n} @${h}px: getPage ${Math.round(t1 - t0)}ms (download+parse), render ${Math.round(performance.now() - t1)}ms (image decode+paint)`);
      if (doc !== pdfDoc) return c;
      bitmaps.set(key, c);
      let px = 0;
      bitmaps.forEach(b => { px += b.width * b.height; });
      while (px > MAX_PIXELS && bitmaps.size > 1) {
        const oldest = bitmaps.keys().next().value;
        const old = bitmaps.get(oldest);
        px -= old.width * old.height;
        releaseCanvas(old);
        bitmaps.delete(oldest);
      }
      return c;
    })().finally(() => pending.delete(key));
    pending.set(key, p);
    return p;
  }

  const peekExact = (n, px) => bitmaps.get(n + '@' + bucket(px));

  // Best already-rendered version of a page at any size, to show instantly while the sharp one renders
  function anyBitmap(n) {
    let best = null;
    bitmaps.forEach((c, k) => { if (c.width && k.startsWith(n + '@') && (!best || c.height > best.height)) best = c; });
    return best;
  }

  function drawContain(ctx, bmp, cw, ch) {
    const s = Math.min(cw / bmp.width, ch / bmp.height);
    const w = bmp.width * s, h = bmp.height * s;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(bmp, (cw - w) / 2, (ch - h) / 2, w, h);
  }

  /* ---------- Inline preview ---------- */
  let previewGen = 0;

  // Media entries show a two-page spread inline (when there's room); everything else shows one page
  const previewSpread = () => spreadWanted && $('pdf-preview-wrap').parentElement.parentElement.clientWidth >= 560;
  const spreadUnit = p => (p <= 1 ? 0 : Math.floor(p / 2));
  const spreadPages = u => (u === 0 ? [null, 1] : [2 * u, 2 * u + 1 <= numPages ? 2 * u + 1 : null]);

  function applyFrame() {
    const frame = $('pdf-preview-wrap').parentElement;
    const s = previewSpread();
    frame.classList.toggle('spread', s);
    frame.style.setProperty('--ar', s ? String(2 * aspect) : '');
  }

  function updateControls() {
    const ready = !!pdfDoc;
    const s = ready && previewSpread();
    const shown = s ? spreadPages(spreadUnit(curPage)).filter(Boolean) : [curPage];
    $('pdf-prev').disabled = !ready || shown[0] <= 1;
    $('pdf-next').disabled = !ready || shown[shown.length - 1] >= numPages;
    $('pdf-zoom').disabled = !ready;
    $('pdf-page-info').textContent = !ready ? ''
      : shown.length === 2 ? `Pages ${shown[0]}–${shown[1]} of ${numPages}` : `Page ${shown[0]} of ${numPages}`;
  }

  function showError() {
    $('pdf-loading').hidden = true;
    $('pdf-preview').hidden = true;
    $('pdf-error-link').href = pdfUrl;
    $('pdf-error').hidden = false;
  }

  async function paintPreview() {
    if (!pdfDoc) return;
    applyFrame();
    const wrap = $('pdf-preview-wrap');
    const fw = wrap.clientWidth, fh = wrap.clientHeight;
    if (!fw || !fh) return;
    const gen = ++previewGen;
    const spread = previewSpread();
    const n = curPage;
    const d = Math.min(window.devicePixelRatio || 1, 2);
    const ph = spread ? Math.min(fh, fw / (2 * aspect)) : Math.min(fh, fw / aspect);
    const pages = spread ? spreadPages(spreadUnit(n)) : [n];

    let bmps;
    try {
      bmps = await Promise.all(pages.map(p => (p ? getBitmap(p, ph * d) : null)));
    } catch (err) {
      if (gen === previewGen) { console.error('PDF render error:', err); showError(); }
      return;
    }
    if (gen !== previewGen) return;

    const canvas = $('pdf-preview');
    let w, h;
    if (spread) {
      h = Math.floor(ph);
      w = Math.floor(h * aspect) * 2;
    } else {
      const ba = bmps[0].width / bmps[0].height;
      w = Math.min(fw, fh * ba);
      h = w / ba;
    }
    canvas.width = Math.round(w * d);
    canvas.height = Math.round(h * d);
    canvas.style.width = w + 'px';
    canvas.style.height = h + 'px';
    canvas.setAttribute('aria-label', `${pdfTitle} – ${pages.filter(Boolean).length === 2 ? `pages ${pages[0]}–${pages[1]}` : `page ${pages.find(Boolean)}`}`);
    const ctx = canvas.getContext('2d');
    if (spread) {
      const half = canvas.width / 2;
      bmps.forEach((bmp, i) => {
        if (!bmp) return;
        ctx.save();
        ctx.translate(i * half, 0);
        drawContain(ctx, bmp, half, canvas.height);
        ctx.restore();
      });
    } else {
      drawContain(ctx, bmps[0], canvas.width, canvas.height);
    }
    canvas.hidden = false;
    $('pdf-loading').hidden = true;
    updateControls();

    const around = spread
      ? [spreadUnit(n) + 1, spreadUnit(n) - 1].filter(u => u >= 0).flatMap(spreadPages)
      : [n + 1, n - 1];
    around.filter(p => p >= 1 && p <= numPages).forEach(p => getBitmap(p, ph * d).catch(() => {}));
    clearTimeout(paintPreview.idle);
    paintPreview.idle = setTimeout(() => { if (gen === previewGen) prefetchLightbox(); }, 700);
  }

  function step(delta) {
    if (!pdfDoc) return;
    let n;
    if (previewSpread()) {
      const u = Math.max(0, Math.min(Math.floor(numPages / 2), spreadUnit(curPage) + delta));
      n = spreadPages(u).find(Boolean);
    } else {
      n = Math.max(1, Math.min(numPages, curPage + delta));
    }
    if (n === curPage) return;
    curPage = n;
    updateControls();
    paintPreview();
  }

  function fileName(url) {
    const last = url.split(/[?#]/)[0].split('/').pop() || 'document.pdf';
    try { return decodeURIComponent(last); } catch (e) { return last; }
  }

  async function loadPdf(url, title, opts) {
    const token = ++loadToken;
    closeLightbox(true);
    pdfDoc = null;
    numPages = 0;
    pdfUrl = url;
    pdfTitle = title;
    spreadWanted = !!(opts && opts.spread);
    previewGen++;
    clearBitmaps();

    $('pdf-title').textContent = title;
    $('pdf-error').hidden = true;
    $('pdf-loading').hidden = false;
    $('pdf-preview').hidden = true;
    const dl = $('pdf-download');
    dl.href = url;
    dl.setAttribute('download', fileName(url));
    updateControls();

    try {
      const doc = docCache.get(url) || await openPdf(url);
      if (token !== loadToken) return;
      cacheDoc(url, doc);
      // Interior pages set the book's page shape (the cover is sometimes sized differently)
      const ref = await doc.getPage(Math.min(2, doc.numPages));
      if (token !== loadToken) return;
      const v = ref.getViewport({ scale: 1 });
      aspect = v.width / v.height;
      pdfDoc = doc;
      applyFrame();
      numPages = doc.numPages;
      curPage = 1;
      updateControls();
      await paintPreview();
    } catch (err) {
      if (token !== loadToken) return;
      console.error('PDF loading error:', err);
      showError();
    }
  }

  /* ---------- Full-screen book view ---------- */
  const ICON = {
    exit: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4H7a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h7"/><path d="M10 12h10M17 8.5l3.5 3.5-3.5 3.5"/></svg>',
    info: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><path d="M12 7.6v.01" stroke-width="2.6"/></svg>',
    prev: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>',
    next: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>'
  };

  let lb = null;
  let lastFocus = null;
  let hideTimer = 0;

  const bm = p => p ? getBitmap(p, lb.ph * lb.dpr) : Promise.resolve(null);
  const pagesOf = u => lb.one ? [null, u + 1] : u === 0 ? [null, 1] : [2 * u, 2 * u + 1 <= numPages ? 2 * u + 1 : null];
  const unitOf = p => lb.one ? p - 1 : p <= 1 ? 0 : Math.floor(p / 2);
  const unitCount = () => lb.one ? numPages : Math.floor(numPages / 2) + 1;

  function lbMetrics() {
    const aw = innerWidth * 0.94;
    const ah = Math.max(160, innerHeight - 134);
    const hTwo = Math.min(ah, aw / (2 * aspect));
    const one = hTwo < ah * 0.5;
    const ph = Math.floor(one ? Math.min(ah, aw / aspect) : hTwo);
    return { one, ph, pw: Math.floor(ph * aspect), dpr: Math.min(window.devicePixelRatio || 1, 1.5) };
  }

  // Render the current spread at full-view size ahead of the click (hover/touch, or idle after the preview paints)
  function prefetchLightbox() {
    if (!pdfDoc || (lb && lb.open)) return;
    const m = lbMetrics();
    const pages = m.one ? [curPage] : spreadPages(spreadUnit(curPage));
    pages.filter(Boolean).forEach(p => getBitmap(p, m.ph * m.dpr).catch(() => {}));
  }

  function buildLightbox() {
    const root = document.createElement('div');
    root.className = 'lb';
    root.hidden = true;
    root.tabIndex = -1;
    root.setAttribute('role', 'dialog');
    root.setAttribute('aria-modal', 'true');
    root.innerHTML = `
      <div class="lb-stage"><i class="lb-spin" aria-hidden="true"></i><div class="lb-book">
        <div class="lb-pg lb-pg-l"><canvas></canvas><i class="shade"></i></div>
        <div class="lb-pg lb-pg-r"><canvas></canvas><i class="shade"></i></div>
      </div></div>
      <div class="lb-info" id="lb-info" hidden role="region" aria-label="About this title"></div>
      <div class="lb-bar" role="toolbar" aria-label="Viewer controls">
        <button type="button" class="lb-btn" data-act="exit" aria-label="Exit full view" title="Exit (Esc)">${ICON.exit}</button>
        <button type="button" class="lb-btn" data-act="info" aria-label="About this title" aria-expanded="false" aria-controls="lb-info" title="Info" hidden>${ICON.info}</button>
        <span class="lb-pages" aria-hidden="true"></span>
        <input type="range" class="lb-seek" min="0" max="0" value="0" step="1" aria-label="Page">
        <button type="button" class="lb-btn" data-act="prev" aria-label="Previous page" title="Previous (←)">${ICON.prev}</button>
        <button type="button" class="lb-btn" data-act="next" aria-label="Next page" title="Next (→)">${ICON.next}</button>
      </div>`;
    document.body.appendChild(root);

    const q = s => root.querySelector(s);
    lb = {
      root, book: q('.lb-book'), left: q('.lb-pg-l'), right: q('.lb-pg-r'), info: q('.lb-info'),
      seek: q('.lb-seek'), label: q('.lb-pages'),
      prevBtn: q('[data-act=prev]'), nextBtn: q('[data-act=next]'), infoBtn: q('[data-act=info]'),
      infoNode: null, open: false, busy: false, instant: false, one: false,
      unit: 0, target: 0, pw: 0, ph: 0, dpr: 1
    };

    root.addEventListener('click', e => {
      const act = e.target.closest('[data-act]')?.dataset.act;
      if (act === 'exit') closeLightbox();
      else if (act === 'info') toggleInfo();
      else if (act === 'prev') go(-1);
      else if (act === 'next') go(1);
      else if (e.target.closest('.lb-pg-l:not(.empty)')) go(-1);
      else if (e.target.closest('.lb-pg-r:not(.empty)')) go(1);
      else if (e.target === root || e.target.classList.contains('lb-stage')) {
        if (!lb.info.hidden) toggleInfo(false); else closeLightbox();
      }
    });
    lb.seek.addEventListener('input', () => setTarget(+lb.seek.value, true));
  }

  function sizeSlot(slot, left) {
    slot.style.width = lb.pw + 'px';
    slot.style.height = lb.ph + 'px';
    slot.style.left = left + 'px';
    const c = slot.firstElementChild;
    c.width = Math.round(lb.pw * lb.dpr);
    c.height = Math.round(lb.ph * lb.dpr);
  }

  function layout() {
    Object.assign(lb, lbMetrics());
    lb.book.style.width = (lb.one ? lb.pw : 2 * lb.pw) + 'px';
    lb.book.style.height = lb.ph + 'px';
    lb.book.style.perspectiveOrigin = lb.one ? '0% 50%' : '50% 50%';
    sizeSlot(lb.left, lb.one ? -lb.pw : 0);
    sizeSlot(lb.right, lb.one ? 0 : lb.pw);
    lb.book.querySelectorAll('.flipper').forEach(f => f.remove());
  }

  function paintSlot(slot, bmp) {
    const c = slot.firstElementChild;
    const ctx = c.getContext('2d');
    ctx.clearRect(0, 0, c.width, c.height);
    slot.classList.toggle('empty', !bmp);
    if (bmp) drawContain(ctx, bmp, c.width, c.height);
  }

  // Warm the cache two turns deep, nearest-in-the-direction-of-travel first, so a flip rarely waits on a render
  function prefetchAround(u) {
    const d = lb.dir || 1;
    [u + d, u - d, u + 2 * d].filter(x => x >= 0 && x < unitCount())
      .forEach(x => pagesOf(x).forEach(p => bm(p).catch(() => {})));
  }

  async function showUnit(u) {
    const [l, r] = pagesOf(u);
    const quick = [l, r].map(p => (p ? anyBitmap(p) : null));
    if (quick.some(Boolean)) { paintSlot(lb.left, quick[0]); paintSlot(lb.right, quick[1]); }
    const [bl, br] = await Promise.all([bm(l), bm(r)]);
    if (!lb.open) return;
    paintSlot(lb.left, bl);
    paintSlot(lb.right, br);
    prefetchAround(u);
  }

  function makeFace(bmp, side, back) {
    const f = document.createElement('div');
    f.className = `lb-pg face lb-pg-${side}${back ? ' back' : ''}${bmp ? '' : ' blank'}`;
    const c = document.createElement('canvas');
    c.width = Math.round(lb.pw * lb.dpr);
    c.height = Math.round(lb.ph * lb.dpr);
    const shade = document.createElement('i');
    shade.className = 'shade';
    f.append(c, shade);
    if (bmp) drawContain(c.getContext('2d'), bmp, c.width, c.height);
    return f;
  }

  // dir > 0: the right page turns over onto the left. dir < 0: the left page turns onto the right.
  async function flip(dir, duration) {
    const cur = pagesOf(lb.unit), nxt = pagesOf(lb.unit + dir);
    const [front, back, under] = dir > 0 ? [cur[1], nxt[0], nxt[1]] : [cur[0], nxt[1], nxt[0]];
    const want = [front, back, under];
    const have = want.map(p => (p ? peekExact(p, lb.ph * lb.dpr) || anyBitmap(p) : null));
    const rough = want.some((p, i) => p && !peekExact(p, lb.ph * lb.dpr));
    let fb, bb, ub;
    if (want.every((p, i) => !p || have[i])) {
      [fb, bb, ub] = have;
    } else {
      lb.root.classList.add('wait');
      try { [fb, bb, ub] = await Promise.all(want.map(bm)); } finally { lb.root.classList.remove('wait'); }
    }
    if (!lb.open) return;
    prefetchAround(lb.unit + dir);

    const underSlot = dir > 0 ? lb.right : lb.left;
    const landSlot = dir > 0 ? lb.left : lb.right;
    const frontFace = makeFace(fb, dir > 0 ? 'r' : 'l', false);
    const backFace = makeFace(bb, dir > 0 ? 'l' : 'r', true);

    const fl = document.createElement('div');
    fl.className = 'flipper';
    fl.style.left = (dir > 0 ? lb.right : lb.left).offsetLeft + 'px';
    fl.style.width = lb.pw + 'px';
    fl.style.height = lb.ph + 'px';
    fl.style.transformOrigin = dir > 0 ? 'left center' : 'right center';
    fl.append(frontFace, backFace);

    paintSlot(underSlot, ub);
    lb.book.appendChild(fl);

    const opts = { duration, easing: 'cubic-bezier(.5,.05,.3,1)', fill: 'forwards' };
    const turn = fl.animate([{ transform: 'rotateY(0deg)' }, { transform: `rotateY(${dir > 0 ? -180 : 180}deg)` }], opts);
    frontFace.lastChild.animate([{ opacity: 0 }, { opacity: 0.55 }], opts);
    backFace.lastChild.animate([{ opacity: 0.55 }, { opacity: 0 }], opts);
    underSlot.lastChild.animate([{ opacity: 0.45 }, { opacity: 0 }], { duration, easing: 'ease-out' });

    await turn.finished.catch(() => {});
    paintSlot(landSlot, bb);
    fl.remove();
    lb.unit += dir;
    if (rough) upgrade();
  }

  // After a turn that used lower-res stand-ins: swap in the sharp pages once they're ready (unless the user has moved on)
  async function upgrade() {
    const u = lb.unit;
    const [l, r] = pagesOf(u);
    const [bl, br] = await Promise.all([bm(l), bm(r)]);
    if (lb.open && lb.unit === u && lb.target === u) { paintSlot(lb.left, bl); paintSlot(lb.right, br); }
  }

  async function pump() {
    if (lb.busy) return;
    lb.busy = true;
    try {
      while (lb.open && lb.unit !== lb.target) {
        const diff = lb.target - lb.unit;
        if (lb.instant || reduceMotion.matches) {
          lb.instant = false;
          lb.unit = lb.target;
          await showUnit(lb.unit);
        } else {
          await flip(Math.sign(diff), Math.abs(diff) > 1 ? 340 : 640);
        }
      }
    } catch (err) {
      console.error('Page turn failed:', err);
      lb.target = lb.unit;
      updateBar();
    } finally {
      lb.instant = false;
      lb.busy = false;
    }
  }

  function updateBar() {
    const u = lb.target;
    const shown = pagesOf(u).filter(Boolean);
    const text = (shown.length === 2 ? `${shown[0]}–${shown[1]}` : `${shown[0]}`) + ` / ${numPages}`;
    lb.label.textContent = text;
    lb.seek.max = unitCount() - 1;
    lb.seek.value = u;
    lb.seek.style.setProperty('--p', (unitCount() > 1 ? (u / (unitCount() - 1)) * 100 : 0) + '%');
    lb.seek.setAttribute('aria-valuetext', 'Page ' + text);
    lb.prevBtn.disabled = u <= 0;
    lb.nextBtn.disabled = u >= unitCount() - 1;
  }

  function setTarget(u, instant) {
    u = Math.max(0, Math.min(unitCount() - 1, u));
    if (u === lb.target) return;
    if (instant && Math.abs(u - lb.unit) > 1) lb.instant = true;
    lb.dir = Math.sign(u - lb.target);
    lb.target = u;
    updateBar();
    pump();
  }

  const go = delta => setTarget(lb.target + delta);

  function toggleInfo(force) {
    const open = force ?? lb.info.hidden;
    if (open && !lb.infoNode) return;
    if (open) lb.info.replaceChildren(lb.infoNode);
    lb.info.hidden = !open;
    lb.infoBtn.setAttribute('aria-expanded', String(open));
  }

  function openLightbox() {
    if (!pdfDoc) return;
    if (!lb) buildLightbox();
    clearTimeout(hideTimer);
    lastFocus = document.activeElement;

    lb.root.setAttribute('aria-label', pdfTitle);
    lb.root.hidden = false;
    document.documentElement.classList.add('lb-open');
    lb.open = true;
    lb.infoNode = infoProvider ? infoProvider() : null;
    lb.infoBtn.hidden = !lb.infoNode;
    lb.info.hidden = true;
    lb.infoBtn.setAttribute('aria-expanded', 'false');

    layout();
    lb.unit = lb.target = unitOf(curPage);
    updateBar();
    lb.busy = true;
    showUnit(lb.unit).catch(err => console.error('PDF render error:', err)).finally(() => { lb.busy = false; pump(); });

    void lb.root.offsetWidth;
    lb.root.classList.add('show');
    lb.root.focus({ preventScroll: true });
  }

  function closeLightbox(immediate) {
    if (!lb || !lb.open) return;
    lb.open = false;
    lb.root.classList.remove('show');
    document.documentElement.classList.remove('lb-open');
    const shown = pagesOf(lb.target).filter(Boolean);
    if (shown.length) curPage = shown[0];
    hideTimer = setTimeout(() => { lb.root.hidden = true; }, immediate || reduceMotion.matches ? 0 : 260);
    updateControls();
    paintPreview();
    if (!immediate && lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  }

  let resizeTimer;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function redo() {
      if (lb && lb.open) {
        if (lb.busy) { resizeTimer = setTimeout(redo, 200); return; }
        const p = pagesOf(lb.unit).find(Boolean);
        clearBitmaps();
        layout();
        lb.unit = lb.target = unitOf(p);
        updateBar();
        lb.busy = true;
        showUnit(lb.unit).catch(() => {}).finally(() => { lb.busy = false; pump(); });
      }
    }, 150);
  });

  // Called by the notes files ("jump to page N") and anything else that wants a specific page
  function jumpToPdfPage(n) {
    if (!pdfDoc || !(n >= 1 && n <= numPages)) return;
    if (lb && lb.open) {
      toggleInfo(false);
      setTarget(unitOf(n), true);
    } else {
      curPage = n;
      updateControls();
      paintPreview();
      $('entry').scrollIntoView({ block: 'nearest', behavior: reduceMotion.matches ? 'auto' : 'smooth' });
    }
  }

  // Returns a DOM node with the title's description/notes, or null if there's nothing to show
  function setPdfInfoProvider(fn) { infoProvider = fn; }

  /* ---------- Wiring ---------- */
  $('pdf-prev').addEventListener('click', () => step(-1));
  $('pdf-next').addEventListener('click', () => step(1));
  ['pdf-zoom', 'pdf-preview'].forEach(id => ['pointerenter', 'focus', 'touchstart'].forEach(ev => $(id).addEventListener(ev, prefetchLightbox, { passive: true })));
  $('pdf-zoom').addEventListener('click', openLightbox);
  $('pdf-preview').addEventListener('click', openLightbox);

  new ResizeObserver(() => {
    clearTimeout(paintPreview.t);
    paintPreview.t = setTimeout(paintPreview, 100);
  }).observe($('pdf-preview-wrap'));

  document.addEventListener('keydown', e => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;

    if (lb && lb.open) {
      if (e.key === 'Tab') {
        const items = [...lb.root.querySelectorAll('button:not(:disabled):not([hidden]), input')].filter(x => x.offsetParent);
        if (!items.length) return;
        const first = items[0], last = items[items.length - 1];
        if (e.shiftKey && (document.activeElement === first || document.activeElement === lb.root)) { last.focus(); e.preventDefault(); }
        else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault(); }
        return;
      }
      if (e.key === 'ArrowLeft') go(-1);
      else if (e.key === 'ArrowRight') go(1);
      else if (e.key === 'Home') setTarget(0, true);
      else if (e.key === 'End') setTarget(unitCount() - 1, true);
      else if (e.key === 'Escape') { if (!lb.info.hidden) toggleInfo(false); else closeLightbox(); }
      else return;
      e.preventDefault();
      e.stopPropagation();
      return;
    }

    if (e.shiftKey || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
    if (!pdfDoc || $('entry').offsetParent === null) return;
    // Don't hijack arrows while typing or using form controls (search box)
    const t = e.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
    e.preventDefault();
    step(e.key === 'ArrowLeft' ? -1 : 1);
  }, true);

  Object.assign(window, { loadPdf, prefetchPdf, jumpToPdfPage, setPdfInfoProvider, openPdfLightbox: openLightbox, closePdfLightbox: closeLightbox });
})();
