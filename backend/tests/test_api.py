import httpx
import pytest

from app import assistant, config
from tests.conftest import resume
from tests.test_extraction import make_docx, make_pdf


def new_session(client, name="software_developer"):
    r = client.post("/api/resume/text", json={"text": resume(name)})
    assert r.status_code == 200
    return r.json()


def analyzed(client, name="software_developer", **prefs):
    s = new_session(client, name)
    r = client.post("/api/analyze", json={"session_id": s["session_id"], "text": s["text"], "preferences": prefs})
    assert r.status_code == 200, r.text
    return r.json()


def test_health(client):
    h = client.get("/api/health").json()
    assert h["model"]["verified"] is True and h["index"]["available"] is True
    assert h["predictor"]["name"] == "hybrid-minilm-tfidf"
    assert h["status"] == "ok"
    assert any("TEST FIXTURE" in p for p in h["problems"])


def test_upload_pdf_and_docx(client):
    r = client.post("/api/resume/upload", files={"file": ("cv.pdf", make_pdf(resume("accountant")), "application/pdf")})
    assert r.status_code == 200 and r.json()["validation"]["decision"] == "ACCEPT"
    r = client.post("/api/resume/upload", files={"file": ("cv.docx", make_docx(resume("registered_nurse")),
                                                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert r.status_code == 200 and "Staff Nurse" in r.json()["text"]


def test_upload_errors(client):
    r = client.post("/api/resume/upload", files={"file": ("cv.doc", b"\xd0\xcf", "application/msword")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_type"
    r = client.post("/api/resume/upload", files={"file": ("big.txt", b"a" * (config.MAX_UPLOAD_MB * 1024 * 1024 + 5), "text/plain")})
    assert r.status_code == 413
    r = client.post("/api/resume/upload")
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"


def test_full_flow_and_report(client):
    a = analyzed(client, location="Pune", country="in")
    assert len(a["careers"]) == 3 and a["careers"][0]["code"] == "15-1252.00"
    assert a["careers"][0]["jobs"]["searches"][0]["indeed"].startswith("https://in.indeed.com/jobs?q=")
    sid = a["session_id"]
    assert client.get(f"/api/session/{sid}/analysis").json()["careers"][0]["code"] == "15-1252.00"
    r = client.get(f"/api/report/{sid}?career=15-1254.00")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:4] == b"%PDF"
    import io
    from pypdf import PdfReader
    pdf = PdfReader(io.BytesIO(r.content))
    text = "\n".join(p.extract_text() for p in pdf.pages)
    assert len(pdf.pages) >= 5
    for s in ("Career analysis report", "1. Top career recommendations", "2. Supporting evidence", "3. Skill analysis",
              "4. Resume quality assessment", "5. Career development roadmap", "6. Career comparison", "15-1252.00", "Internal heuristic"):
        assert s in text, s
    assert "TEST CATALOG" in text


def test_edit_then_revalidate(client):
    s = new_session(client, "recipe")
    assert s["validation"]["decision"] == "REJECT"
    r = client.post("/api/resume/validate", json={"session_id": s["session_id"], "text": resume("accountant")})
    assert r.json()["validation"]["decision"] == "ACCEPT"


def test_reject_and_review_enforced_server_side(client):
    s = new_session(client, "cover_letter")
    r = client.post("/api/analyze", json={"session_id": s["session_id"], "text": s["text"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "resume_rejected"
    thin = ("Skills\nPython, SQL and Excel for reporting. I enjoy solving problems with data and learning new analysis tools every week, "
            "and I have built small dashboards for a student society to track membership numbers and event attendance over two terms.")
    s = client.post("/api/resume/text", json={"text": thin}).json()
    assert s["validation"]["decision"] == "REVIEW"
    r = client.post("/api/analyze", json={"session_id": s["session_id"], "text": thin})
    assert r.status_code == 409 and r.json()["error"]["code"] == "confirmation_required"
    r = client.post("/api/analyze", json={"session_id": s["session_id"], "text": thin, "confirm_review": True})
    assert r.status_code == 200


def test_session_errors_and_reset(client):
    assert client.post("/api/analyze", json={"session_id": "nope", "text": "x"}).json()["error"]["code"] == "session_not_found"
    s = new_session(client)
    assert client.get(f"/api/report/{s['session_id']}").json()["error"]["code"] == "analysis_not_found"
    assert client.delete(f"/api/session/{s['session_id']}").json()["deleted"] is True
    assert client.get(f"/api/session/{s['session_id']}/analysis").status_code == 404
    assert client.get("/api/does-not-exist").json()["error"]["code"] == "not_found"


def test_jobs_endpoint(client):
    a = analyzed(client)
    code = a["careers"][1]["code"]
    j = client.post("/api/jobs", json={"session_id": a["session_id"], "code": code, "location": "Remote", "country": "uk"}).json()
    assert j["searches"][0]["linkedin"].endswith("&location=Remote") and j["searches"][0]["indeed"].startswith("https://uk.indeed.com/")
    bad = client.post("/api/jobs", json={"session_id": a["session_id"], "code": "11-1011.00"})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "unknown_career"
    assert client.post("/api/jobs", json={"session_id": a["session_id"], "code": "bad"}).status_code == 422


@pytest.mark.parametrize("q,intent", [("Why was this recommended?", "why"), ("What do the scores mean?", "scores"),
                                      ("Which skills am I missing?", "skills"), ("What should I learn next?", "roadmap"),
                                      ("Compare the three careers", "compare"), ("How can I improve my resume?", "resume"),
                                      ("Find me jobs on LinkedIn", "jobs"), ("Where does the data come from (O*NET)?", "source"),
                                      ("Is my data stored?", "privacy"), ("asdfgh", "unknown")])
def test_assistant_guided(client, q, intent):
    a = analyzed(client, "registered_nurse")
    r = client.post("/api/assistant", json={"session_id": a["session_id"], "message": q, "career_code": a["careers"][0]["code"]})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "guided" and body["intent"] == intent and body["answer"]
    assert "not a generative AI model" in body["notice"]
    if intent == "why":
        assert "Registered Nurses" in body["answer"]


def test_assistant_external_requires_config_and_consent(client, monkeypatch):
    a = analyzed(client)
    body = {"session_id": a["session_id"], "message": "Why?", "mode": "external"}
    monkeypatch.setattr(config, "GEMINI_API_KEY", ""); monkeypatch.setattr(config, "LLM_BASE_URL", ""); monkeypatch.setattr(config, "LLM_API_KEY", ""); monkeypatch.setattr(config, "LLM_MODEL", "")
    assert client.post("/api/assistant", json=body).json()["error"]["code"] == "external_not_configured"
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://llm.invalid/v1"); monkeypatch.setattr(config, "LLM_API_KEY", "sk-test"); monkeypatch.setattr(config, "LLM_MODEL", "m")
    assert client.post("/api/assistant", json=body).json()["error"]["code"] == "consent_required"
    r = client.post("/api/assistant", json=dict(body, consent_external=True)).json()   # unreachable host -> guided fallback
    assert r["mode"] == "guided" and "could not be reached" in r["notice"]
    assert client.get("/api/meta").json()["assistant"].get("api_key") is None


def test_external_answer_sends_summary_not_resume(client, monkeypatch):
    a = analyzed(client)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://llm.test/v1"); monkeypatch.setattr(config, "LLM_API_KEY", "sk-secret"); monkeypatch.setattr(config, "LLM_MODEL", "test-model")
    seen = {}

    def handler(req: httpx.Request):
        seen["auth"] = req.headers["authorization"]; seen["body"] = req.content.decode()
        return httpx.Response(200, json={"choices": [{"message": {"content": "Mocked answer."}}]})
    out = assistant.external_answer(a, "Why?", None, transport=httpx.MockTransport(handler))
    assert out["mode"] == "external" and out["answer"] == "Mocked answer."
    assert seen["auth"] == "Bearer sk-secret"
    assert "Brightline Payments" not in seen["body"] and "arjun.mehta@example.com" not in seen["body"]
    assert "Software Developers" in seen["body"]


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
