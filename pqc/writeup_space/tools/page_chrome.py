"""Head, header, footer and floating controls shared by the two pages,
with the markup that Hugo and PaperMod emit on zlaabsi.github.io."""
import json, re
V = "20261213p"
MODEL = "https://huggingface.co/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier"


def ext_blank(html):
    """Open all external http(s) links in a new tab so HF Static Space's
    cross-origin iframe never hits X-Frame-Options: DENY (blank white page)."""
    return re.sub(
        r'<a\s+((?:(?!target=)[^>])*?href="https?://[^"]+"(?:(?!target=)[^>])*)>',
        r'<a \1 target="_blank" rel="noopener">',
        html,
    )

MOON = '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>'
SUN = ('<circle cx="12" cy="12" r="5"></circle><line x1="12" y1="1" x2="12" y2="3"></line><line x1="12" y1="21" x2="12" y2="23"></line>'
       '<line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line><line x1="1" y1="12" x2="3" y2="12"></line>'
       '<line x1="21" y1="12" x2="23" y2="12"></line><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>')
STROKE = 'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
SVG = 'xmlns="http://www.w3.org/2000/svg"'


def head(title, desc):
    mj = ('MathJax={tex:{inlineMath:[["$","$"],["\\\\(","\\\\)"]],displayMath:[["$$","$$"],["\\\\[","\\\\]"]],processEscapes:true,processEnvironments:true},'
          'options:{skipHtmlTags:["script","noscript","style","textarea","pre","code"]}}')
    return "\n".join([
        "<!doctype html>",
        '<html lang="en" dir="auto" data-theme="light">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1,shrink-to-fit=no">',
        f"<title>{title} | Zakaria Laabsi</title>",
        f'<meta name="description" content="{desc}">',
        '<meta name="author" content="Zakaria Laabsi">',
        '<meta name="theme-color" content="#2e2e33">',
        f'<meta property="og:title" content="{title}">',
        f'<meta property="og:description" content="{desc}">',
        '<meta property="og:type" content="article">',
        '<meta property="og:image" content="https://zlaabsi-crypto-frontier.static.hf.space/thumbnail.png">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta name="twitter:card" content="summary_large_image">',
        '<meta name="twitter:image" content="https://zlaabsi-crypto-frontier.static.hf.space/thumbnail.png">',
        '<script>try{localStorage.getItem("pref-theme")==="dark"&&(document.documentElement.dataset.theme="dark")}catch(e){}</script>',
        '<link rel="preconnect" href="https://fonts.googleapis.com">',
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Source+Serif+4:ital,opsz,wght@0,8..60,300..900;1,8..60,300..900&display=swap">',
        f'<link rel="stylesheet" href="style.css?v={V}">',
        f'<link rel="stylesheet" href="figures.css?v={V}">',
        f"<script>{mj}</script>",
        '<script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>',
        f'<script type="module" async src="js/index.js?v={V}"></script>',
        "<noscript><style>#theme-toggle,.top-link{display:none}</style></noscript>",
        "</head>",
        "",
    ])


def header(active):
    items = [("index.html", "Writeup", "writeup"), ("explorable.html", "Explorable", "explorable"), ("https://crypto-frontier-workbench.lovable.app", "Workbench", "workbench"), (MODEL, "Model", "model"), ("https://zlaabsi.github.io/posts/", "Blog", "blog")]
    lis = ""
    for href, text, key in items:
        cls = ' class="active"' if key == active else ""
        ext = ' target="_blank" rel="noopener"' if href.startswith("http") else ""
        lis += f'<li><a href="{href}" title="{text}"{cls}{ext}><span>{text}</span></a></li>'
    return (
        '<body id="top">\n<header class="header"><nav class="nav"><div class="logo"><a href="https://zlaabsi.github.io/" title="Zakaria Laabsi" target="_blank" rel="noopener">Zakaria Laabsi</a>'
        '<div class="logo-switches"><button id="theme-toggle" title="Toggle theme" aria-label="Toggle theme">'
        f'<svg id="moon" {SVG} width="24" height="18" viewBox="0 0 24 24" {STROKE}>{MOON}</svg>'
        f'<svg id="sun" {SVG} width="24" height="18" viewBox="0 0 24 24" {STROKE}>{SUN}</svg>'
        f'</button></div></div><ul id="menu">{lis}</ul></nav></header>\n'
    )


SHARE = (
    f'<details class="share-top"><summary><svg {SVG} width="15" height="15" viewBox="0 0 24 24" {STROKE} aria-hidden="true"><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"></path><polyline points="16 6 12 2 8 6"></polyline><line x1="12" y1="2" x2="12" y2="15"></line></svg>Share</summary>'
    '<div class="share-top__menu share-icons">'
    f'<a data-share="x" aria-label="Share on X" title="X" href="https://x.com/intent/post" target="_blank" rel="noopener"><svg {SVG} width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"></path></svg></a>\n'
    f'<a data-share="linkedin" aria-label="Share on LinkedIn" title="LinkedIn" href="https://www.linkedin.com/sharing/share-offsite/" target="_blank" rel="noopener"><svg {SVG} width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433a2.062 2.062 0 1 1 0-4.125 2.062 2.062 0 0 1 0 4.125zM7.119 20.452H3.555V9h3.564v11.452z"></path></svg></a>\n'
    f'<a data-share="email" aria-label="Share by email" title="Email" href="mailto:"><svg {SVG} width="16" height="16" viewBox="0 0 24 24" {STROKE} aria-hidden="true"><rect x="2" y="4" width="20" height="16" rx="2"></rect><path d="m22 7-10 6L2 7"></path></svg></a>\n'
    f'<button type="button" data-share="copy" aria-label="Copy link" title="Copy link" hidden><svg {SVG} width="16" height="16" viewBox="0 0 24 24" {STROKE} aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"></path><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"></path></svg></button>'
    "</div></details>"
)

FOOT = (
    '<footer class="footer"><span>&copy; 2026 <a href="https://zlaabsi.github.io/" target="_blank" rel="noopener">Zakaria Laabsi</a></span> ·\n'
    '<span>Design and figure toolkit of <a href="https://zlaabsi.github.io/posts/olala-architecture/" target="_blank" rel="noopener">zlaabsi.github.io</a></span></footer>\n'
    f'<a href="#top" aria-label="go to top" title="Go to Top" class="top-link" id="top-link"><svg {SVG} viewBox="0 0 12 6" fill="currentColor"><path d="M12 6H0l6-6z"></path></svg></a>\n'
    '<button type="button" class="theme-toggle-float" id="theme-toggle-float" aria-label="Toggle theme" title="Toggle theme">\n'
    f'<svg class="is-moon" {SVG} viewBox="0 0 24 24" {STROKE}>{MOON}</svg>\n'
    f'<svg class="is-sun" {SVG} viewBox="0 0 24 24" {STROKE}>{SUN}</svg>\n'
    "</button>\n"
    f'<script src="js/page.js?v={V}"></script>\n<script src="js/glossary.js?v={V}"></script>\n</body>\n</html>\n'
)


def fig(name, caption, more=None, fid=None):
    idattr = f' id="{fid}"' if fid else ""
    extra = f' <span class="ol-more">In the article: <a href="{more[0]}">{more[1]}</a></span>' if more else ""
    return (
        f'<figure class="ol-fig" data-fig="{name}"{idattr}>\n  <div class="ol-stage is-loading"></div>\n'
        f"  <figcaption>{caption}{extra}</figcaption>\n"
        "  <noscript><p>This figure is interactive and needs JavaScript. The surrounding text describes what it shows.</p></noscript>\n</figure>"
    )
