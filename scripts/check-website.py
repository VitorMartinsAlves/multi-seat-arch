"""Validate static website routing, metadata and internal navigation."""
from html.parser import HTMLParser
from pathlib import Path
import json
from urllib.parse import urlsplit, unquote
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1] / "docs"
BASE = "https://vitormartinsalves.github.io/multi-seat-arch/"
PAGES = ("index.html", "pt-br/index.html", "guide/one-pc-two-users/index.html",
         "pt-br/guia/dois-usuarios-no-mesmo-pc/index.html")

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []
        self.canonical = []
        self.alts = {}
        self.h1 = 0
        self.description = ""
        self.title = 0
        self.lang = ""
        self.ld = []
        self.in_ld = False
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            assert a["id"] not in self.ids, ("duplicate id", a["id"])
            self.ids.add(a["id"])
        if tag == "html": self.lang = a.get("lang", "")
        if tag == "h1": self.h1 += 1
        if tag == "title": self.title += 1
        if tag == "meta" and a.get("name") == "description":
            self.description = a.get("content", "")
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical.append(a["href"])
        if tag == "link" and a.get("rel") == "alternate":
            self.alts[a["hreflang"]] = a["href"]
        if tag == "a": self.links.append(a["href"])
        if tag in ("img", "script") and "src" in a:
            self.links.append(a["src"])
        if tag == "img": assert a.get("alt"), "missing alt"
        if tag == "link" and a.get("rel") in ("icon", "stylesheet"):
            self.links.append(a["href"])
        if tag == "script" and a.get("type") == "application/ld+json":
            self.in_ld = True
    def handle_data(self, data):
        if self.in_ld: self.ld.append(json.loads(data))
    def handle_endtag(self, tag):
        if tag == "script": self.in_ld = False

pages = {}
for name in PAGES:
    path = ROOT / name
    page = Page()
    page.feed(path.read_text(encoding="utf-8"))
    expected = BASE + name.removesuffix("index.html")
    assert page.canonical == [expected], name
    assert page.h1 == page.title == 1 and page.description, name
    assert page.lang in ("en", "pt-BR"), name
    assert set(page.alts) == {"en", "pt-BR", "x-default"}, name
    assert page.ld and page.ld[0]["url"] == expected, name
    pages[path.resolve()] = page
canon = {p.canonical[0]: p for p in pages.values()}
for path, page in pages.items():
    for lang, url in page.alts.items():
        assert url in canon, (path, url)
        if lang != "x-default":
            assert canon[url].lang == lang
        assert canon[url].alts == page.alts, (path, "nonreciprocal alternate")
    for link in page.links:
        url = urlsplit(link)
        if url.scheme or url.netloc: continue
        target = (path.parent / unquote(url.path)).resolve() if url.path else path
        if target.is_dir(): target /= "index.html"
        assert target.is_relative_to(ROOT.resolve()) and target.is_file(), (path, link)
        if url.fragment:
            assert target in pages and url.fragment in pages[target].ids, (path, link)
ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
urls = {e.text for e in ET.parse(ROOT / "sitemap.xml").findall("s:url/s:loc", ns)}
assert urls == set(canon), urls
assert (ROOT / ".nojekyll").is_file()
import struct
import zlib
png = (ROOT / "assets/social-preview.png").read_bytes()
assert png[:8] == b"\x89PNG\r\n\x1a\n"
assert struct.unpack(">II", png[16:24]) == (1200, 630)
offset = 8
idat = []
while offset < len(png):
    length = struct.unpack(">I", png[offset:offset+4])[0]
    kind = png[offset+4:offset+8]
    data = png[offset+8:offset+8+length]
    checksum = struct.unpack(">I", png[offset+8+length:offset+12+length])[0]
    assert zlib.crc32(kind + data) & 0xffffffff == checksum
    if kind == b"IDAT": idat.append(data)
    offset += length + 12
assert len(zlib.decompress(b"".join(idat))) == 1201 * 630
print("Validated four pages, reciprocal hreflang, canonical URLs, metadata, JSON-LD, local links, assets and sitemap.")
