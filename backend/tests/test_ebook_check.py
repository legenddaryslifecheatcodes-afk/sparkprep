"""The free ebook checker: real EPUBCheck (Java) on small made-up books."""
import io
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ebook_check as ec  # noqa: E402

needs_java = pytest.mark.skipif(not shutil.which("java") or not ec._jar(), reason="needs java and epubcheck")

CONTAINER = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
             '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
XHTML11 = '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">'


def png():
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(b, "PNG")
    return b.getvalue()


def zipped(files, label=True):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        if label:
            z.writestr("mimetype", "application/epub+zip")
        for n, d in files.items():
            z.writestr(n, d)
    return b.getvalue()


def page(body, title="<title>One</title>", doctype="<!DOCTYPE html>"):
    return f'<?xml version="1.0" encoding="utf-8"?>\n{doctype}\n<html xmlns="http://www.w3.org/1999/xhtml"><head>{title}</head><body>{body}</body></html>'


def opf(meta, items, spine, version="3.0"):
    return (f'<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="{version}" unique-identifier="uid">'
            f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">{meta}</metadata><manifest>{items}</manifest><spine>{spine}</spine></package>')


META = ('<dc:identifier id="uid">urn:uuid:12345678-1234-4234-9234-123456789012</dc:identifier><dc:title>My Book</dc:title>'
        '<dc:creator>A. Writer</dc:creator><dc:language>en</dc:language><meta property="dcterms:modified">2026-01-01T00:00:00Z</meta>')
NAV = page('<nav epub:type="toc"><ol><li><a href="c1.xhtml">One</a></li></ol></nav>').replace("<html ", '<html xmlns:epub="http://www.idpf.org/2007/ops" ')


def good():
    return {"META-INF/container.xml": CONTAINER, "OEBPS/nav.xhtml": NAV, "OEBPS/c1.xhtml": page("<h1>One</h1><p>Hello.</p>"),
            "OEBPS/content.opf": opf(META, '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
                                           '<item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>', '<itemref idref="c1"/>')}


def broken():
    """What messy converters really do, all at once."""
    return {"META-INF/container.xml": CONTAINER, "__MACOSX/._x": b"junk", "OEBPS/Images/Photo.PNG": png(),
            "OEBPS/c1.xhtml": page('<h1>Chapter One</h1><p align="center">Salt &nbsp;&amp; Pepper & friends</p><center><font color="red">Red</font></center>'
                                   '<p><img src="images/photo.png" alt="x"/></p><p><a href="c2.xhtml#nowhere">Next</a></p>', "", XHTML11),
            "OEBPS/c2.xhtml": page('<h1 id="a">Chapter Two</h1><p>Open <b>bold <i>both</b></i> words.<p id="a">Last line.'),
            "OEBPS/content.opf": opf('<dc:identifier id="other">isbn-1</dc:identifier><dc:title>My Book</dc:title>',
                                     '<item id="c1" href="c1.xhtml" media-type="text/html"/><item id="c2" href="c2.xhtml" media-type="application/xhtml+xml"/>'
                                     '<item id="c2b" href="c2.xhtml" media-type="application/xhtml+xml"/><item id="gone" href="gone.css" media-type="text/css"/>'
                                     '<item id="p" href="images/photo.png" media-type="image/jpeg"/>',
                                     '<itemref idref="c1"/><itemref idref="c2"/><itemref idref="c2"/>')}


@needs_java
def test_a_good_book_passes_and_is_left_alone():
    r = ec.check(zipped(good()), {})
    assert r["passes_now"] and r["passes_after"] and not r["left"] and not r["fixed"] and r["can_fix"] is False


@needs_java
def test_a_messy_book_is_fixed_and_no_word_changes():
    raw = zipped(broken(), label=False)
    who = {"author": "Ann Example", "language": "en"}
    r = ec.check(raw, who)
    assert not r["passes_now"] and r["can_fix"] and r["passes_after"], r
    _fx, out = ec.fix(raw, who)
    z = zipfile.ZipFile(io.BytesIO(out))
    assert z.infolist()[0].filename == "mimetype" and z.infolist()[0].compress_type == 0
    assert ec._letters_tree(ec._xml(z.read("OEBPS/c2.xhtml"))) == "ChapterTwoOpenboldbothwords.Lastline."
    assert "Pepper&friends" in ec._letters_tree(ec._xml(z.read("OEBPS/c1.xhtml")))
    assert b"Ann Example" in z.read("OEBPS/content.opf") and "OEBPS/sparkprep-contents.xhtml" in z.namelist()


@needs_java
def test_it_asks_for_what_only_the_author_knows_and_explains_a_missing_picture():
    f = good()
    f["OEBPS/content.opf"] = f["OEBPS/content.opf"].replace("<dc:title>My Book</dc:title>", "").replace("<dc:language>en</dc:language>", "")
    f["OEBPS/c1.xhtml"] = page('<h1>One</h1><p><img src="lost.png" alt="x"/></p>')
    r = ec.check(zipped(f), {})
    assert r["ask"] == ["language", "title"] and not r["passes_after"]
    assert any("isn't in the ebook" in x["title"] and x["where"] for x in r["left"]), r["left"]


@needs_java
def test_an_older_epub2_book():
    f = good()
    del f["OEBPS/nav.xhtml"]
    f["OEBPS/c1.xhtml"] = page("<h1>One</h1><p>Hello <u>there</u>.</p>", doctype=XHTML11)
    f["OEBPS/content.opf"] = opf(META.split("<meta")[0], '<item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>', '<itemref idref="c1"/>', "2.0")
    r = ec.check(zipped(f), {})
    assert not r["passes_now"] and r["passes_after"], r["left"]


@pytest.mark.parametrize("raw,word", [
    (b"%PDF-1.7 x", "PDF"), (b"junk", "couldn't open"), (zipped({"word/document.xml": "x"}, False), "Word"),
    (zipped({"a.txt": "x"}, False), "doesn't look like"),
    (zipped({**good(), "META-INF/encryption.xml": '<e><EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/></e>'}), "copy-protected")])
def test_files_we_cannot_read_get_a_plain_reason(raw, word):
    with pytest.raises(ec.CannotRead) as e:
        ec.open_book(raw)
    assert word in str(e.value)


def test_a_zip_bomb_is_refused(monkeypatch):
    monkeypatch.setattr(ec, "MAX_UNPACKED", 1000)
    with pytest.raises(ec.CannotRead):
        ec.open_book(zipped({**good(), "big": "0" * 5000}))


def test_an_outside_file_can_never_be_pulled_in():
    root = ec._xml(b'<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>')
    assert "root:" not in "".join(root.itertext())


@needs_java
def test_the_web_part(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI()
    app.include_router(ec.build_router(client_ip=lambda r: "1.2.3.4"))
    raw, who = zipped(broken(), False), {"author": "Ann Example", "language": "en"}
    with TestClient(app) as c:
        r = c.post("/ebook/check", files={"file": ("b.epub", raw)}, data=who)
        assert r.status_code == 200 and r.json()["passes_after"]
        r = c.post("/ebook/fix", files={"file": ("b.epub", raw)}, data=who)
        assert r.status_code == 200 and r.headers["content-type"] == "application/epub+zip"
        assert not [m for m in ec.run_epubcheck(r.content) if m["severity"] != "WARNING"]
        assert c.post("/ebook/check", files={"file": ("b.pdf", b"%PDF-1")}).status_code == 400
        monkeypatch.setattr(ec, "PER_HOUR", 3)
        assert c.post("/ebook/check", files={"file": ("b.epub", raw)}).status_code == 429
