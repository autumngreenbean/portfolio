/* 3D viewers for the entry page.
   mountSnesCartridge(container, labelUrl, opts)  rotatable SNES cartridge with the game's label on it
   mountBoxModel(container, glbUrl, opts)         a box built by scripts/make-box.py
   opts.interactive: true = drag to rotate/zoom (full screen view); false = slow auto-spin, ignores the pointer.
   Both resolve to the <model-viewer> once it's ready and reject on failure (the caller keeps its placeholder).
   Cartridge adapted from /snes-viewer/index.html: "Super Nintendo Cartridge" by SomeKevin (CC BY 4.0), textures resized. */
(function () {
  const here = document.currentScript ? document.currentScript.src : location.href;
  const CART = new URL('cart.glb', here).href;
  const BASE = new URL('base.jpg', here).href;
  const MODEL_VIEWER = 'https://ajax.googleapis.com/ajax/libs/model-viewer/4.0.0/model-viewer.min.js';

  // Label rectangle inside base.jpg (2048 x 2048).
  const BOX = { x: 9, y: 156, w: 990, h: 330, r: 32 };

  const load = src => new Promise((ok, fail) => {
    const img = new Image();
    img.onload = () => ok(img);
    img.onerror = () => fail(new Error('Could not load ' + src));
    img.src = src;
  });

  let libReady;
  function loadLib() {
    return libReady ||= new Promise((ok, fail) => {
      if (customElements.get('model-viewer')) return ok();
      const s = document.createElement('script');
      s.type = 'module';
      s.src = MODEL_VIEWER;
      s.onload = () => customElements.whenDefined('model-viewer').then(ok);
      s.onerror = () => { libReady = null; fail(new Error('model-viewer failed to load')); };
      document.head.appendChild(s);
    });
  }

  let baseImg;
  const atlases = new Map();
  function drawAtlas(labelUrl) {
    if (atlases.has(labelUrl)) return atlases.get(labelUrl);
    const p = (async () => {
      const [atlas, label] = await Promise.all([baseImg ||= load(BASE), load(labelUrl)]);
      const c = document.createElement('canvas');
      c.width = atlas.width; c.height = atlas.height;
      const g = c.getContext('2d');
      g.drawImage(atlas, 0, 0);
      g.beginPath();
      g.roundRect(BOX.x, BOX.y, BOX.w, BOX.h, BOX.r);
      g.clip();
      g.translate(BOX.x + BOX.w, BOX.y);
      g.scale(-1, 1); // the model's label area is mirrored
      const s = Math.max(BOX.w / label.width, BOX.h / label.height); // fill, crop overflow
      const w = label.width * s, h = label.height * s;
      g.drawImage(label, (BOX.w - w) / 2, (BOX.h - h) / 2, w, h);
      return c.toDataURL('image/jpeg', 0.92);
    })();
    p.catch(() => atlases.delete(labelUrl));
    atlases.set(labelUrl, p);
    return p;
  }

  function makeViewer(src, alt, orbit, opts) {
    const mv = document.createElement('model-viewer');
    mv.setAttribute('src', src);
    mv.setAttribute('alt', alt);
    mv.setAttribute('camera-orbit', orbit);
    mv.setAttribute('interaction-prompt', 'none');
    mv.setAttribute('shadow-intensity', '0.7');
    mv.setAttribute('shadow-softness', '1');
    if (opts && opts.interactive) {
      mv.setAttribute('camera-controls', '');
      mv.setAttribute('touch-action', 'none');
    } else {
      mv.setAttribute('auto-rotate', '');
      mv.setAttribute('rotation-per-second', '18deg');
      mv.style.pointerEvents = 'none';
    }
    mv.style.cssText += ';position:absolute;inset:0;width:100%;height:100%;background:transparent;--poster-color:transparent;opacity:0;transition:opacity .3s';
    return mv;
  }

  function whenLoaded(mv, container) {
    return new Promise((ok, fail) => {
      mv.addEventListener('load', ok, { once: true });
      mv.addEventListener('error', () => fail(new Error('3D model failed to load')), { once: true });
      container.appendChild(mv);
    });
  }

  window.mountSnesCartridge = async function (container, labelUrl, opts) {
    await loadLib();
    const mv = makeViewer(CART, 'SNES cartridge', '180deg 90deg auto', opts);
    const dataUrl = drawAtlas(labelUrl);
    dataUrl.catch(() => {});
    try {
      await whenLoaded(mv, container);
      const tex = await mv.createTexture(await dataUrl, 'image/jpeg');
      mv.model.materials[0].pbrMetallicRoughness.baseColorTexture.setTexture(tex);
    } catch (e) { mv.remove(); throw e; }
    mv.style.opacity = 1;
    return mv;
  };

  window.mountBoxModel = async function (container, glbUrl, opts) {
    await loadLib();
    const mv = makeViewer(glbUrl, 'Game box', '28deg 78deg auto', opts);
    mv.setAttribute('exposure', '1.05');
    try { await whenLoaded(mv, container); } catch (e) { mv.remove(); throw e; }
    mv.style.opacity = 1;
    return mv;
  };
})();
