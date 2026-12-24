"""Check the generated site's links, anchors, titles and XML before publishing."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.links = []
        self.ids = set()
        self.headings = 0
        self.title = False

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if "id" in attrs:
            assert attrs["id"] not in self.ids, f"Duplicate id: {self.path}: {attrs['id']}"
            self.ids.add(attrs["id"])
        if tag == "h1":
            self.headings += 1
        if tag == "title":
            self.title = True
        if tag in ("a", "link") and "href" in attrs:
            self.links.append(attrs["href"])
        if tag in ("img", "script") and "src" in attrs:
            self.links.append(attrs["src"])
        if tag == "img":
            assert attrs.get("alt"), f"Missing image alt: {self.path}"


pages = {}
for path in DOCS.rglob("*.html"):
    page = Page(path)
    page.feed(path.read_text(encoding="utf-8"))
    assert page.headings == 1, f"Expected one H1: {path}"
    assert page.title, f"Missing title: {path}"
    pages[path.resolve()] = page

link_count = 0
for path, page in pages.items():
    for url in page.links:
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc:
            continue
        target = (path.parent / unquote(parsed.path)).resolve() if parsed.path else path
        if target.is_dir():
            target = target / "index.html"
        assert target.is_relative_to(DOCS.resolve()), f"Link escapes public site: {path}: {url}"
        assert target.exists(), f"Broken link: {path}: {url}"
        if parsed.fragment and target in pages:
            assert parsed.fragment in pages[target].ids, f"Broken anchor: {path}: {url}"
        link_count += 1

for name in ("sitemap.xml", "feed.xml"):
    ET.parse(DOCS / name)

config = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
wan = json.loads((ROOT / "wan.json").read_text(encoding="utf-8"))
books = [config["book"], wan]
assert len(pages) == 2 + sum(1 + len(book["chapters"]) for book in books)
feed_items = ET.parse(DOCS / "feed.xml").findall("channel/item")
urls = {item.findtext("link") for item in feed_items}
assert len(urls) == len(feed_items) == sum(len(book["chapters"]) for book in books)
for book in books:
    catalog = DOCS / book["slug"] / "index.html"
    assert catalog.is_file() and book["title"] in catalog.read_text(encoding="utf-8")
    for chapter in book["chapters"]:
        assert f'{config["url"]}/{book["slug"]}/{chapter["id"]}/' in urls
        assert (catalog.parent / chapter["id"] / "index.html").is_file()
# The current publication deliberately leaves the handbook and its author unnamed.
unnamed_book_terms = tuple("".join(chr(code) for code in codes) for codes in (
    (0x6bdb, 0x9009), (0x6bdb, 0x9078),
    (0x6bdb, 0x6cfd, 0x4e1c), (0x6bdb, 0x6fa4, 0x6771),
))
public_text_files = list(DOCS.rglob("*.html")) + list(DOCS.glob("*.xml"))
public_text_files += list((ROOT / "content").rglob("*.md"))
public_text_files += [ROOT / "build.py", ROOT / "site.json", ROOT / "wan.json", ROOT / "README.md"]
for path in public_text_files:
    text = path.read_text(encoding="utf-8")
    assert not any(term in text for term in unnamed_book_terms), f"Named handbook reference: {path}"
assert not (DOCS / "assets" / "meiji-cover.png").exists(), "Obsolete cover remains in public output"
for path in pages:
    text = path.read_text(encoding="utf-8")
    assert "陈砚" not in text and "毛教员" not in text, f"Previous protagonist in public page: {path}"
    assert "禁言" not in text and "处罚通知" not in text, f"Private publishing history in public page: {path}"

print(json.dumps({"pages": len(pages), "local_links": link_count, "xml": "valid", "public_content": "passed"}, ensure_ascii=False))
