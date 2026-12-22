"""Generate a sitemap from public static pages with self-referencing canonicals."""

import argparse
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1] / "public-website"
ORIGIN = "https://www.dagehk.com/"
EXCLUDED = {
    "admin",
    "api",
    "login",
    "orders",
    "order",
    "account",
    "profile",
    "assets",
    "privacy",
    "terms",
    "data-deletion",
}
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
UPDATE_NOTE_RE = re.compile(r"(?:內容更新|最近更新)：(\d{4})年(\d{1,2})月(\d{1,2})日")


class PageMetadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonical = []
        self.noindex = False
        self.last_modified = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and "canonical" in attrs.get("rel", "").lower().split():
            self.canonical.append(attrs.get("href", ""))
        if tag == "meta" and attrs.get("name", "").lower() in {"robots", "googlebot", "baiduspider"}:
            directives = set(attrs.get("content", "").lower().replace(",", " ").split())
            self.noindex |= bool(directives & {"noindex", "none"})
        if tag == "meta" and attrs.get("name", "").lower() == "last-modified" and self.last_modified is None:
            value = attrs.get("content", "").strip()
            if ISO_DATE_RE.match(value):
                self.last_modified = value


def extract_lastmod(html, metadata):
    if metadata.last_modified:
        return metadata.last_modified
    match = UPDATE_NOTE_RE.search(html)
    if match:
        year, month, day = (int(part) for part in match.groups())
        return f"{year:04d}-{month:02d}-{day:02d}"
    return None


def generate_sitemap(root=ROOT):
    urls = {}
    for page in sorted(root.rglob("*.html")):
        relative = page.relative_to(root)
        if any(part.lower() in EXCLUDED for part in relative.parts):
            continue
        path = relative.parent.as_posix() + "/" if relative.name == "index.html" else relative.as_posix()
        if path == "./":
            path = ""
        url = urljoin(ORIGIN, path)
        html = page.read_text(encoding="utf-8")
        metadata = PageMetadata()
        metadata.feed(html)
        # Canonical is an explicit opt-in, and avoids including old redirected copies.
        if not metadata.noindex and metadata.canonical == [url] and urlparse(url).netloc == urlparse(ORIGIN).netloc:
            urls[url] = extract_lastmod(html, metadata)
    if ORIGIN not in urls:
        raise ValueError("Homepage must have a self-referencing canonical URL")
    entries = []
    for url in sorted(urls):
        lastmod = urls[url]
        if lastmod:
            entries.append(f"  <url><loc>{escape(url)}</loc><lastmod>{escape(lastmod)}</lastmod></url>")
        else:
            entries.append(f"  <url><loc>{escape(url)}</loc></url>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sitemap = ROOT / "sitemap.xml"
    content = generate_sitemap()
    if args.check:
        if not sitemap.exists() or sitemap.read_text(encoding="utf-8") != content:
            raise SystemExit("sitemap.xml is out of date; run scripts/generate_website_sitemap.py")
    else:
        sitemap.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    main()
