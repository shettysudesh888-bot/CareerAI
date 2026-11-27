"""Safe text extraction from PDF, DOCX and TXT uploads (in memory; nothing is written to disk)."""
from __future__ import annotations

import io
import zipfile

from . import config
from .textutil import clean_text

ALLOWED = {".pdf": "pdf", ".docx": "docx", ".txt": "txt"}
MAX_DOCX_UNCOMPRESSED = 40 * 1024 * 1024
MAX_DOCX_ENTRIES = 2000


class ExtractionError(ValueError):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def detect_type(filename: str, data: bytes) -> str:
    name = (filename or "").lower().strip()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if ext == ".doc":
        raise ExtractionError("unsupported_type", "Legacy .doc files are not supported. Save the file as .docx or PDF and upload it again.", 415)
    if ext not in ALLOWED:
        raise ExtractionError("unsupported_type", f"Unsupported file type '{ext or 'none'}'. Upload a PDF, DOCX or TXT file, or paste the text.", 415)
    kind = ALLOWED[ext]
    if kind == "pdf" and not data.startswith(b"%PDF"):
        raise ExtractionError("type_mismatch", "The file has a .pdf extension but is not a valid PDF document.")
    if kind == "docx" and not data.startswith(b"PK"):
        raise ExtractionError("type_mismatch", "The file has a .docx extension but is not a valid Word document.")
    if kind == "txt" and (data.startswith(b"%PDF") or data.startswith(b"PK\x03\x04")):
        raise ExtractionError("type_mismatch", "The file has a .txt extension but contains binary data.")
    return kind


def _pdf(data: bytes) -> tuple[str, dict, list[str]]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError
    warnings = []
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    raise ExtractionError("encrypted", "The PDF is password-protected. Remove the password and upload it again.")
            except ExtractionError:
                raise
            except Exception:
                raise ExtractionError("encrypted", "The PDF is password-protected. Remove the password and upload it again.")
        n = len(reader.pages)
    except ExtractionError:
        raise
    except (PdfReadError, Exception) as e:  # noqa: BLE001
        raise ExtractionError("unreadable", f"The PDF could not be read ({type(e).__name__}). It may be damaged.") from e
    if n == 0:
        raise ExtractionError("empty", "The PDF has no pages.")
    if n > config.MAX_PDF_PAGES:
        warnings.append(f"Only the first {config.MAX_PDF_PAGES} of {n} pages were read.")
    parts, empty_pages = [], 0
    for i, page in enumerate(reader.pages[: config.MAX_PDF_PAGES]):
        try:
            t = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            t = ""
        if not t.strip():
            empty_pages += 1
        parts.append(t)
    text = "\n".join(parts)
    if len(text.strip()) < 40:   # second opinion with a layout-aware extractor
        try:
            import pdfplumber
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                text = "\n".join((p.extract_text() or "") for p in pdf.pages[: config.MAX_PDF_PAGES])
        except Exception:  # noqa: BLE001
            pass
    if not text.strip():
        raise ExtractionError("no_text", "No text could be extracted from this PDF. It is probably a scanned image. "
                                         "OCR is not supported: export the resume as a text-based PDF or DOCX, or paste the text.")
    if empty_pages:
        warnings.append(f"{empty_pages} page(s) contained no extractable text (images or scans are not read).")
    return text, {"pages": n, "pages_read": min(n, config.MAX_PDF_PAGES)}, warnings


def _docx(data: bytes) -> tuple[str, dict, list[str]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > MAX_DOCX_ENTRIES or sum(i.file_size for i in infos) > MAX_DOCX_UNCOMPRESSED:
                raise ExtractionError("too_large", "The Word document expands to an unexpectedly large size and was rejected for safety.")
            if "word/document.xml" not in z.namelist():
                raise ExtractionError("unreadable", "The file is not a Word .docx document.")
    except zipfile.BadZipFile as e:
        raise ExtractionError("unreadable", "The Word document is damaged and could not be opened.") from e
    import docx
    try:
        doc = docx.Document(io.BytesIO(data))
    except Exception as e:  # noqa: BLE001
        raise ExtractionError("unreadable", f"The Word document could not be read ({type(e).__name__}).") from e
    parts = [p.text for p in doc.paragraphs]
    tables = 0
    for t in doc.tables:
        tables += 1
        for row in t.rows:
            cells = []
            for c in row.cells:
                ct = c.text.strip()
                if ct and ct not in cells:
                    cells.append(ct)
            if cells:
                parts.append(" | ".join(cells))
    for s in doc.sections:   # headers often hold the name and contact line
        for p in s.header.paragraphs:
            if p.text.strip():
                parts.insert(0, p.text)
    warnings = ["Text inside tables was read row by row; check the order in the preview."] if tables else []
    return "\n".join(parts), {"tables": tables}, warnings


def _txt(data: bytes) -> tuple[str, dict, list[str]]:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        enc = "utf-16"
    else:
        enc = None
        for e in ("utf-8-sig", "cp1252"):
            try:
                data.decode(e)
                enc = e
                break
            except UnicodeDecodeError:
                continue
        enc = enc or "latin-1"
    text = data.decode(enc, errors="replace")
    if text.count("\x00") > 10:
        raise ExtractionError("unreadable", "The text file appears to be binary or uses an unsupported encoding.")
    return text, {"encoding": enc}, []


def extract(filename: str, data: bytes) -> dict:
    if not data:
        raise ExtractionError("empty", "The uploaded file is empty.")
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    if len(data) > limit:
        raise ExtractionError("too_large", f"The file is larger than the {config.MAX_UPLOAD_MB} MB limit.", 413)
    kind = detect_type(filename, data)
    text, meta, warnings = {"pdf": _pdf, "docx": _docx, "txt": _txt}[kind](data)
    return finalize(text, {"type": kind, "filename": (filename or "")[-120:], "bytes": len(data), **meta}, warnings)


def finalize(text: str, meta: dict, warnings: list[str] | None = None) -> dict:
    warnings = list(warnings or [])
    t = clean_text(text)
    if len(t) > config.MAX_TEXT_CHARS:
        t = t[: config.MAX_TEXT_CHARS]
        warnings.append(f"Text was truncated to {config.MAX_TEXT_CHARS:,} characters.")
    if not t.strip():
        raise ExtractionError("empty", "No readable text was found.")
    meta["characters"] = len(t)
    meta["words"] = len(t.split())
    return {"text": t, "source": meta, "warnings": warnings}
