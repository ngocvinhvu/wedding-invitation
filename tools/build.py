"""Clone the two LadiPage wedding pages into a self-contained static site.

Usage: python tools/build.py   (run from the repo root)
Outputs: index.html (thiệp mời), vinhphuong/index.html (trang chính), assets/
"""
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"

PAGES = {
    # source url -> output path (relative to ROOT)
    "https://invitations.jmiiwedding.com/ngocvinhthanhphuong": "index.html",
    "https://jmiiwedding.com/vinhphuong/": "vinhphuong/index.html",
}

# Links between pages, rewritten to the local copies (relative to each page's dir)
LINK_MAP = {
    "https://jmiiwedding.com/vinhphuong/": "vinhphuong/",
    "https://jmiiwedding.com/vinhphuong": "vinhphuong/",
    # leftover template link to another couple's page -> point to our page instead
    "https://jmiiwedding.com/datha": "vinhphuong/",
    "https://invitations.jmiiwedding.com/ngocvinhthanhphuong": "./",
}

ASSET_RE = re.compile(
    r"https?://(?:w\.ladicdn\.com/(?:s\d+x\d+/)?6322a62f2dad980013bb5005/|"
    r"static\.ladipage\.net/6322a62f2dad980013bb5005/|"
    r"w\.ladicdn\.com/v5/source/[\w.-]+\.js|"
    r"w\.ladicdn\.com/source/[\w./-]+|"
    r"camcui\.vn/)[^\"'()\s<>&?]*(?:\?v=[\w.]+)?"
)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def local_path(url):
    p = urllib.parse.urlsplit(url)
    return "assets/" + p.netloc + p.path  # drop query string


def download(url):
    dest = os.path.join(ROOT, local_path(url))
    if not os.path.exists(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        try:
            data = fetch(url)
        except Exception as e:  # keep remote URL if the CDN no longer serves it
            print("  !", url, e)
            return url
        with open(dest, "wb") as f:
            f.write(data)
        print("  +", local_path(url), len(data))
    return local_path(url)


GATE_TIMEOUT_MS = 6000

# Intro for the main page: the invitation page is shown on top of it until the guest taps
# the wax seal (element `seal` of the invitation page). See assets/intro/envelope-intro.js.
ENVELOPE_INTRO = {
    "vinhphuong/index.html": {"src": "../index.html", "seal": "IMAGE7"},
}
INVITE_PAGE, MAIN_PAGE_DIR, INVITE_SEAL = "index.html", "vinhphuong/", "IMAGE7"
INVITE_GUEST_NAME = "HEADLINE5"  # filled by Ladi from ?name=; kept blank on purpose

INJECT_START, INJECT_END = "<!-- build:open-gate -->", "<!-- /build:open-gate -->"
INVITE_START, INVITE_END = "<!-- build:invite -->", "<!-- /build:invite -->"


def asset_version(rel):
    """Short content hash, appended to injected asset urls so browsers drop stale copies."""
    with open(os.path.join(ROOT, rel), "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()[:8]


def inject_invite_entry(html):
    """Invitation page: heartbeat on the wax seal; opened directly, go to the main page.

    The main page shows this page as its intro (in an iframe, with ?embed=1), so guests
    who open the invitation link land on the main page with the same ?name=... query.
    """
    html = re.sub(re.escape(INVITE_START) + ".*?" + re.escape(INVITE_END), "", html, flags=re.S)
    redirect = (
        "<script>if(window.top===window.self&&!/[?&]embed=1(&|$)/.test(location.search))"
        "location.replace('%s'+location.search+location.hash);</script>" % MAIN_PAGE_DIR
    )
    heartbeat = (
        "<style>@keyframes heartbeat{0%%,100%%{transform:scale(1)}14%%{transform:scale(1.16)}"
        "28%%{transform:scale(1)}42%%{transform:scale(1.16)}70%%{transform:scale(1)}}"
        "#%(s)s.ladi-animation>.ladi-image{animation-name:heartbeat!important;"
        "animation-duration:1.4s!important;animation-timing-function:ease-in-out!important;"
        "animation-delay:0s!important}"
        "#%(s)s{cursor:pointer}"
        "#%(n)s{visibility:hidden!important}"
        "#%(s)s.env-seal-pop>.ladi-image{animation:none!important;transform:scale(1.5);opacity:0;"
        "transition:transform .45s ease,opacity .45s ease}</style>" % {"s": INVITE_SEAL, "n": INVITE_GUEST_NAME}
    )
    html = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + INVITE_START + redirect + INVITE_END, html, count=1)
    return html.replace("</head>", INVITE_START + heartbeat + INVITE_END + "</head>", 1)


def section1_bg_urls(html):
    """{element id: background url} for the elements of SECTION1, in CSS order."""
    m = re.search(r'<div id="SECTION1".*?(?=<div id="SECTION2")', html, re.S)
    if not m:
        return {}
    ids = set(re.findall(r'id="([A-Z]+\d+)"', m.group(0)))
    found = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*background-image:\s*url\([^{}]*)\}", html):
        url = re.search(r'url\("([^"]+)"\)', body).group(1)
        for i in re.findall(r"#([A-Z]+\d+) > \.ladi-image > \.ladi-image-background", sel):
            if i in ids:
                found.setdefault(i, url)
    return found


