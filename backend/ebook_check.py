"""Free ebook check and fix (owner, 2026-12-24). An author uploads an EPUB; we run the official EPUBCheck (W3C, free,
MIT licence), repair what is safe to repair, and run EPUBCheck again on the repaired copy, so "fixed" is always a
second, independent answer. No account, no AI, no cost per use.

- Nothing is kept: the file lives in a temporary folder for the length of one request.
- Words are never changed. A page is only rebuilt if every letter on it is the same afterwards.
- What needs the author (a missing picture, a missing chapter, a small cover) is explained, never guessed at.
- One ebook at a time: the checker is a Java program and the server is small.
"""
from __future__ import annotations

import asyncio
import html
import importlib.util
import io
import json
import logging
import posixpath
import re
import subprocess
import tempfile
import time
import uuid
import zipfile
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import quote, unquote

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from lxml import etree
from lxml import html as lhtml

log = logging.getLogger("ebook_check")

MAX_MB = 50
MAX_UNPACKED = 120 * 1024 * 1024        # a small zip can unpack into something huge
MAX_FILES = 4000
PER_HOUR = 30                           # checks + downloads per visitor
JAVA_MEMORY = "-Xmx320m"
JAVA_SECONDS = 90
WAIT_SECONDS = 60

OPF, DC, XH = "http://www.idpf.org/2007/opf", "http://purl.org/dc/elements/1.1/", "http://www.w3.org/1999/xhtml"
NCX, EP, XML = "http://www.daisy.org/z3986/2005/ncx/", "http://www.idpf.org/2007/ops", "http://www.w3.org/XML/1998/namespace"
CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"
SVG, MATH = "http://www.w3.org/2000/svg", "http://www.w3.org/1998/Math/MathML"

TYPES = {"xhtml": "application/xhtml+xml", "html": "application/xhtml+xml", "htm": "application/xhtml+xml", "css": "text/css",
         "ncx": "application/x-dtbncx+xml", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif",
         "svg": "image/svg+xml", "webp": "image/webp", "js": "text/javascript", "mp3": "audio/mpeg", "mp4": "video/mp4",
         "ttf": "font/ttf", "otf": "font/otf", "woff": "font/woff", "woff2": "font/woff2"}
# other names the standard also accepts, so we leave them alone
ALSO_FINE = {"js": {"application/javascript", "application/ecmascript"}, "mp4": {"audio/mp4"},
             "ttf": {"application/font-sfnt", "application/vnd.ms-opentype", "application/x-font-ttf", "application/x-font-truetype"},
             "otf": {"application/font-sfnt", "application/vnd.ms-opentype", "application/x-font-opentype"},
             "woff": {"application/font-woff"}, "html": {"application/x-dtbook+xml"}}
FONT_SCRAMBLE = {"http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC"}


class CannotRead(Exception):
    """A plain-English reason we can't open this file."""


# ---------- opening the file ----------
def _xml(raw: bytes):
    return etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False))


def _dump(root) -> bytes:
    return etree.tostring(root.getroottree(), encoding="utf-8", xml_declaration=True)


def open_book(raw: bytes) -> dict:
    """-> {name in the zip: bytes}, in order."""
    if raw[:5] == b"%PDF-":
        raise CannotRead("That's a PDF, not an ebook file. A PDF is for printing: check it with the free Print Failure Audit. For an ebook, save your book as EPUB.")
    if raw[60:68] in (b"BOOKMOBI", b"TEXtREAd"):
        raise CannotRead("That's an older Kindle file (MOBI). Save your book as EPUB from the program you wrote it in, then check that.")
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        infos = [i for i in z.infolist() if not i.is_dir()]
    except Exception:  # noqa: BLE001 - whatever is wrong, the file can't be opened
        raise CannotRead("We couldn't open that file. It may be damaged or not a real EPUB. Export it again from the program you made it in.")
    if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_UNPACKED:
        raise CannotRead("That ebook is too big for the free checker once it's unpacked.")
    names = {i.filename for i in infos}
    if "word/document.xml" in names:
        raise CannotRead("That's a Word file, not an ebook file yet. Save your book as EPUB first, then check that.")
    if not any(n.lower().endswith(".opf") for n in names):
        raise CannotRead("That doesn't look like an EPUB ebook. Save your book as EPUB and try again.")
    files, room = {}, MAX_UNPACKED
    try:
        for i in infos:
            if i.flag_bits & 1:
                raise CannotRead("That ebook is locked with a password, so we can't check it.")
            with z.open(i) as f:                      # never trust the size written in the zip
                data = f.read(room + 1)
            room -= len(data)
            if room < 0:
                raise CannotRead("That ebook is too big for the free checker once it's unpacked.")
            files[i.filename] = data
    except CannotRead:
        raise
    except Exception:  # noqa: BLE001
        raise CannotRead("Part of that ebook is damaged and can't be read. Export it again from the program you made it in.")
    enc = files.get("META-INF/encryption.xml")
    if enc:
        used = set(re.findall(rb'EncryptionMethod[^>]*Algorithm\s*=\s*["\']([^"\']+)', enc))
        if {u.decode("latin-1") for u in used} - FONT_SCRAMBLE or "META-INF/rights.xml" in files:
            raise CannotRead("That ebook is copy-protected (locked), so we can't check or fix it. Use the original file you made.")
    return files


