"""Package the published read-only dashboard as one browser-openable file."""

import html
import json
import re
from pathlib import Path

from export_site import OUTPUT
from fetch import ROOT


OFFLINE = ROOT / "runs" / "CA-Evidence-Offline.html"
CONTENT = re.compile(r'<div class="content">(.*)</div>\s*</main>', re.DOTALL)
INTERNAL_LINK = re.compile(r'(\bhref=")(/(?!/)[^"]*)(")')


def offline_links(source):
    return INTERNAL_LINK.sub(lambda match: f'{match[1]}#{match[2]}{match[3]}', source)


def build():
    homepage = (OUTPUT / "index.html").read_text(encoding="utf-8")
    pages = {}
    for path in sorted(OUTPUT.rglob("index.html")):
        document = path.read_text(encoding="utf-8")
        content = CONTENT.search(document)
        if not content:
            raise ValueError(f"Missing page content: {path}")
        relative = path.parent.relative_to(OUTPUT).as_posix()
        route = "/" if relative == "." else f"/{relative}/"
        title = re.search(r"<title>(.*?)</title>", document).group(1)
        pages[route] = {"html": offline_links(content[1]), "title": html.unescape(title)}

    css = (OUTPUT / "static/dashboard.css").read_text(encoding="utf-8")
    filters = (OUTPUT / "static/published.js").read_text(encoding="utf-8")
    filters = filters.replace("new URL(window.location.href)",
                              'new URL(location.hash.slice(1) || "/", "https://offline.invalid")')
    filters = filters.replace('window.history.replaceState(null, "", url);',
                              'window.history.replaceState(null, "", "#" + url.pathname + url.search);')
    data = json.dumps(pages, ensure_ascii=False).replace("<", r"\u003c")
    routing = """
function currentRoute() {
  return new URL(location.hash.slice(1) || "/", "https://offline.invalid");
}

function renderPage() {
  const url = currentRoute();
  const path = url.pathname.endsWith("/") ? url.pathname : url.pathname + "/";
  const content = document.querySelector(".content");
  const page = offlinePages[path];
  if (!page) {
    content.innerHTML = '<h1>Page not found</h1><p><a href="#/">Open dashboard</a></p>';
    return;
  }
  content.innerHTML = page.html;
  document.title = page.title;
  for (const link of document.querySelectorAll(".sidebar nav a")) {
    const section = link.getAttribute("href").slice(1);
    if (path === section || (section !== "/" && path.startsWith(section))) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  }
  initializeFilters();
  window.scrollTo(0, 0);
}

window.addEventListener("hashchange", () => {
  if (location.hash !== "#main") renderPage();
});
renderPage();
"""
    result = re.sub(r'<link rel="stylesheet" href="/static/dashboard.css">', lambda _: f"<style>{css}</style>", homepage)
    result = offline_links(result)
    result = result.replace('<script defer src="/static/published.js"></script>', "")
    result = result.replace("Published archive", "Offline snapshot")
    scripts = (
        f'<script type="application/json" id="offline-pages">{data}</script>\n'
        '<script>const offlinePages = JSON.parse(document.getElementById("offline-pages").textContent);\n'
        f"function initializeFilters() {{\n{filters}\n}}\n{routing}</script>\n"
    )
    result = result.replace("</body>", scripts + "</body>")
    OFFLINE.parent.mkdir(exist_ok=True)
    OFFLINE.write_text(result, encoding="utf-8")
    print(f"{len(pages)} pages packaged: {OFFLINE}")


if __name__ == "__main__":
    build()

