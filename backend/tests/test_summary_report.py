"""One-page summary PDF (app/summary_report.py) and the /api/report?layout=summary option."""
import io
import json
from pathlib import Path

import pytest
from pypdf import PdfReader

SAMPLES = Path(__file__).resolve().parents[2] / "CareerAI_Frontend_Reference" / "SAMPLE_API_RESPONSES.json"


def _text(pdf_bytes):
    pdf = PdfReader(io.BytesIO(pdf_bytes))
    return len(pdf.pages), "\n".join(p.extract_text() for p in pdf.pages)


@pytest.mark.skipif(not SAMPLES.is_file(), reason="sample API responses not present")
@pytest.mark.parametrize("case", ["cs_fresher", "experienced_developer", "professional_chef", "career_switcher_genai"])
def test_summary_is_one_page_for_sample_analyses(case):
    from app.summary_report import build_summary_pdf
    a = json.loads(SAMPLES.read_text(encoding="utf-8"))[case]["analysis"]
    pages, text = _text(build_summary_pdf(a, source={"filename": "cv.pdf"}))
    assert pages == 1
    for s in ("YOUR STRONGEST MATCH", "Top career matches", "Skills to build or show", "Next steps", a["careers"][0]["code"]):
        assert s in text, s


@pytest.mark.skipif(not SAMPLES.is_file(), reason="sample API responses not present")
def test_summary_focuses_on_selected_career():
    from app.summary_report import build_summary_pdf
    a = json.loads(SAMPLES.read_text(encoding="utf-8"))["cs_fresher"]["analysis"]
    second = a["careers"][1]
    _, text = _text(build_summary_pdf(a, second["code"]))
    assert f"Skills for {second['title']}" in text


def test_summary_endpoint(client):
    from tests.test_api import analyzed
    sid = analyzed(client)["session_id"]
    r = client.get(f"/api/report/{sid}?career=15-1254.00&layout=summary")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert "CareerAI_Summary.pdf" in r.headers["content-disposition"]
    pages, text = _text(r.content)
    assert pages == 1 and "TEST FIXTURE" in text
    # the full report is still the default
    assert len(PdfReader(io.BytesIO(client.get(f"/api/report/{sid}").content)).pages) >= 5
