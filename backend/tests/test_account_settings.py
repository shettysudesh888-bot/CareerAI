"""Account settings, account-specific roadmap progress, account deletion, export and the v1 -> v2 database migration.
Uses a throwaway database and fake sessions, so no model or O*NET index is needed."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from tests.test_accounts import _fake_session, _signup


@pytest.fixture()
def api(tmp_path):
    from app import accounts
    from app.main import app
    accounts.reset_for_tests(tmp_path)
    with TestClient(app) as c:
        yield c


def test_account_profile_and_name(api):
    h = _signup(api)
    info = api.get("/api/auth/account", headers=h).json()
    assert info["user"]["name"] == "Asha" and info["saved_analyses"] == 0 and info["active_sign_ins"] == 1
    assert api.get("/api/auth/account").status_code == 401
    r = api.post("/api/auth/profile", json={"name": "  Asha   K  "}, headers=h)
    assert r.json()["user"]["name"] == "Asha K"
    assert api.get("/api/auth/me", headers=h).json()["user"]["name"] == "Asha K"
    assert api.post("/api/auth/profile", json={"name": "   "}, headers=h).json()["error"]["code"] == "invalid_name"


def test_password_change_checks_current_password_and_ends_other_sign_ins(api):
    h = _signup(api)
    other = {"Authorization": f"Bearer {api.post('/api/auth/login', json={'email': 'a@example.com', 'password': 'secret123'}).json()['token']}"}
    r = api.post("/api/auth/password", json={"current_password": "wrong-one", "new_password": "newsecret1"}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "wrong_password"
    assert api.post("/api/auth/password", json={"current_password": "secret123", "new_password": "short"}, headers=h).json()["error"]["code"] == "weak_password"
    r = api.post("/api/auth/password", json={"current_password": "secret123", "new_password": "newsecret1"}, headers=h)
    assert r.status_code == 200
    fresh = {"Authorization": f"Bearer {r.json()['token']}"}
    assert api.get("/api/auth/me", headers=fresh).status_code == 200
    assert api.get("/api/auth/me", headers=h).status_code == 401
    assert api.get("/api/auth/me", headers=other).status_code == 401
    assert api.post("/api/auth/login", json={"email": "a@example.com", "password": "secret123"}).status_code == 401
    assert api.post("/api/auth/login", json={"email": "a@example.com", "password": "newsecret1"}).status_code == 200


def test_password_recheck_is_rate_limited(api):
    h = _signup(api)
    for _ in range(8):
        api.post("/api/auth/password", json={"current_password": "nope-nope", "new_password": "newsecret1"}, headers=h)
    r = api.post("/api/auth/password", json={"current_password": "secret123", "new_password": "newsecret1"}, headers=h)
    assert r.status_code == 429


def test_progress_is_per_account(api):
    a = _signup(api)
    b = _signup(api, "b@example.com")
    key = "15-2051.00|standard"
    assert api.post("/api/progress", json={"roadmap": key, "done": ["1:topic:python", "1:topic:python", "2:milestone:x"]}, headers=a).json()["done"] == [
        "1:topic:python", "2:milestone:x"]
    assert api.get("/api/progress", headers=a).json()["progress"] == {key: ["1:topic:python", "2:milestone:x"]}
    assert api.get("/api/progress", headers=b).json()["progress"] == {}
    assert api.get("/api/progress").status_code == 401
    # custom target careers have ":" in their code; anything else is refused
    assert api.post("/api/progress", json={"roadmap": "custom:ab12|gemini", "done": ["1:a:b"]}, headers=b).status_code == 200
    assert api.post("/api/progress", json={"roadmap": "../../etc|x", "done": []}, headers=b).json()["error"]["code"] == "invalid_roadmap"
    # an empty list removes the row
    api.post("/api/progress", json={"roadmap": key, "done": []}, headers=a)
    assert api.get("/api/progress", headers=a).json()["progress"] == {}


def test_progress_survives_a_new_sign_in(api):
    h = _signup(api)
    api.post("/api/progress", json={"roadmap": "15-1252.00|standard", "done": ["1:topic:git"]}, headers=h)
    api.post("/api/auth/logout", headers=h)
    h2 = {"Authorization": f"Bearer {api.post('/api/auth/login', json={'email': 'a@example.com', 'password': 'secret123'}).json()['token']}"}
    assert api.get("/api/progress", headers=h2).json()["progress"] == {"15-1252.00|standard": ["1:topic:git"]}


def test_delete_one_saved_analysis_only_for_its_owner(api):
    a = _signup(api)
    b = _signup(api, "b@example.com")
    entry = api.post("/api/history", json={"session_id": _fake_session()}, headers=a).json()["id"]
    assert api.delete(f"/api/history/{entry}", headers=b).json()["deleted"] is False
    assert len(api.get("/api/history", headers=a).json()["analyses"]) == 1
    assert api.delete(f"/api/history/{entry}", headers=a).json()["deleted"] is True
    assert api.get("/api/history", headers=a).json()["analyses"] == []


def test_saving_again_after_deleting_or_reanalysing(api):
    from app.sessions import store
    h = _signup(api)
    sid = _fake_session()
    first = api.post("/api/history", json={"session_id": sid}, headers=h).json()
    assert api.post("/api/history", json={"session_id": sid}, headers=h).json()["saved"] is False
    # a re-analysis in the same session is a different analysis and is saved as a new entry
    s = store.get(sid)
    store.update(sid, analysis={**s["analysis"], "quality": {"score": 80, "max": 100}})
    again = api.post("/api/history", json={"session_id": sid}, headers=h).json()
    assert again["saved"] is True and again["id"] != first["id"]
    # a deleted entry can be saved again from the still-open session
    api.delete(f"/api/history/{again['id']}", headers=h)
    assert api.post("/api/history", json={"session_id": sid}, headers=h).json()["saved"] is True


def test_reopen_returns_entry_id_and_text(api):
    h = _signup(api)
    entry = api.post("/api/history", json={"session_id": _fake_session()}, headers=h).json()["id"]
    opened = api.post(f"/api/history/{entry}/open", headers=h).json()
    assert opened["history_id"] == entry and opened["text"] == "resume text"


def test_export_contains_only_this_account(api):
    a = _signup(api)
    b = _signup(api, "b@example.com")
    api.post("/api/history", json={"session_id": _fake_session("mine.pdf")}, headers=a)
    api.post("/api/history", json={"session_id": _fake_session("theirs.pdf")}, headers=b)
    api.post("/api/progress", json={"roadmap": "15-2051.00|standard", "done": ["1:topic:sql"]}, headers=a)
    ex = api.get("/api/auth/export", headers=a).json()
    assert ex["user"]["email"] == "a@example.com"
    assert [x["source"]["filename"] for x in ex["saved_analyses"]] == ["mine.pdf"]
    assert ex["roadmap_progress"][0]["done"] == ["1:topic:sql"]
    assert "pw_hash" not in json.dumps(ex) and "salt" not in ex["user"]


def test_delete_account_needs_password_and_confirmation_and_removes_everything(api, tmp_path):
    from app.sessions import store
    a = _signup(api)
    b = _signup(api, "b@example.com")
    entry = api.post("/api/history", json={"session_id": _fake_session()}, headers=a).json()["id"]
    reopened = api.post(f"/api/history/{entry}/open", headers=a).json()["session_id"]
    api.post("/api/progress", json={"roadmap": "15-2051.00|standard", "done": ["1:topic:sql"]}, headers=a)
    api.post("/api/history", json={"session_id": _fake_session()}, headers=b)

    assert api.post("/api/auth/delete-account", json={"password": "secret123", "confirm": "yes"}, headers=a).json()["error"]["code"] == "confirmation_required"
    assert api.post("/api/auth/delete-account", json={"password": "wrong-pass", "confirm": "DELETE"}, headers=a).status_code == 403
    assert api.get("/api/auth/me", headers=a).status_code == 200

    assert api.post("/api/auth/delete-account", json={"password": "secret123", "confirm": "DELETE"}, headers=a).json() == {"deleted": True}
    assert api.get("/api/auth/me", headers=a).status_code == 401
    assert store.get(reopened) is None
    assert api.post("/api/auth/login", json={"email": "a@example.com", "password": "secret123"}).status_code == 401
    db = sqlite3.connect(tmp_path / "careerai_accounts.db")
    assert db.execute("SELECT COUNT(*) FROM users WHERE email = 'a@example.com'").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM progress").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM analyses").fetchone()[0] == 1          # the other account's entry stays
    db.close()
    assert len(api.get("/api/history", headers=b).json()["analyses"]) == 1


def test_frontend_only_uses_methods_the_server_allows():
    # CORS allows GET, POST and DELETE; the new account endpoints must not need PUT or PATCH.
    import pathlib
    src = "\n".join(p.read_text(encoding="utf-8") for p in (pathlib.Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib").glob("*.ts"))
    assert '"PUT"' not in src and '"PATCH"' not in src


V1_DB = """
import sqlite3, sys, json, time
c = sqlite3.connect(sys.argv[1])
c.executescript('''
CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL, pw_hash TEXT NOT NULL, salt TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE tokens (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires REAL NOT NULL);
CREATE TABLE analyses (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, created REAL NOT NULL,
  source_label TEXT NOT NULL, top_title TEXT, top_score REAL, careers TEXT NOT NULL, quality_score REAL, quality_max REAL, location TEXT, payload TEXT NOT NULL);
CREATE INDEX analyses_user ON analyses(user_id, created DESC);
''')
c.execute("INSERT INTO users (email, name, pw_hash, salt, created) VALUES ('old@example.com', 'Old User', ?, ?, ?)", (sys.argv[2], sys.argv[3], time.time()))
payload = {"text": "old resume", "source": {"type": "pasted"}, "validation": None, "analysis": {"careers": [{"title": "Statisticians", "code": "15-2041.00"}], "preferences": {}}}
c.execute("INSERT INTO analyses (user_id, created, source_label, top_title, top_score, careers, payload) VALUES (1, ?, 'Pasted resume', 'Statisticians', 0.5, '[]', ?)",
          (time.time(), json.dumps(payload)))
