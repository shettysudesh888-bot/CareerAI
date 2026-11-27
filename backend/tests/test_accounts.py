"""Local accounts and saved history. Uses a throwaway database and a fake analysis, so no model or O*NET index is needed."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def api(tmp_path):
    from app import accounts
    from app.main import app
    accounts.reset_for_tests(tmp_path)
    with TestClient(app) as c:
        yield c


def _fake_session(name="cv.pdf"):
    from app.sessions import store
    analysis = {
        "careers": [{"title": "Data Scientists", "primary_score": 0.61, "strength": "strong", "code": "15-2051.00"},
                    {"title": "Statisticians", "primary_score": 0.52, "strength": "moderate", "code": "15-2041.00"}],
        "quality": {"score": 72, "max": 100},
        "preferences": {"location": "Bengaluru"},
    }
    return store.create(text="resume text", source={"type": "file", "filename": name}, validation={"decision": "ACCEPT"}, analysis=analysis)


def _signup(api, email="a@example.com", password="secret123"):
    r = api.post("/api/auth/signup", json={"name": "Asha", "email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_signup_login_me_logout(api):
    h = _signup(api)
    assert api.get("/api/auth/me", headers=h).json()["user"]["email"] == "a@example.com"
    assert api.post("/api/auth/signup", json={"name": "X", "email": "A@example.com", "password": "secret123"}).status_code == 409
    assert api.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-pass"}).json()["error"]["code"] == "bad_credentials"
    r = api.post("/api/auth/login", json={"email": " A@Example.com ", "password": "secret123"})
    assert r.status_code == 200
    h2 = {"Authorization": f"Bearer {r.json()['token']}"}
    api.post("/api/auth/logout", headers=h2)
    assert api.get("/api/auth/me", headers=h2).status_code == 401
    assert api.get("/api/auth/me", headers=h).status_code == 200


def test_signup_validation(api):
    assert api.post("/api/auth/signup", json={"name": "A", "email": "nope", "password": "secret123"}).json()["error"]["code"] == "invalid_email"
    assert api.post("/api/auth/signup", json={"name": "A", "email": "b@example.com", "password": "short"}).json()["error"]["code"] == "weak_password"


def test_history_save_list_open_delete(api):
    h = _signup(api)
    sid = _fake_session()
    assert api.post("/api/history", json={"session_id": sid}).status_code == 401
    r = api.post("/api/history", json={"session_id": sid}, headers=h).json()
    assert r["saved"] is True
    assert api.post("/api/history", json={"session_id": sid}, headers=h).json()["saved"] is False   # no duplicates

    items = api.get("/api/history", headers=h).json()["analyses"]
    assert len(items) == 1 and items[0]["top_title"] == "Data Scientists" and items[0]["source_label"] == "cv.pdf"

    opened = api.post(f"/api/history/{r['id']}/open", headers=h).json()
    assert opened["careers"][0]["title"] == "Data Scientists" and opened["session_id"] != sid
    # the reopened session works with existing endpoints and is not saved a second time
    assert api.get(f"/api/session/{opened['session_id']}/analysis").status_code == 200
    assert api.post("/api/history", json={"session_id": opened["session_id"]}, headers=h).json()["saved"] is False

    # another user cannot see or open it
    h_other = _signup(api, "b@example.com")
    assert api.get("/api/history", headers=h_other).json()["analyses"] == []
    assert api.post(f"/api/history/{r['id']}/open", headers=h_other).status_code == 404

    assert api.delete(f"/api/history/{r['id']}", headers=h).json()["deleted"] is True
    assert api.get("/api/history", headers=h).json()["analyses"] == []


def test_guest_routes_unchanged(api):
    assert api.get("/api/nope").json()["error"]["code"] == "not_found"
    assert api.get("/api/history").status_code == 401
