/* Invitation intro for the main page.
 *
 * Shows the invitation page (envelope + guest name) full-screen on top of the main page,
 * in a same-origin iframe that receives the page's own query string (?name=...).
 * Tapping the wax seal (it beats like a heart, see the heartbeat style injected into the
 * invitation page) pops the seal, starts the music, fades the invitation away and releases
 * the main page's entrance animations through window.openGate.
 *
 * Config comes from window.ENV_INTRO: { src: invitation page url, seal: seal element id }.
 */
(function () {
  var cfg = window.ENV_INTRO;
  var doc = document.documentElement;
  var POP_MS = 450, FADE_MS = 900;

  function release() { if (window.openGate) window.openGate.release(); }
  if (!cfg) { release(); return; }

  doc.classList.add('env-lock');
  if ('scrollRestoration' in history) history.scrollRestoration = 'manual';

  var root, frame, opened = false;

  function finish() {
    if (root && root.parentNode) root.parentNode.removeChild(root);
    doc.classList.remove('env-lock');
  }

  function open(sealNode) {
    if (opened) return;
    opened = true;
    // still inside the tap: browsers only allow audio to start from a user gesture
    if (typeof window.startMusicOnFirstGesture === 'function') {
      try { window.startMusicOnFirstGesture(); } catch (e) {}
    }
    if (sealNode) sealNode.classList.add('env-seal-pop');
    window.scrollTo(0, 0);
    setTimeout(function () {
      release();
      root.classList.add('env-fade');
      setTimeout(finish, FADE_MS);
    }, POP_MS);
  }

  function hookSeal() {
    var d;
    try { d = frame.contentDocument; } catch (e) { d = null; }
    var seal = d && d.getElementById(cfg.seal);
    if (!seal) { open(null); return; } // invitation unusable: just show the page
    seal.setAttribute('role', 'button');
    seal.setAttribute('aria-label', 'Mở thiệp');
    // capture on the document so Ladi's own link handler (new tab) never sees the tap
    function onTap(e) {
      if (!e.target.closest || !e.target.closest('#' + cfg.seal)) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      // preventDefault on touchend suppresses the click, so open on whichever comes first
      if (e.type !== 'pointerup') open(seal);
    }
    ['click', 'mouseup', 'touchend', 'pointerup'].forEach(function (t) {
      d.addEventListener(t, onTap, true);
    });
    seal.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(seal); }
    });
    root.classList.add('env-ready');
  }

  function build() {
    root = document.createElement('div');
    root.id = 'env-intro';
    frame = document.createElement('iframe');
    frame.title = 'Thiệp mời';
    var q = location.search ? location.search + '&' : '?';
    frame.src = cfg.src + q + 'embed=1' + location.hash;
    frame.addEventListener('load', hookSeal);
    root.appendChild(frame);
    document.body.appendChild(root);
    // never leave guests stuck on a blank overlay
    setTimeout(function () { if (!root.classList.contains('env-ready')) open(null); }, 15000);
  }

  if (document.body) build();
  else document.addEventListener('DOMContentLoaded', build);
})();
