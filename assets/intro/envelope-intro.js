/* Closed-envelope intro.
 *
 * Builds a sealed envelope out of the page's own envelope pieces, placed exactly over the
 * page's open envelope. Tapping it breaks the seal and lifts the flap; the overlay then fades
 * into the real (open) envelope and the page's entrance animations are released through
 * window.openGate (see the open-gate script injected by tools/build.py).
 *
 * Config comes from window.ENV_INTRO: { back, front, seal, paper: element ids,
 * urls: {id: image url}, fold: share of the back image taken by the open flap }.
 */
(function () {
  var cfg = window.ENV_INTRO;
  var doc = document.documentElement;
  var OPEN_MS = 1300, FADE_MS = 750;

  function release() { if (window.openGate) window.openGate.release(); }
  if (!cfg) { release(); return; }

  doc.classList.add('env-lock');
  if ('scrollRestoration' in history) history.scrollRestoration = 'manual';

  var root, parts = {}, opened = false;

  function el(cls, parent) {
    var d = document.createElement('div');
    d.className = cls;
    (parent || root).appendChild(d);
    return d;
  }
  function bg(node, id) { node.style.backgroundImage = 'url("' + cfg.urls[id] + '")'; }
  function rect(id) {
    var n = document.getElementById(id);
    if (!n) return null;
    var r = n.getBoundingClientRect();
    return r.width && r.height ? r : null;
  }
  function place(node, l, t, w, h) {
    node.style.left = l + 'px'; node.style.top = t + 'px';
    node.style.width = w + 'px'; node.style.height = h + 'px';
  }

  function layout() {
    if (!root || opened) return;
    window.scrollTo(0, 0);
    var b = rect(cfg.back), f = rect(cfg.front), s = rect(cfg.seal);
    if (!b || !f) return false;
    var foldH = b.height * cfg.fold;
    place(parts.back, b.left, b.top, b.width, b.height);
    place(parts.front, f.left, f.top, f.width, f.height);
    place(parts.flap, b.left, b.top, b.width, foldH);
    place(parts.flapImg, 0, 0, b.width, b.height);
    var sw = s ? s.width : 58, sh = s ? s.height : 67;
    var tipY = b.top + 2 * foldH;
    place(parts.seal, b.left + (b.width - sw) / 2, tipY - sh * 0.62, sw, sh);
    parts.hint.style.top = (Math.max(f.bottom, tipY) + 34) + 'px';
    return true;
  }

  function open() {
    if (opened || !root) return;
    opened = true;
    root.classList.add('env-open');
    setTimeout(function () {
      release();
      root.classList.add('env-fade');
      setTimeout(function () {
        root.parentNode && root.parentNode.removeChild(root);
        doc.classList.remove('env-lock');
      }, FADE_MS);
    }, OPEN_MS);
  }

  function build() {
    root = document.createElement('div');
    root.id = 'env-intro';
    root.setAttribute('role', 'button');
    root.setAttribute('aria-label', 'Mở thiệp');
    root.tabIndex = 0;
    if (cfg.paper && cfg.urls[cfg.paper]) bg(root, cfg.paper);
    var stage = el('env-stage');
    parts.back = el('env-part env-back', stage);
    parts.front = el('env-part env-front', stage);
    parts.flap = el('env-part env-flap', stage);
    parts.flapImg = el('', parts.flap);
    parts.seal = el('env-part env-seal', stage);
    parts.hint = el('env-hint', stage);
    parts.hint.textContent = cfg.hint || 'Chạm để mở thiệp';
    bg(parts.back, cfg.back); bg(parts.flapImg, cfg.back); bg(parts.front, cfg.front);
    if (cfg.urls[cfg.seal]) bg(parts.seal, cfg.seal);
    // the back image only shows the envelope body; its open flap is replaced by our folded one
    parts.back.style.clipPath = parts.back.style.webkitClipPath =
      'inset(' + (cfg.fold * 100) + '% 0 0 0)';
    document.body.appendChild(root);

    root.addEventListener('click', open);
    root.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); }
    });

    // show the stage once the envelope pieces are loaded and laid out
    var ids = [cfg.back, cfg.front, cfg.seal].filter(function (id) { return cfg.urls[id]; });
    var left = ids.length, shown = false;
    function show() {
      if (shown) return;
      if (layout() === false) { release(); doc.classList.remove('env-lock'); root.remove(); return; }
      shown = true;
      root.classList.add('env-ready');
    }
    ids.forEach(function (id) {
      var i = new Image();
      i.onload = i.onerror = function () { if (--left <= 0) show(); };
      i.src = cfg.urls[id];
    });
    setTimeout(show, 8000);
    window.addEventListener('resize', layout);
    window.addEventListener('load', layout);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build);
  else build();
})();