def pack(files: dict) -> bytes:
    """The zip the standard asks for: 'mimetype' first and not compressed."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("mimetype", (2026, 1, 1, 0, 0, 0)), b"application/epub+zip", zipfile.ZIP_STORED)
        for name, data in files.items():
            if name != "mimetype":
                z.writestr(name, data)
    return out.getvalue()


# ---------- the official checker ----------
def _jar() -> Optional[str]:
    spec = importlib.util.find_spec("epubcheck")
    jar = Path(list(spec.submodule_search_locations)[0]) / "epubcheck.jar" if spec and spec.submodule_search_locations else None
    return str(jar) if jar and jar.exists() else None


def run_epubcheck(raw: bytes) -> list:
    """-> EPUBCheck's own messages (errors and warnings). Raises if it couldn't give an answer."""
    jar = _jar()
    if not jar:
        raise RuntimeError("epubcheck is not installed")
    with tempfile.TemporaryDirectory(prefix="ebook_") as d:
        (Path(d) / "book.epub").write_bytes(raw)
        r = subprocess.run(["java", JAVA_MEMORY, "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1", "-jar", jar, "book.epub", "--json", "out.json", "-q"],
                           cwd=d, capture_output=True, timeout=JAVA_SECONDS)
        out = Path(d) / "out.json"
        if not out.exists():
            raise RuntimeError(f"epubcheck gave no answer: {r.stderr[-300:]!r}")
        msgs = json.loads(out.read_text("utf-8"))["messages"]
    return [m for m in msgs if m["severity"] in ("FATAL", "ERROR", "WARNING")]


# EPUBCheck's codes in plain English: code -> (title, what the author can do)
PLAIN = {
    "RSC-001": ("A file your ebook needs is missing", "Export your ebook again. If a chapter or picture was moved or renamed, put it back first."),
    "RSC-007": ("A link or picture points to something that isn't in the ebook", "Put the missing picture or page back into your book, or delete the link, then export again."),
    "RSC-008": ("Your ebook uses a file it doesn't list", "Export your ebook again from the program you made it in."),
    "RSC-012": ("A link points to a spot that doesn't exist", "Find that link in your book and point it at the right place, or remove it."),
    "RSC-006": ("Your ebook tries to load something from the internet", "Ebooks have to carry their own pictures and fonts. Add the picture to the book itself."),
    "RSC-030": ("A link points to a file on someone's computer", "Find that link and change it to a normal web address, or remove it."),
    "RSC-031": ("A web link isn't secure (http instead of https)", "It will still work. Change it to https if the site has it."),
    "RSC-005": ("Some page code breaks the ebook rules", "Export the book again, or remove the formatting at the spot shown."),
    "RSC-016": ("A page is broken and may not open", "Open that chapter where you wrote it, clean up the spot shown, and export again."),
    "RSC-020": ("A web address in your book is written wrong", "Check the link at the spot shown for spaces or missing parts."),
    "RSC-017": ("Some page code is not quite right", "This is usually harmless."),
    "OPF-001": ("Your ebook doesn't say which kind of EPUB it is", "Export it again as EPUB 3."),
    "OPF-014": ("A page uses a feature it doesn't announce", "Export the ebook again."),
    "OPF-030": ("Your ebook's ID number isn't set up right", "Export the ebook again."),
    "OPF-031": ("The ebook's file list mentions something that isn't there", "Export the ebook again."),
    "OPF-033": ("Your ebook has no pages in its reading order", "Export the ebook again. The chapters aren't connected."),
    "OPF-034": ("The same chapter is listed twice", "Export the ebook again."),
    "OPF-043": ("A page is saved in a format ebook readers can't show", "Replace that page or picture with a normal one (JPG or PNG)."),
    "OPF-049": ("The reading order mentions a chapter that isn't there", "Export the ebook again and make sure every chapter is included."),
    "OPF-053": ("The date in your ebook is written in an unusual way", "This is usually harmless."),
    "OPF-054": ("The date in your ebook is empty", "Add the publication date, or take the empty one out."),
    "OPF-085": ("Your ebook's ID number is written in an unusual way", "This is usually harmless."),
    "OPF-092": ("The language in your ebook is written wrong", "Use a short language code, such as en for English."),
    "NCX-001": ("The ebook's ID number doesn't match in two places", "Export the ebook again."),
    "NAV-010": ("The table of contents has a link it shouldn't have", "Take links to outside websites out of the table of contents."),
    "NAV-011": ("The table of contents is out of order", "Put it in the same order as the chapters."),
    "PKG-008": ("The ebook file can't be read", "Export the ebook again."),
    "PKG-009": ("A file inside has a name some readers can't open", "Use only letters, numbers and dashes in picture and chapter file names."),
    "PKG-010": ("A file inside has a space in its name", "Use dashes instead of spaces in picture and chapter file names."),
    "PKG-012": ("A file inside has unusual letters in its name", "This is usually harmless."),
    "PKG-021": ("A picture is damaged", "Put a fresh copy of that picture into your book."),
    "PKG-022": ("A picture is saved under the wrong type of name", "Save that picture again as a JPG or PNG."),
    "CSS-008": ("There's a mistake in your ebook's styling", "Most readers will skip over it. Export the ebook again if a page looks wrong."),
    "MED-003": ("A picture is in a format ebooks can't show", "Save that picture as JPG or PNG."),
}
OTHER = ("Another problem the official checker found", "Export the ebook again. If it stays, send us the technical detail below.")
ASK_FOR = {"title": ("Your ebook doesn't say its title", "Type your book's title in the box, and we'll add it."),
           "author": ("Your ebook doesn't say who wrote it", "Type the author's name in the box, and we'll add it."),
           "language": ("Your ebook doesn't say what language it's in", "Pick your book's language, and we'll add it.")}


def explain(msgs: list) -> list:
    """One row per kind of problem, worst first."""
    rows = {}
    for m in msgs:
        code, text = m["ID"], m["message"]
        if re.search(r'missing required element "dc:(title|language|identifier)"', text):
            continue                    # these have their own row (we ask the author, or we fill it in)
        title, todo = PLAIN.get(code, OTHER)
        row = rows.setdefault((title, m["severity"] == "WARNING"), {
            "title": title, "todo": todo, "serious": m["severity"] != "WARNING", "count": 0, "where": [], "detail": f"{code}: {text}"[:300]})
        locs = m.get("locations") or []
        row["count"] += max(1, len(locs)) + (m.get("additionalLocations") or 0)
        for loc in locs:
            path = (loc.get("path") or "").split("book.epub/")[-1]
            spot = posixpath.basename(path) + (f", line {loc['line']}" if (loc.get("line") or 0) > 0 else "")
            if spot and path != "book.epub" and spot not in row["where"] and len(row["where"]) < 5:
                row["where"].append(spot)
    return sorted(rows.values(), key=lambda r: (not r["serious"], -r["count"]))


# ---------- the repairs ----------
def _letters_raw(raw: str) -> str:
    raw = re.sub(r"(?is)<!--.*?-->|<\?.*?\?>|<!doctype[^>]*>|<head\b.*?</head\s*>|<(script|style)\b.*?</\1\s*>|<title\b.*?</title\s*>", "", raw)
    return re.sub(r"\s+", "", html.unescape(re.sub(r"(?s)<[^>]*>", "", raw)))


def _letters_tree(root) -> str:
    body = root.find(f"{{{XH}}}body")
    if body is None:
        return ""
    return re.sub(r"\s+", "", "".join(body.xpath(".//text()[not(ancestor::*[local-name()='script' or local-name()='style'])]")))


_XML_OK = {"amp", "lt", "gt", "quot", "apos"}


def _entities(s: str) -> str:
    s = re.sub(r"&([A-Za-z][A-Za-z0-9]*);", lambda m: m.group(0) if m.group(1) in _XML_OK
               else "".join(f"&#{ord(c)};" for c in html.entities.html5[m.group(1) + ";"]) if m.group(1) + ";" in html.entities.html5
               else m.group(0), s)
    return re.sub(r"&(?!#\d+;|#x[0-9A-Fa-f]+;|[A-Za-z][A-Za-z0-9]*;)", "&amp;", s)


def _text(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    m = re.match(rb'\s*<\?xml[^>]*encoding=["\']([\w.-]+)', raw.lstrip(b"\xef\xbb\xbf"))
    for enc in ("utf-8-sig", m.group(1).decode() if m else "cp1252", "cp1252"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("latin-1")


def _rebuild_page(text: str):
    """A page whose code is broken (tags left open or crossed): put it back together the way a browser would.
    -> the page, or None if a single letter would change."""
    if re.search(r"(?i)<(svg|math)\b", text):
        return None                     # drawings and formulas don't survive this; leave them for the author
    try:
        page = lhtml.document_fromstring(re.sub(r"<\?xml[^>]*\?>", "", text, count=1))
    except Exception:  # noqa: BLE001
        return None
    root = etree.Element(f"{{{XH}}}html", nsmap={None: XH, "epub": EP})

    def copy(src, dst):
        for k, v in src.attrib.items():
            if k.startswith("xmlns"):
                continue
            k = f"{{{XML}}}lang" if k == "xml:lang" else f"{{{EP}}}{k[5:]}" if k.startswith("epub:") else k
            try:
                dst.set(k, v)
            except ValueError:
                pass
        dst.text = src.text
        for ch in src:
            if not isinstance(ch.tag, str):
                if ch.tail:
                    if len(dst):
                        dst[-1].tail = (dst[-1].tail or "") + ch.tail
                    else:
                        dst.text = (dst.text or "") + ch.tail
                continue
            try:
                new = etree.SubElement(dst, f"{{{XH}}}{ch.tag}")
            except ValueError:
                raise CannotRead("unusual tag")
            copy(ch, new)
            new.tail = ch.tail
    try:
        copy(page, root)
    except (CannotRead, RecursionError):
        return None
    return root if _letters_tree(root) == _letters_raw(text) else None


ALIGN_OK = {"left", "right", "center", "justify"}
OLD_TAGS = {"center": ("div", "text-align:center"), "tt": ("span", "font-family:monospace"), "big": ("span", "font-size:larger"),
            "strike": ("span", "text-decoration:line-through")}


def _style(el, css: str):
    old = (el.get("style") or "").strip().rstrip(";")
    el.set("style", f"{css}; {old}" if old else css)       # the author's own style still wins


def _modernise(root, v3: bool) -> int:
    """Formatting from the 1990s that the ebook rules no longer allow, rewritten so it looks the same."""
    n = 0
    for el in root.iter():
        if not isinstance(el.tag, str) or not el.tag.startswith(f"{{{XH}}}"):
            continue
        tag, before = etree.QName(el).localname, n
        if tag in OLD_TAGS or (tag == "u" and not v3):
            new, css = OLD_TAGS.get(tag, ("span", "text-decoration:underline"))
            el.tag = f"{{{XH}}}{new}"; _style(el, css); n += 1
        elif tag == "font":
            el.tag = f"{{{XH}}}span"; n += 1
            css = [f"color:{el.get('color')}" if re.fullmatch(r"#?\w+", el.get("color") or "") else "",
                   f"font-family:{el.get('face')}" if re.fullmatch(r"[\w ,-]+", el.get("face") or "") else "",
                   f"font-size:{ {'1': 'x-small', '2': 'small', '4': 'large', '5': 'x-large', '6': 'xx-large', '7': 'xx-large'}.get(el.get('size'), '') }"]
            for a in ("color", "face", "size"):
                el.attrib.pop(a, None)
            css = [c for c in css if c and not c.endswith(":")]
            if css:
                _style(el, "; ".join(css))
        a = el.get("align")
        if a is not None:
            del el.attrib["align"]; n += 1
            if a.lower() in ALIGN_OK:
                if tag == "img":
                    _style(el, f"float:{a.lower()}") if a.lower() in ("left", "right") else None
                elif tag == "table":
                    _style(el, "margin-left:auto; margin-right:auto") if a.lower() == "center" else None
                else:
                    _style(el, f"text-align:{a.lower()}")
        if tag in ("table", "tr", "td", "th", "col", "colgroup", "tbody", "thead", "body", "hr", "p", "div", "ul", "ol", "li", "br", "img"):
            for name, prop in (("bgcolor", "background-color"), ("valign", "vertical-align"), ("width", "width"), ("height", "height"),
                               ("cellpadding", None), ("cellspacing", None), ("border", "border"), ("clear", "clear"), ("noshade", None),
                               ("hspace", None), ("vspace", None), ("nowrap", None), ("text", "color")):
                val = el.get(name)
                if val is None or (tag == "img" and name in ("width", "height")) or (name == "text" and tag != "body"):
                    continue
                del el.attrib[name]; n += 1
                if name == "border":
                    if val.strip().rstrip("px").isdigit() and int(val.strip().rstrip("px")):
                        _style(el, "border:1px solid")
                elif name == "clear":
                    _style(el, f"clear:{'both' if val.lower() == 'all' else val.lower()}") if val.lower() in ("all", "left", "right") else None
                elif prop and re.fullmatch(r"#?[\w.]+%?", val):
                    _style(el, f"{prop}:{val + 'px' if val.isdigit() and prop in ('width', 'height') else val}")
        if tag in ("span", "div", "p", "b", "i", "em", "strong", "small", "sub", "sup") and el.get("aria-label") and not el.get("role"):
            el.set("role", "group"); n += 1        # a screen-reader label is only allowed on a named part; this keeps it
        if tag == "nav" and el.get("aria-label"):
            label = el.attrib.pop("aria-label"); n += 1   # a contents list may not have this one; "title" says the same
            el.set("title", el.get("title") or label)
        if tag == "a" and el.get("name") is not None:
            name = el.attrib.pop("name"); n += 1
            if not el.get("id") and name and not re.search(r"\s", name):
                el.set("id", name)
        if n > before + 1:
            n = before + 1              # one repair per spot, however many attributes it had
    return n


class Fixer:
    def __init__(self, files: dict, answers: dict):
        self.files, self.answers = dict(files), {k: (v or "").strip() for k, v in answers.items()}
        self.done, self.need, self.pages = defaultdict(int), [], {}

    def did(self, what: str, n: int = 1):
        if n:
            self.done[what] += n

    def run(self):
        self._package()
        if not self._open_opf():
            return
        self._manifest(); self._pages(); self._links(); self._spine(); self._metadata(); self._contents(); self._properties()
        for name, (root, changed) in self.pages.items():
            if changed:
                self.files[name] = _dump(root)
        etree.indent(self.meta, space="  ")
        self.files[self.opf_name] = _dump(self.opf)

    # the outer wrapping
    def _package(self):
        f = self.files
        junk = [n for n in f if n.startswith("__MACOSX/") or posixpath.basename(n) in (".DS_Store", "Thumbs.db", "desktop.ini", "iTunesMetadata.plist")]
        for n in junk:
            del f[n]
        self.did("Removed leftover computer files that don't belong in an ebook", len(junk))
        if list(f)[:1] != ["mimetype"] or f.get("mimetype") != b"application/epub+zip":
            self.did("Added the label that tells stores this is an ebook")
        opfs = [n for n in f if n.lower().endswith(".opf")]
        try:
            paths = [r.get("full-path") for r in _xml(f["META-INF/container.xml"]).iter(f"{{{CONTAINER}}}rootfile")]
        except (KeyError, etree.XMLSyntaxError):
            paths = []
        self.opf_name = next((p for p in paths if p in f), None)
        if not self.opf_name and len(opfs) == 1:
            self.opf_name = opfs[0]
            f["META-INF/container.xml"] = (f'<?xml version="1.0" encoding="UTF-8"?>\n<container version="1.0" xmlns="{CONTAINER}"><rootfiles><rootfile '
                                           f'full-path="{html.escape(opfs[0])}" media-type="application/oebps-package+xml"/></rootfiles></container>').encode()
            self.did("Reconnected the ebook to its own contents")

    def _open_opf(self) -> bool:
        if not self.opf_name:
            return False
        raw = self.files[self.opf_name]
        try:
            self.opf = _xml(raw)
        except etree.XMLSyntaxError:
            try:
                self.opf = _xml(_entities(_text(raw)).encode()) if b"encoding=" not in raw[:100] or b"utf-8" in raw[:100].lower() else None
            except (etree.XMLSyntaxError, ValueError):
                self.opf = None
            if self.opf is None:
                return False
            self.did("Repaired the ebook's information page")
        q = lambda t: self.opf.find(f"{{{OPF}}}{t}")  # noqa: E731
        self.meta, self.man, self.spine = q("metadata"), q("manifest"), q("spine")
        self.v3 = (self.opf.get("version") or "").startswith("3")
        self.dir = posixpath.dirname(self.opf_name)
        return self.meta is not None and self.man is not None and self.spine is not None

    def path(self, href: str, base: Optional[str] = None) -> str:
        return posixpath.normpath(posixpath.join(self.dir if base is None else base, unquote(href.split("#")[0].split("?")[0])))

    def href(self, name: str, base: Optional[str] = None) -> str:
        return quote(posixpath.relpath(name, (self.dir if base is None else base) or "."), safe="/-_.~()!',;=+@")

    def real(self, name: str) -> Optional[str]:
        """The file, or the same name in other capitals (Photo.JPG / photo.jpg)."""
        if name in self.files:
            return name
        same = [n for n in self.files if n.lower() == name.lower()]
        return same[0] if len(same) == 1 else None

    def items(self):
        return [i for i in self.man if isinstance(i.tag, str) and etree.QName(i).localname == "item"]

    def _manifest(self):
        seen = set()
        for it in self.items():
            href = it.get("href") or ""
            if re.match(r"(?i)[a-z][a-z0-9+.-]*:", href):
                continue
            name = self.path(href)
            real = self.real(name)
            if real and real != name:
                it.set("href", self.href(real)); self.did("Fixed file names that didn't match")
            elif real and " " in href:
                it.set("href", self.href(real)); self.did("Fixed file names that didn't match")
            if real in seen:
                keep = next(i for i in self.items() if self.path(i.get("href")) == real)
                for r in self.spine.iter(f"{{{OPF}}}itemref"):
                    if r.get("idref") == it.get("id"):
                        r.set("idref", keep.get("id"))
                self.man.remove(it); self.did("Removed duplicate entries from the ebook's file list")
                continue
            if real:
                seen.add(real)
                ext = real.rsplit(".", 1)[-1].lower()
                head = self.files[real][:12]
                right = ("image/jpeg" if head[:3] == b"\xff\xd8\xff" else "image/png" if head[:8] == b"\x89PNG\r\n\x1a\n" else
                         "image/gif" if head[:4] == b"GIF8" else TYPES.get(ext))
                if right and it.get("media-type") != right and it.get("media-type") not in ALSO_FINE.get(ext, ()):
                    it.set("media-type", right); self.did("Corrected files that were labeled as the wrong type")

    def page_names(self) -> list:
        return [self.path(i.get("href")) for i in self.items() if i.get("media-type") == TYPES["xhtml"] and self.path(i.get("href") or "") in self.files]

    def _pages(self):
        title = self._first("title") or self.answers.get("title") or ""
        for name in self.page_names():
            raw, changed = self.files[name], False
            try:
                root = _xml(raw)
                if self.v3 and re.search(rb"(?i)<!DOCTYPE\s+html\s+(PUBLIC|SYSTEM)", raw[:600]):
                    # the old page heading isn't allowed in EPUB 3
                    root = _xml(re.sub(r"(?is)<!DOCTYPE[^>\[]*>", "<!DOCTYPE html>", _entities(_text(raw)), count=1).encode()
                                if b"encoding=" not in raw[:120] or b"utf-8" in raw[:120].lower() else raw)
                    changed = True
                    self.did("Updated old page headings to today's ebook standard")
            except etree.XMLSyntaxError:
                text = _text(raw)
                fixed = re.sub(r"<\?xml[^>]*\?>", "", _entities(text), count=1).lstrip()
                if self.v3:
                    fixed = re.sub(r"(?is)<!DOCTYPE[^>\[]*>", "<!DOCTYPE html>", fixed, count=1)
                try:
                    root = _xml(fixed.encode())
                    if root.tag != f"{{{XH}}}html" or _letters_tree(root) != _letters_raw(text):
                        root = None
                    else:
                        self.did("Repaired special characters that would stop a page from opening")
                except etree.XMLSyntaxError:
                    root = None
                if root is None:
                    root = _rebuild_page(text)
                    if root is None:
                        continue        # leave it exactly as it was; the checker will point to the spot
                    self.did("Rebuilt broken pages without changing a word")
                changed = True
            if root.tag != f"{{{XH}}}html":
                continue
            n = _modernise(root, self.v3)
            self.did("Rewrote old formatting the ebook rules no longer allow", n)
            head = root.find(f"{{{XH}}}head")
            if head is None:
                head = etree.Element(f"{{{XH}}}head"); root.insert(0, head); n += 1
            t = head.find(f"{{{XH}}}title")
            if t is None or not "".join(t.itertext()).strip():
                if t is None:
                    t = etree.SubElement(head, f"{{{XH}}}title")
                h = next((x for x in root.iter(*[f"{{{XH}}}h{k}" for k in range(1, 7)]) if "".join(x.itertext()).strip()), None)
                t.text = " ".join("".join(h.itertext()).split())[:120] if h is not None else (title or "Untitled")
                self.did("Added missing page titles"); n += 1
            ids = set()
            for el in root.iter():
                i = el.get("id") if isinstance(el.tag, str) else None
                if i is None:
                    continue
                if i in ids or not i.strip():
                    del el.attrib["id"]; n += 1; self.did("Removed duplicate link markers")   # links always go to the first one
                ids.add(i)
            self.pages[name] = (root, changed or bool(n))

    def _ids(self, name) -> Optional[set]:
        if name not in self.pages:
            return None
        return {el.get("id") for el in self.pages[name][0].iter() if isinstance(el.tag, str) and el.get("id")}

    def _links(self):
        ids = {}
        for name, (root, changed) in list(self.pages.items()):
            base, n = posixpath.dirname(name), 0
            for el in root.iter():
                if not isinstance(el.tag, str):
                    continue
                for attr in ("href", "src", "{http://www.w3.org/1999/xlink}href"):
                    v = el.get(attr)
                    if not v or v.startswith("#") or re.match(r"(?i)[a-z][a-z0-9+.-]*:|//", v):
                        continue
                    frag = v.split("#", 1)[1] if "#" in v else ""
                    target = self.path(v, base)
                    real = self.real(target)
                    if not real:
                        continue
                    if frag and real in self.pages:
                        if real not in ids:
                            ids[real] = self._ids(real)
                        if unquote(frag) not in ids[real]:
                            frag = ""; self.did("Fixed links that went nowhere (they now open the right chapter)")
                            el.set(attr, self.href(real, base)); n += 1
                            continue
                    if real != target or " " in v.split("#")[0]:
                        el.set(attr, self.href(real, base) + (f"#{frag}" if frag else "")); n += 1
                        self.did("Fixed file names that didn't match")
            if n:
                self.pages[name] = (root, True)

    def _spine(self):
        ids, seen, used = {i.get("id") for i in self.items()}, set(), self._used()
        for it in self.items():                       # listed, but the file isn't there and nothing uses it
            name = self.path(it.get("href") or "")
            in_spine = any(r.get("idref") == it.get("id") for r in self.spine)
            if not re.match(r"(?i)[a-z]+:", it.get("href") or "") and name not in self.files and not in_spine and name not in used:
                self.man.remove(it); ids.discard(it.get("id")); self.did("Removed mentions of files that don't exist")
        for r in list(self.spine):
            if not isinstance(r.tag, str):
                continue
            if r.get("idref") not in ids:
                continue                              # a chapter may be missing: the author has to know
            if r.get("idref") in seen:
                self.spine.remove(r); self.did("Removed chapters listed twice in the reading order")
            seen.add(r.get("idref"))
        listed = {self.path(i.get("href") or "") for i in self.items()}
        for name in sorted(used - listed):            # used on a page but never listed
            ext = name.rsplit(".", 1)[-1].lower()
            if name in self.files and ext in TYPES and name != self.opf_name:
                etree.SubElement(self.man, f"{{{OPF}}}item", {"id": self._id("sp-" + re.sub(r"\W+", "-", posixpath.basename(name))),
                                                              "href": self.href(name), "media-type": TYPES[ext]})
                self.did("Added files your pages use to the ebook's file list")

    def _used(self) -> set:
        used = set()
        for name, (root, _c) in self.pages.items():
            base = posixpath.dirname(name)
            for v in root.xpath("//@href | //@src | //@*[local-name()='href']"):
                if not v.startswith("#") and not re.match(r"(?i)[a-z][a-z0-9+.-]*:|//", v):
                    used.add(self.path(v, base))
        for name, data in self.files.items():
            if name.lower().endswith(".css"):
                for v in re.findall(r"url\(\s*['\"]?([^'\")]+)", data.decode("utf-8", "ignore")):
                    if not re.match(r"(?i)[a-z][a-z0-9+.-]*:|//|#", v):
                        used.add(self.path(v, posixpath.dirname(name)))
        return used

    def _id(self, want: str) -> str:
        have, i, out = {e.get("id") for e in self.opf.iter() if isinstance(e.tag, str)}, 2, want
        while out in have:
            out, i = f"{want}-{i}", i + 1
        return out

    def _first(self, tag: str) -> str:
        return next((t for t in ("".join(e.itertext()).strip() for e in self.meta.iter(f"{{{DC}}}{tag}")) if t), "")

    def _dc(self, tag: str, text: str):
        for e in list(self.meta.iter(f"{{{DC}}}{tag}")):
            if not "".join(e.itertext()).strip():
                e.getparent().remove(e)
        el = etree.Element(f"{{{DC}}}{tag}", nsmap={"dc": DC}); el.text = text
        self.meta.insert(0, el)
        return el

    def _metadata(self):
        lang = next((v for root, _c in self.pages.values() for v in [root.get("lang") or root.get(f"{{{XML}}}lang")] if v), "")
        for key, tag, guess in (("language", "language", lang), ("author", "creator", ""), ("title", "title", "")):
            if self._first(tag):
                continue
            value = self.answers.get(key) or guess
            if value and (key != "language" or re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", value)):
                self._dc(tag, value[:300])
                self.did({"language": "Added your book's language", "author": "Added the author's name", "title": "Added your book's title"}[key])
            else:
                self.need.append(key)
        uid = self.opf.get("unique-identifier")
        ident = next((e for e in self.meta.iter(f"{{{DC}}}identifier") if uid and e.get("id") == uid and (e.text or "").strip()), None)
        if ident is None:
            ident = next((e for e in self.meta.iter(f"{{{DC}}}identifier") if (e.text or "").strip()), None)
            if ident is None:
                ident = self._dc("identifier", f"urn:uuid:{uuid.uuid4()}")
            if not ident.get("id"):
                ident.set("id", self._id("book-id"))
            self.opf.set("unique-identifier", ident.get("id"))
            self.did("Gave the ebook its ID number")
        self.uid = ident.text.strip()
        if self.v3:
            mods = [m for m in self.meta.iter(f"{{{OPF}}}meta") if m.get("property") == "dcterms:modified" and not m.get("refines")]
            if len(mods) != 1 or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", (mods[0].text or "").strip()):
                for m in mods:
                    m.getparent().remove(m)
                m = etree.SubElement(self.meta, f"{{{OPF}}}meta", {"property": "dcterms:modified"})
                m.text = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                self.did("Added the date the ebook was last changed")

    def _headings(self) -> list:
        """[(text, file name)] for a table of contents: one line per page that starts with a heading."""
        by, out = {i.get("id"): self.path(i.get("href") or "") for i in self.items()}, []
        for r in self.spine:
            name = by.get(r.get("idref")) if isinstance(r.tag, str) else None
            if name in self.pages:
                h = next((x for k in range(1, 4) for x in self.pages[name][0].iter(f"{{{XH}}}h{k}") if "".join(x.itertext()).strip()), None)
                if h is not None:
                    out.append((" ".join("".join(h.itertext()).split())[:200], name))
        return out

    def _contents(self):
        """Every ebook needs a table of contents readers can tap."""
        ncx_it = next((i for i in self.items() if i.get("media-type") == TYPES["ncx"] and self.path(i.get("href")) in self.files), None)
        entries = []
        if ncx_it is not None:
            name = self.path(ncx_it.get("href")); base = posixpath.dirname(name)
            try:
                ncx, n = _xml(self.files[name]), 0
            except etree.XMLSyntaxError:
                ncx = None
            if ncx is not None:
                for c in ncx.iter(f"{{{NCX}}}content"):
                    src = c.get("src") or ""; real = self.real(self.path(src, base)); frag = src.split("#", 1)[1] if "#" in src else ""
                    if not real:
                        continue
                    if real != self.path(src, base) or (frag and real in self.pages and unquote(frag) not in self._ids(real)):
                        keep = f"#{frag}" if frag and real in self.pages and unquote(frag) in self._ids(real) else ""
                        c.set("src", self.href(real, base) + keep); n += 1
                        self.did("Fixed links in the table of contents")
                    label = c.getparent().find(f"{{{NCX}}}navLabel/{{{NCX}}}text")
                    if label is not None and (label.text or "").strip():
                        entries.append((label.text.strip(), real, c.get("src").split("#", 1)[1] if "#" in c.get("src") else ""))
                m = next((x for x in ncx.iter(f"{{{NCX}}}meta") if x.get("name") == "dtb:uid"), None)
                if m is not None and (m.get("content") or "").strip() != self.uid:
                    m.set("content", self.uid); n += 1; self.did("Made the ebook's ID number match everywhere")
                if n:
                    self.files[name] = _dump(ncx)
            if self.spine.get("toc") != ncx_it.get("id"):
                self.spine.set("toc", ncx_it.get("id")); self.did("Connected the table of contents")
        elif self.spine.get("toc"):
            del self.spine.attrib["toc"]; self.did("Removed mentions of files that don't exist")
        nav = next((i for i in self.items() if "nav" in (i.get("properties") or "").split()), None)
        entries = entries or [(t, n, "") for t, n in self._headings()]
        if self.v3 and nav is None and entries:
            name = posixpath.join(self.dir, "sparkprep-contents.xhtml") if self.dir else "sparkprep-contents.xhtml"
            lis = "".join(f'<li><a href="{html.escape(self.href(n) + ("#" + f if f else ""))}">{html.escape(t)}</a></li>' for t, n, f in entries)
            page = (f'<html xmlns="{XH}" xmlns:epub="{EP}"><head><title>Contents</title></head><body><nav epub:type="toc" id="toc"><h1>Contents</h1>'
                    f"<ol>{lis}</ol></nav></body></html>")
            self.pages[name] = (_xml(page.encode()), True); self.files[name] = b""
            etree.SubElement(self.man, f"{{{OPF}}}item", {"id": self._id("sp-contents"), "href": self.href(name), "media-type": TYPES["xhtml"], "properties": "nav"})
            self.did("Built a table of contents readers can tap")
        elif not self.v3 and ncx_it is None and entries:
            name = posixpath.join(self.dir, "sparkprep-toc.ncx") if self.dir else "sparkprep-toc.ncx"
            pts = "".join(f'<navPoint id="p{k}" playOrder="{k}"><navLabel><text>{html.escape(t)}</text></navLabel><content src="{html.escape(self.href(n))}"/></navPoint>'
                          for k, (t, n, _f) in enumerate(entries, 1))
            self.files[name] = (f'<?xml version="1.0" encoding="UTF-8"?>\n<ncx xmlns="{NCX}" version="2005-1"><head><meta name="dtb:uid" content="{html.escape(self.uid)}"/></head>'
                                f"<docTitle><text>{html.escape(self._first('title') or 'Contents')}</text></docTitle><navMap>{pts}</navMap></ncx>").encode()
            i = self._id("sp-ncx")
            etree.SubElement(self.man, f"{{{OPF}}}item", {"id": i, "href": self.href(name), "media-type": TYPES["ncx"]})
            self.spine.set("toc", i)
            self.did("Built a table of contents readers can tap")
        self.has_contents = bool(entries) or nav is not None

    def _properties(self):
        if not self.v3:
            return
        for it in self.items():
            name = self.path(it.get("href") or "")
            if name not in self.pages:
                continue
            root, have = self.pages[name][0], (it.get("properties") or "").split()
            is_ = {"svg": next(root.iter(f"{{{SVG}}}svg"), None) is not None, "mathml": next(root.iter(f"{{{MATH}}}math"), None) is not None,
                   "scripted": next(root.iter(f"{{{XH}}}script", f"{{{XH}}}form"), None) is not None}
            want = [p for p in have if is_.get(p, True)] + [p for p, yes in is_.items() if yes and p not in have]
            if want != have:
                it.set("properties", " ".join(want)) if want else it.attrib.pop("properties")
                self.did("Announced the special features each page uses")


def tips(fx: Fixer) -> list:
    """Things EPUBCheck doesn't look at but a reader or a store would notice."""
    out = []
    if not hasattr(fx, "man") or fx.man is None:
        return out
    cover = next((i for i in fx.items() if "cover-image" in (i.get("properties") or "").split()), None)
    if cover is None:
        cid = next((m.get("content") for m in fx.meta.iter(f"{{{OPF}}}meta") if m.get("name") == "cover"), None)
        cover = next((i for i in fx.items() if cid and i.get("id") == cid), None)
    data = fx.files.get(fx.path(cover.get("href"))) if cover is not None else None
    if data:
        try:
            from PIL import Image
            with Image.open(io.BytesIO(data)) as im:
                w, h = im.size
            if h < 1000 or w < 625:
                out.append({"title": f"Your cover is small ({w:,} x {h:,} pixels)", "todo": "Amazon asks for at least 625 x 1,000 pixels, and says 1,600 x 2,560 is best."})
            elif h < 2500:
                out.append({"title": f"Your cover could be sharper ({w:,} x {h:,} pixels)", "todo": "Amazon says 1,600 wide x 2,560 tall is best for Kindle."})
        except Exception:  # noqa: BLE001 - not a picture we can measure
            pass
    text = " ".join(" ".join(r.itertext()) for r, _c in fx.pages.values())
    left = sorted({m.lower() for m in re.findall(r"(?i)lorem ipsum|insert (?:title|text|name|image) here|\[your name\]|\[author name\]|\[book title\]|your text here", text)})
    if left:
        out.append({"title": "There's leftover sample text in your book", "todo": f"Search your book for: {', '.join(left)}. Then replace it or delete it."})
    if not getattr(fx, "has_contents", True):
        out.append({"title": "We couldn't build a table of contents", "todo": "Use a Heading style for your chapter titles, then export again. That's how ebook readers find your chapters."})
    no_alt = sum(1 for r, _c in fx.pages.values() for i in r.iter(f"{{{XH}}}img") if i.get("alt") is None)
    if no_alt:
        out.append({"title": f"{no_alt} picture{'s have' if no_alt > 1 else ' has'} no description",
                    "todo": "Add a short description (alt text) so readers who can't see the picture know what it shows."})
    return out


