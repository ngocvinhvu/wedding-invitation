"""Clone the two LadiPage wedding pages into a self-contained static site.

Usage: python tools/build.py   (run from the repo root)
Outputs: index.html (thiệp mời), vinhphuong/index.html (trang chính), assets/
"""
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

# Closed-envelope intro for the main page: ids of the page's own envelope pieces.
# back = open envelope (top `fold` share is the open flap), front = front pocket,
# seal = wax seal, paper = section background.
ENVELOPE_INTRO = {
    "vinhphuong/index.html": {
        "back": "IMAGE5", "front": "IMAGE9", "seal": "IMAGE15", "paper": "IMAGE3",
        "fold": 0.43, "hint": "Chạm để mở thiệp",
    },
}

INJECT_START, INJECT_END = "<!-- build:open-gate -->", "<!-- /build:open-gate -->"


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
        cfg = dict(intro, urls={intro[k]: urls_by_id[intro[k]] for k in ("back", "front", "seal", "paper")
                                if intro[k] in urls_by_id})
        parts.append('<link rel="stylesheet" href="%sassets/intro/envelope-intro.css">' % prefix)
        parts.append("<script>window.ENV_INTRO=%s;</script>" % json.dumps(cfg, ensure_ascii=False))
        parts.append('<script src="%sassets/intro/envelope-intro.js" defer></script>' % prefix)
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

    dest = os.path.join(ROOT, out)
    os.makedirs(os.path.dirname(dest) or ROOT, exist_ok=True)
    with open(dest, "w", encoding="utf-8", newline="") as f:
        f.write(html)
    print("  ->", out, "| remaining remote ladicdn refs:",
          len(re.findall(r"w\.ladicdn\.com/(?!v5/source/['\"])", html)))


if __name__ == "__main__":
    for src, out in PAGES.items():
        build(src, out)
