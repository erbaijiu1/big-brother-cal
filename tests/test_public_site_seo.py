import json
import importlib.util
import re
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree
import unittest


SITE = Path(__file__).resolve().parents[1] / "public-website"
DOMAIN = "www.dagehk.com"


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonical = []
        self.links = []
        self.schemas = []
        self.description = []
        self.title_count = 0
        self.noindex = False
        self._schema_text = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical.append(attrs.get("href"))
        if tag == "title":
            self.title_count += 1
        if tag == "meta" and attrs.get("name", "").lower() == "description":
            self.description.append(attrs.get("content", ""))
        if tag == "meta" and attrs.get("name", "").lower() in {"robots", "googlebot", "baiduspider"}:
            directives = set(attrs.get("content", "").lower().replace(",", " ").split())
            self.noindex |= bool(directives & {"noindex", "none"})
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self._schema_text = ""

    def handle_data(self, data):
        if self._schema_text is not None:
            self._schema_text += data

    def handle_endtag(self, tag):
        if tag == "script" and self._schema_text is not None:
            self.schemas.append(json.loads(self._schema_text))
            self._schema_text = None


def local_page(url):
    path = urlparse(url).path.lstrip("/")
    candidate = SITE / path
    return candidate / "index.html" if candidate.is_dir() or not path else candidate


class PublicSiteSeoTest(unittest.TestCase):
    def test_sitemap_excludes_private_duplicate_and_noindex_pages(self):
        spec = importlib.util.spec_from_file_location(
            "website_sitemap", SITE.parent / "scripts/generate_website_sitemap.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def page(name, canonical, robots="", extra=""):
                target = root / name / "index.html"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    f'<link rel="canonical" href="{canonical}">'
                    f'<meta name="robots" content="{robots}">{extra}', encoding="utf-8"
                )

            page("", module.ORIGIN, extra='<meta name="last-modified" content="2026-12-21">')
            page("public", module.ORIGIN + "public/", extra="<p>內容更新：2026年12月5日</p>")
            page("account", module.ORIGIN + "account/")
            page("duplicate", module.ORIGIN + "public/")
            page("hidden", module.ORIGIN + "hidden/", "none")
            for legal in ("logistics/privacy", "logistics/terms", "logistics/data-deletion"):
                page(legal, module.ORIGIN + legal + "/")
            result = module.generate_sitemap(root)
            self.assertIn(f"<loc>{module.ORIGIN}</loc><lastmod>2026-12-21</lastmod>", result)
            self.assertIn(f"<loc>{module.ORIGIN}public/</loc><lastmod>2026-12-05</lastmod>", result)
            for name in ("account", "duplicate", "hidden", "logistics/privacy", "logistics/terms", "logistics/data-deletion"):
                self.assertNotIn(module.ORIGIN + name + "/", result)

    def test_sitemap_pages_and_canonical_urls(self):
        subprocess.run(
            [sys.executable, str(SITE.parent / "scripts/generate_website_sitemap.py"), "--check"],
            check=True,
        )
        sitemap = ElementTree.parse(SITE / "sitemap.xml")
        url_nodes = [element for element in sitemap.iter() if element.tag.endswith("}url")]
        urls = [
            next(child.text for child in node if child.tag.endswith("}loc"))
            for node in url_nodes
        ]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertIn(f"https://{DOMAIN}/logistics/guides/", urls)
        for node in url_nodes:
            lastmod = next((child.text for child in node if child.tag.endswith("}lastmod")), None)
            self.assertIsNotNone(lastmod)
            self.assertRegex(lastmod, r"^\d{4}-\d{2}-\d{2}$")
        for legal_path in ("/logistics/privacy/", "/logistics/terms/", "/logistics/data-deletion/"):
            legal_url = f"https://{DOMAIN}{legal_path}"
            self.assertNotIn(legal_url, urls)
            legal_page = local_page(legal_url)
            self.assertTrue(legal_page.is_file())
            legal_parser = PageParser()
            legal_parser.feed(legal_page.read_text(encoding="utf-8"))
            self.assertFalse(legal_parser.noindex)
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(urlparse(url).netloc, DOMAIN)
                page = local_page(url)
                self.assertTrue(page.is_file())
                parser = PageParser()
                parser.feed(page.read_text(encoding="utf-8"))
                self.assertEqual(parser.canonical, [url])
                self.assertEqual(parser.title_count, 1)
                self.assertEqual(len(parser.description), 1)
                self.assertTrue(parser.description[0].strip())
                self.assertFalse(parser.noindex)
                if urlparse(url).path.startswith("/logistics/") and parser.schemas:
                    breadcrumb = next(s for s in parser.schemas if s.get("@type") == "BreadcrumbList")
                    self.assertEqual(breadcrumb["itemListElement"][-1]["item"], url)

    def test_reveal_sections_stay_visible_on_initial_render(self):
        css = (SITE / "assets/site.css").read_text(encoding="utf-8")
        match = re.search(r"\.reveal-ready\s+\[data-reveal\]\s*\{([^}]*)\}", css)
        self.assertIsNotNone(match)
        self.assertNotRegex(match.group(1), r"opacity\s*:\s*0(?:\D|$)")

    def test_guide_is_reachable_and_internal_pages_exist(self):
        homepage = PageParser()
        homepage.feed((SITE / "index.html").read_text(encoding="utf-8"))
        self.assertIn("/logistics/guides/", homepage.links)
        for page in (SITE / "logistics").rglob("index.html"):
            parser = PageParser()
            parser.feed(page.read_text(encoding="utf-8"))
            for link in parser.links:
                parsed = urlparse(link)
                if parsed.scheme or parsed.netloc or not parsed.path.startswith("/"):
                    continue
                with self.subTest(page=page, link=link):
                    self.assertTrue(local_page(link).is_file())


if __name__ == "__main__":
    unittest.main()