def _known(answers: dict) -> dict:
    return {k: answers.get(k) or "" for k in ("title", "author", "language")}


def fix(raw: bytes, answers: dict) -> tuple:
    fx = Fixer(open_book(raw), _known(answers))
    fx.run()
    return fx, pack(fx.files)


def check(raw: bytes, answers: dict) -> dict:
    before = run_epubcheck(raw) if open_book(raw) else []
    try:
        fx, fixed = fix(raw, answers)
        after = run_epubcheck(fixed)
    except CannotRead:
        raise
    except Exception:  # noqa: BLE001 - an odd file must still get its report
        log.exception("ebook repair failed")
        fx, after = None, before
    bad = lambda ms: sum(1 for m in ms for _ in (m.get("locations") or [0]) if m["severity"] != "WARNING")  # noqa: E731
    codes = lambda ms: {m["ID"] for m in ms if m["severity"] != "WARNING"}  # noqa: E731
    # Never hand back a copy that is not clearly at least as good. A newly readable page can show its own problems for
    # the first time, so a page that couldn't open before (RSC-016) is allowed to reveal more.
    worse = bad(after) > bad(before) and "RSC-016" not in codes(before) - codes(after)
    added = {"Added your book's language", "Added the author's name", "Added your book's title"}
    if fx is None or worse or not fx.done or (not before and not added & set(fx.done)):
        done, after, can_fix = [], before, False
    else:
        done, can_fix = [{"title": t, "count": n} for t, n in fx.done.items() if before or t in added], True
    need = [k for k in (fx.need if fx else [])]
    left = [{"title": ASK_FOR[k][0], "todo": ASK_FOR[k][1], "serious": k != "author", "count": 1, "where": [], "detail": "", "ask": k} for k in need] + explain(after)
    return {"title": fx._first("title") if fx and hasattr(fx, "meta") and fx.meta is not None else "",
            "problems_before": bad(before), "passes_now": bad(before) == 0, "passes_after": bad(after) == 0 and not set(need) - {"author"},
            "can_fix": can_fix, "fixed": done, "left": left, "ask": need, "tips": tips(fx) if fx else []}