c.commit()
"""


def test_v1_database_is_migrated_without_losing_accounts_or_saved_analyses(tmp_path):
    from app import accounts
    from app.main import app
    salt = "00" * 16
    subprocess.run([sys.executable, "-c", V1_DB, str(tmp_path / "careerai_accounts.db"), accounts._hash_pw("oldpassword", salt), salt], check=True)
    accounts.reset_for_tests(tmp_path)
    with TestClient(app) as api:
        r = api.post("/api/auth/login", json={"email": "old@example.com", "password": "oldpassword"})
        assert r.status_code == 200, r.text
        h = {"Authorization": f"Bearer {r.json()['token']}"}
        items = api.get("/api/history", headers=h).json()["analyses"]
        assert len(items) == 1 and items[0]["top_title"] == "Statisticians"
        assert api.post(f"/api/history/{items[0]['id']}/open", headers=h).json()["text"] == "old resume"
        assert api.post("/api/progress", json={"roadmap": "15-2041.00|standard", "done": ["1:topic:r"]}, headers=h).status_code == 200
    # a safety copy of the v1 file was made before the change, and holds the original rows
    backup = tmp_path / "careerai_accounts.before_v2.db"
    assert backup.exists()
    b = sqlite3.connect(backup)
    assert b.execute("SELECT email FROM users").fetchall() == [("old@example.com",)]
    assert b.execute("SELECT name FROM sqlite_master WHERE name = 'progress'").fetchone() is None
    b.close()
    db = sqlite3.connect(tmp_path / "careerai_accounts.db")
    assert db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone() == ("2",)
    db.close()
    # starting again does not migrate twice or overwrite the backup
    before = backup.stat().st_mtime_ns
    accounts.reset_for_tests(tmp_path)
    accounts._db()
    assert backup.stat().st_mtime_ns == before


def test_new_database_needs_no_backup(tmp_path):
    from app import accounts
    accounts.reset_for_tests(tmp_path)
    accounts._db()
    assert not (tmp_path / "careerai_accounts.before_v2.db").exists()