def inject_open_gate(html, out):
    """Hold the first section's entrance animations until they may play.

    Ladi starts the animations as soon as the DOM is ready; served from GitHub Pages the
    big envelope PNGs often arrive after the effect has played, so visitors only see the
    final state. We preload SECTION1's images and keep the section hidden with its
    animations paused until window.openGate.release() is called: by the envelope intro
    when the guest taps the envelope, otherwise once the images have loaded (or
    GATE_TIMEOUT_MS passes).
    """
    html = re.sub(re.escape(INJECT_START) + ".*?" + re.escape(INJECT_END), "", html, flags=re.S)
    urls_by_id = section1_bg_urls(html)
    if not urls_by_id:
        return html
    urls = list(dict.fromkeys(urls_by_id.values()))
    intro = ENVELOPE_INTRO.get(out)
    prefix = "../" * out.count("/")
    parts = [INJECT_START]
    parts += ['<link rel="preload" as="image" href="%s">' % u for u in urls]
    parts.append(
        '<style id="open-gate-style">html.open-gate #SECTION1{visibility:hidden}'
        "html.open-gate #SECTION1 *{animation-play-state:paused!important}"
        # keep delayed entrance animations at their first frame (hidden) while they wait
        "#SECTION1 .ladi-animation>*{animation-fill-mode:backwards}</style>"
        "<script id=\"open-gate\">(function(){var d=document.documentElement;d.classList.add('open-gate');"
        "var done=false;function go(){if(!done){done=true;d.classList.remove('open-gate');}}"
        "window.openGate={release:go};if(%s)return;"
        "var u=%s,n=u.length;"
        "u.forEach(function(s){var i=new Image();i.onload=i.onerror=function(){if(--n<=0)go();};i.src=s;});"
        "setTimeout(go,%d);})();</script>"
        % ("true" if intro else "false", json.dumps(urls), GATE_TIMEOUT_MS)
    )
    if intro:
        css, js = "assets/intro/envelope-intro.css", "assets/intro/envelope-intro.js"
        parts.append('<link rel="stylesheet" href="%s%s?v=%s">' % (prefix, css, asset_version(css)))
        parts.append("<script>window.ENV_INTRO=%s;</script>" % json.dumps(intro, ensure_ascii=False))
        parts.append('<script src="%s%s?v=%s" defer></script>' % (prefix, js, asset_version(js)))
    parts.append(INJECT_END)
    return html.replace("</head>", "".join(parts) + "</head>", 1)


def build(src, out):
    print("Page", src)
    html = fetch(src).decode("utf-8")
    depth = out.count("/")
    prefix = "../" * depth

    # 1. localize assets
    urls = sorted(set(ASSET_RE.findall(html)), key=len, reverse=True)
    for u in urls:
        if u.endswith("/"):
            continue
        loc = download(u)
        if loc != u:
            html = html.replace(u, prefix + loc)

    # 2. rewrite page-to-page links
    for remote, local in sorted(LINK_MAP.items(), key=lambda kv: -len(kv[0])):
        if out.startswith("vinhphuong/") and local.startswith("vinhphuong/"):
            local = "./"
        elif out.startswith("vinhphuong/") and local == "./":
            local = "../"
        html = re.sub(r'(href="|"dw":")' + re.escape(remote) + r'(?=")', r"\g<1>" + local, html)

    # 3. drop host-only tracker script and canonical/og:url pointing at the old host
    html = re.sub(r'<script src="/_osh/collect\.js"[^>]*></script>', "", html)
    html = re.sub(r'<link rel="canonical"[^>]*>', "", html)
    html = re.sub(r'<meta property="og:url"[^>]*>', "", html)

    # 4. let the opening (envelope) animation wait for its images
    html = inject_open_gate(html, out)
    if out == INVITE_PAGE:
        html = inject_invite_entry(html)

    dest = os.path.join(ROOT, out)
    os.makedirs(os.path.dirname(dest) or ROOT, exist_ok=True)
    with open(dest, "w", encoding="utf-8", newline="") as f:
        f.write(html)
    print("  ->", out, "| remaining remote ladicdn refs:",
          len(re.findall(r"w\.ladicdn\.com/(?!v5/source/['\"])", html)))


if __name__ == "__main__":
    for src, out in PAGES.items():
        build(src, out)
