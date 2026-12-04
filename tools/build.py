"""Clone the two LadiPage wedding pages into a self-contained static site.

Usage: python tools/build.py   (run from the repo root)
Outputs: index.html (thiệp mời), vinhphuong/index.html (trang chính), assets/
"""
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


def inject_open_gate(html):
    """Hold the first section's entrance animations until its images are loaded.

    Ladi starts the animations as soon as the DOM is ready; served from GitHub Pages the
    big envelope PNGs often arrive after the effect has played, so visitors only see the
    final state. We hide SECTION1 and pause its animations until its background images
    have loaded (or GATE_TIMEOUT_MS passes), then release them so the effect plays in full.
    """
    m = re.search(r'<div id="SECTION1".*?(?=<div id="SECTION2")', html, re.S)
    if not m:
        return html
    ids = set(re.findall(r'id="([A-Z]+\d+)"', m.group(0)))
    urls = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*background-image:\s*url\([^{}]*)\}", html):
        if set(re.findall(r"#([A-Z]+\d+)", sel)) & ids:
            for u in re.findall(r'url\("([^"]+)"\)', body):
                if u not in urls:
                    urls.append(u)
    if not urls:
        return html
    preload = "".join('<link rel="preload" as="image" href="%s">' % u for u in urls)
    gate = (
        '<style id="open-gate-style">html.open-gate #SECTION1{visibility:hidden}'
        "html.open-gate #SECTION1 *{animation-play-state:paused!important}</style>"
        "<script id=\"open-gate\">(function(){var d=document.documentElement;d.classList.add('open-gate');"
        "var u=%s,n=u.length,done=false;function go(){if(!done){done=true;d.classList.remove('open-gate');}}"
        "u.forEach(function(s){var i=new Image();i.onload=i.onerror=function(){if(--n<=0)go();};i.src=s;});"
        "setTimeout(go,%d);})();</script>" % (str(urls).replace("'", '"'), GATE_TIMEOUT_MS)
    )
    return html.replace("</head>", preload + gate + "</head>", 1)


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
    html = inject_open_gate(html)

    dest = os.path.join(ROOT, out)
    os.makedirs(os.path.dirname(dest) or ROOT, exist_ok=True)
    with open(dest, "w", encoding="utf-8", newline="") as f:
        f.write(html)
    print("  ->", out, "| remaining remote ladicdn refs:",
          len(re.findall(r"w\.ladicdn\.com/(?!v5/source/['\"])", html)))


if __name__ == "__main__":
    for src, out in PAGES.items():
        build(src, out)