# ---------- the web part ----------
def build_router(*, client_ip) -> APIRouter:
    router = APIRouter(prefix="/ebook")
    recent, lines = defaultdict(deque), {}

    def _line():                        # one Java at a time (kept per event loop so tests can make their own)
        loop = asyncio.get_running_loop()
        return lines.setdefault(id(loop), asyncio.Semaphore(1))

    async def _take(request: Request, file: UploadFile) -> bytes:
        now, q = time.time(), recent[client_ip(request)]
        while q and q[0] < now - 3600:
            q.popleft()
        if len(q) >= PER_HOUR:
            raise HTTPException(429, "That's a lot of ebooks in one hour. Please try again a little later.")
        q.append(now)
        if len(recent) > 5000:
            for k in [k for k, v in recent.items() if not v or v[-1] < now - 3600]:
                recent.pop(k, None)
        raw = await file.read(MAX_MB * 1024 * 1024 + 1)
        if len(raw) > MAX_MB * 1024 * 1024:
            raise HTTPException(413, f"That ebook is over {MAX_MB} MB. Smaller pictures usually fix that.")
        if not raw:
            raise HTTPException(400, "That file is empty.")
        return raw

    async def _work(fn, *args):
        line = _line()
        try:
            await asyncio.wait_for(line.acquire(), WAIT_SECONDS)
        except asyncio.TimeoutError:
            raise HTTPException(503, "Other authors are checking ebooks right now. Please try again in a minute.")
        try:
            return await asyncio.to_thread(fn, *args)
        except CannotRead as e:
            raise HTTPException(400, str(e))
        except subprocess.TimeoutExpired:
            raise HTTPException(503, "This ebook took too long to check. Please try again, or try a smaller file.")
        except HTTPException:
            raise
        except Exception:  # noqa: BLE001
            log.exception("ebook check failed")
            raise HTTPException(500, "The ebook checker had a problem. Your file is fine; please try again in a few minutes.")
        finally:
            line.release()

    @router.post("/check")
    async def check_ebook(request: Request, file: UploadFile = File(...), title: str = Form("", max_length=300),
                          author: str = Form("", max_length=300), language: str = Form("", max_length=20)):
        """Free, no account. Nothing is saved."""
        raw = await _take(request, file)
        return await _work(check, raw, {"title": title, "author": author, "language": language})

    @router.post("/fix")
    async def fix_ebook(request: Request, file: UploadFile = File(...), title: str = Form("", max_length=300),
                        author: str = Form("", max_length=300), language: str = Form("", max_length=20)):
        """The repaired copy of the same file (the page only offers it after /check says it came out better)."""
        raw = await _take(request, file)
        _fx, out = await _work(fix, raw, {"title": title, "author": author, "language": language})
        return Response(out, media_type="application/epub+zip", headers={"Content-Disposition": 'attachment; filename="fixed-ebook.epub"', "Cache-Control": "no-store"})

    return router
