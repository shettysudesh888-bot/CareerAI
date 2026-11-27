import io

import pytest

from app import config
from app.extraction import ExtractionError, extract
from tests.conftest import resume


def make_pdf(text: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in text.splitlines():
        c.drawString(40, y, line); y -= 14
        if y < 40:
            c.showPage(); y = 800
    c.save()
    return buf.getvalue()


def make_docx(text: str) -> bytes:
    import docx
    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Languages", "English, Hindi"
    buf = io.BytesIO(); d.save(buf)
    return buf.getvalue()


def test_pdf_extraction():
    r = extract("cv.pdf", make_pdf(resume("software_developer")))
    assert r["source"]["type"] == "pdf" and r["source"]["pages"] >= 1
    assert "Brightline Payments" in r["text"] and "EXPERIENCE" in r["text"]


def test_docx_extraction_includes_tables():
    r = extract("cv.docx", make_docx(resume("registered_nurse")))
    assert "Staff Nurse" in r["text"] and "Languages | English, Hindi" in r["text"]
    assert r["warnings"]


def test_txt_utf16_and_cp1252():
    t = resume("accountant")
    assert "Halden Foods" in extract("cv.txt", t.encode("utf-16"))["text"]
    assert "café" in extract("cv.txt", (t + "\ncafé").encode("cp1252"))["text"]


def test_scanned_pdf_reports_no_text():
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.rect(50, 50, 200, 200, fill=1); c.save()
    with pytest.raises(ExtractionError) as e:
        extract("scan.pdf", buf.getvalue())
    assert e.value.code == "no_text"


def test_encrypted_pdf():
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter()
    for p in PdfReader(io.BytesIO(make_pdf("Hello world " * 20))).pages:
        w.add_page(p)
    w.encrypt("secret")
    buf = io.BytesIO(); w.write(buf)
    with pytest.raises(ExtractionError) as e:
        extract("locked.pdf", buf.getvalue())
    assert e.value.code == "encrypted"


@pytest.mark.parametrize("name,data,code", [
    ("cv.doc", b"\xd0\xcf\x11\xe0", "unsupported_type"),
    ("cv.png", b"\x89PNG", "unsupported_type"),
    ("cv.pdf", b"not a pdf", "type_mismatch"),
    ("cv.docx", b"%PDF-1.4", "type_mismatch"),
    ("cv.txt", b"%PDF-1.4 binary", "type_mismatch"),
    ("cv.txt", b"", "empty"),
    ("cv.pdf", b"%PDF-1.4 garbage", "unreadable"),
    ("cv.docx", b"PK\x03\x04garbage", "unreadable"),
])
def test_bad_inputs(name, data, code):
    with pytest.raises(ExtractionError) as e:
        extract(name, data)
    assert e.value.code == code


def test_size_limit():
    with pytest.raises(ExtractionError) as e:
        extract("big.txt", b"a" * (config.MAX_UPLOAD_MB * 1024 * 1024 + 1))
    assert e.value.code == "too_large" and e.value.status == 413
