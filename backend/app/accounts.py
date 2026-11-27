"""Local user accounts and saved analysis history.

Everything is stored in one SQLite file on this computer (default: userdata/careerai_accounts.db, override with
CAREERAI_USERDATA_DIR). Nothing is sent anywhere. Guests never touch this module: their analyses stay in the
in-memory session store and disappear after the session TTL, exactly as before.

Passwords are hashed with PBKDF2-HMAC-SHA256 (stdlib, per-user salt). Log-in returns a random bearer token; only its
SHA-256 hash is stored, so a copied database file cannot be used to sign in.

Schema version 2 (2026-11-27, complete upgrade) adds two tables and changes no existing row:
  * progress  - roadmap ticks per user and roadmap (career code + roadmap mode), so progress is account-specific.
  * meta      - records the schema version.
Before the first v2 start, a one-off copy of the database is written next to it (careerai_accounts.before_v2.db).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import config
from .sessions import store

USERDATA_DIR = Path(os.environ.get("CAREERAI_USERDATA_DIR") or (config.PROJECT_DIR / "userdata")).expanduser().resolve()
DB_PATH = USERDATA_DIR / "careerai_accounts.db"
TOKEN_DAYS = 30
PBKDF2_ROUNDS = 310_000
MAX_SAVED_PER_USER = 100
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None
_fails: dict[str, list[float]] = {}   # email -> recent failed log-in times (simple brute-force brake)


class AuthError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def error_response(e: AuthError) -> JSONResponse:
    return JSONResponse(status_code=e.status, content={"error": {"code": e.code, "message": e.message}})


# ------------------------------------------------------------------------------------------------ storage
def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        USERDATA_DIR.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(DB_PATH, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                pw_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tokens (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created REAL NOT NULL,
                source_label TEXT NOT NULL,
                top_title TEXT,
                top_score REAL,
                careers TEXT NOT NULL,
                quality_score REAL,
                quality_max REAL,
                location TEXT,
                payload TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS analyses_user ON analyses(user_id, created DESC);
            """
        )
        _migrate(c)
        _conn = c
    return _conn


SCHEMA_VERSION = 2


def _schema_version(c: sqlite3.Connection) -> int:
    has_meta = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone()
    if not has_meta:
        return 1
    row = c.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    return int(row["value"]) if row else 1


def _migrate(c: sqlite3.Connection) -> None:
    """Additive, idempotent migrations. Existing users, tokens and saved analyses are never changed or dropped."""
    version = _schema_version(c)
    if version >= SCHEMA_VERSION:
        return
    has_users = c.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] > 0
    backup = USERDATA_DIR / "careerai_accounts.before_v2.db"
    if has_users and not backup.exists():
        # one-off safety copy of the existing accounts before the first schema change
        dst = sqlite3.connect(backup)
        try:
            c.commit()
            c.backup(dst)
        finally:
            dst.close()
    c.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS progress (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            roadmap_key TEXT NOT NULL,
            done TEXT NOT NULL,
            updated REAL NOT NULL,
            PRIMARY KEY (user_id, roadmap_key)
        );
        """
    )
    c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
    c.commit()


def reset_for_tests(path: Path) -> None:
    """Point the store at a throwaway database (tests only)."""
    global _conn, USERDATA_DIR, DB_PATH
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None
        USERDATA_DIR, DB_PATH = path, path / "careerai_accounts.db"
        _fails.clear()


def _hash_pw(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ROUNDS).hex()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _public(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "email": row["email"], "name": row["name"], "created": row["created"]}


def _issue_token(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    db = _db()
    db.execute("DELETE FROM tokens WHERE expires < ?", (now,))
    db.execute("INSERT INTO tokens (token_hash, user_id, expires) VALUES (?, ?, ?)", (_token_hash(token), user_id, now + TOKEN_DAYS * 86400))
    db.commit()
    return token


def current_user(authorization: str | None) -> dict | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization[7:].strip()
    if not token:
        return None
    with _lock:
        row = _db().execute(
            "SELECT u.* FROM tokens t JOIN users u ON u.id = t.user_id WHERE t.token_hash = ? AND t.expires > ?",
            (_token_hash(token), time.time()),
        ).fetchone()
    return _public(row) if row else None


def _require(authorization: str | None) -> dict:
    u = current_user(authorization)
    if not u:
        raise AuthError(401, "not_signed_in", "Please log in again. Your sign-in has expired or is missing.")
    return u


# ------------------------------------------------------------------------------------------------ schemas
class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class LoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class SaveIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)


# ------------------------------------------------------------------------------------------------ routes
router = APIRouter(prefix="/api")


@router.post("/auth/signup")
def signup(body: SignupIn):
    email = body.email.strip().lower()
    name = body.name.strip()
    if not name:
        raise AuthError(422, "invalid_name", "Please enter your name.")
    if not _EMAIL.match(email):
        raise AuthError(422, "invalid_email", "Please enter a valid email address.")
    if len(body.password) < 8:
        raise AuthError(422, "weak_password", "Use a password with at least 8 characters.")
    salt = secrets.token_hex(16)
    pw = _hash_pw(body.password, salt)
    with _lock:
        db = _db()
        if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise AuthError(409, "email_taken", "An account with this email already exists. Log in instead.")
        cur = db.execute("INSERT INTO users (email, name, pw_hash, salt, created) VALUES (?, ?, ?, ?, ?)", (email, name, pw, salt, time.time()))
        db.commit()
        row = db.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        token = _issue_token(row["id"])
    return {"token": token, "user": _public(row)}


@router.post("/auth/login")
def login(body: LoginIn):
    email = body.email.strip().lower()
    now = time.time()
    recent = [t for t in _fails.get(email, []) if now - t < 900]
    if len(recent) >= 8:
        raise AuthError(429, "too_many_attempts", "Too many failed attempts. Wait 15 minutes and try again.")
    with _lock:
        row = _db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not row or not hmac.compare_digest(_hash_pw(body.password, row["salt"]), row["pw_hash"]):
        _fails[email] = recent + [now]
        raise AuthError(401, "bad_credentials", "That email and password don't match an account.")
    _fails.pop(email, None)
    with _lock:
        token = _issue_token(row["id"])
    return {"token": token, "user": _public(row)}


@router.post("/auth/logout")
def logout(authorization: str | None = Header(default=None)):
    if authorization and authorization.lower().startswith("bearer "):
        with _lock:
            db = _db()
            db.execute("DELETE FROM tokens WHERE token_hash = ?", (_token_hash(authorization[7:].strip()),))
            db.commit()
    return {"ok": True}


@router.get("/auth/me")
def me(authorization: str | None = Header(default=None)):
    return {"user": _require(authorization)}


def _analysis_sig(a: dict) -> str:
    body = {k: v for k, v in a.items() if k != "session_id"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _summary(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "created": row["created"],
        "source_label": row["source_label"],
        "top_title": row["top_title"],
        "top_score": row["top_score"],
        "careers": json.loads(row["careers"]),
        "quality_score": row["quality_score"],
        "quality_max": row["quality_max"],
        "location": row["location"],
    }


@router.get("/history")
def history(authorization: str | None = Header(default=None)):
    u = _require(authorization)
    with _lock:
        rows = _db().execute(
            "SELECT id, created, source_label, top_title, top_score, careers, quality_score, quality_max, location "
            "FROM analyses WHERE user_id = ? ORDER BY created DESC", (u["id"],)
        ).fetchall()
    return {"analyses": [_summary(r) for r in rows]}


@router.post("/history")
def save(body: SaveIn, authorization: str | None = Header(default=None)):
    """Save the analysis in a live session to the signed-in user's history. Saving the same session twice is a no-op."""
    u = _require(authorization)
    s = store.get(body.session_id)
    if not s:
        raise AuthError(404, "session_not_found", "This analysis session has expired or was cleared. Please start again.")
    a = s.get("analysis")
    if not a:
        raise AuthError(404, "analysis_not_found", "Run an analysis first.")
    sig = _analysis_sig(a)
    if s.get("history_owner") == u["id"] and s.get("history_id") and s.get("history_sig") in (None, sig):
        # same analysis already saved (a re-analysis in the same session has a new signature and is saved again)
        with _lock:
            still = _db().execute("SELECT 1 FROM analyses WHERE id = ? AND user_id = ?", (s["history_id"], u["id"])).fetchone()
        if still:
            return {"id": s["history_id"], "saved": False}

    src = s.get("source") or {}
    label = src.get("filename") or ("Pasted resume" if src.get("type") == "pasted" else "Resume")
    careers = [{"title": c.get("title"), "score": c.get("primary_score"), "strength": c.get("strength")} for c in a.get("careers", [])[:3]]
    top = careers[0] if careers else {}
    q = a.get("quality") or {}
    payload = {"text": s.get("text", ""), "source": src, "validation": s.get("validation"), "analysis": {k: v for k, v in a.items() if k != "session_id"}}
    with _lock:
        db = _db()
        cur = db.execute(
            "INSERT INTO analyses (user_id, created, source_label, top_title, top_score, careers, quality_score, quality_max, location, payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (u["id"], time.time(), label, top.get("title"), top.get("score"), json.dumps(careers), q.get("score"), q.get("max"),
             (a.get("preferences") or {}).get("location") or None, json.dumps(payload)),
        )
        # keep the newest MAX_SAVED_PER_USER entries
        db.execute(
            "DELETE FROM analyses WHERE user_id = ? AND id NOT IN (SELECT id FROM analyses WHERE user_id = ? ORDER BY created DESC LIMIT ?)",
            (u["id"], u["id"], MAX_SAVED_PER_USER),
        )
        db.commit()
    store.update(body.session_id, history_id=cur.lastrowid, history_owner=u["id"], history_sig=sig)
    return {"id": cur.lastrowid, "saved": True}


@router.post("/history/{entry_id}/open")
def reopen(entry_id: int, authorization: str | None = Header(default=None)):
    """Load a saved analysis into a fresh session so every workspace feature (jobs, roadmap, assistant) works again."""
    u = _require(authorization)
    with _lock:
        row = _db().execute("SELECT payload, created FROM analyses WHERE id = ? AND user_id = ?", (entry_id, u["id"])).fetchone()
    if not row:
        raise AuthError(404, "history_not_found", "That saved analysis no longer exists.")
    p = json.loads(row["payload"])
    sid = store.create(text=p.get("text", ""), source=p.get("source"), validation=p.get("validation"), analysis=p["analysis"],
                       history_id=entry_id, history_owner=u["id"], history_sig=_analysis_sig(p["analysis"]))
    # "text" lets the owner edit this resume and analyse it again ("Edit resume and re-analyse")
    return {**p["analysis"], "session_id": sid, "source": p.get("source"), "saved_at": row["created"], "history_id": entry_id,
            "text": p.get("text", "")}


@router.delete("/history/{entry_id}")
def delete_entry(entry_id: int, authorization: str | None = Header(default=None)):
    u = _require(authorization)
    with _lock:
        db = _db()
        cur = db.execute("DELETE FROM analyses WHERE id = ? AND user_id = ?", (entry_id, u["id"]))
        db.commit()
    return {"deleted": cur.rowcount > 0}


# ------------------------------------------------------------------------------------------------ account settings
class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class DeleteAccountIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)
    confirm: str = Field(min_length=1, max_length=40)


def _check_password(u: dict, password: str) -> sqlite3.Row:
    """Re-check the password of a signed-in user (password change, account deletion), with the same brake as log-in."""
    key = f"user:{u['id']}"
    now = time.time()
    recent = [t for t in _fails.get(key, []) if now - t < 900]
    if len(recent) >= 8:
        raise AuthError(429, "too_many_attempts", "Too many failed attempts. Wait 15 minutes and try again.")
    with _lock:
        row = _db().execute("SELECT * FROM users WHERE id = ?", (u["id"],)).fetchone()
    if not row or not hmac.compare_digest(_hash_pw(password, row["salt"]), row["pw_hash"]):
        _fails[key] = recent + [now]
        raise AuthError(403, "wrong_password", "Your current password is not correct.")
    _fails.pop(key, None)
    return row


@router.get("/auth/account")
def account(authorization: str | None = Header(default=None)):
    """Profile plus what is stored for this account (counts only)."""
    u = _require(authorization)
    with _lock:
        db = _db()
        n = db.execute("SELECT COUNT(*) AS n, MIN(created) AS first, MAX(created) AS last FROM analyses WHERE user_id = ?", (u["id"],)).fetchone()
        p = db.execute("SELECT COUNT(*) AS n FROM progress WHERE user_id = ?", (u["id"],)).fetchone()
        t = db.execute("SELECT COUNT(*) AS n FROM tokens WHERE user_id = ? AND expires > ?", (u["id"], time.time())).fetchone()
    return {"user": u, "saved_analyses": n["n"], "first_saved": n["first"], "last_saved": n["last"], "roadmaps_with_progress": p["n"],
            "active_sign_ins": t["n"], "max_saved": MAX_SAVED_PER_USER, "storage": "This computer only (userdata/careerai_accounts.db)"}


@router.post("/auth/profile")
def update_profile(body: ProfileIn, authorization: str | None = Header(default=None)):
    u = _require(authorization)
    name = " ".join(body.name.split())
    if not name:
        raise AuthError(422, "invalid_name", "Please enter your name.")
    with _lock:
        db = _db()
        db.execute("UPDATE users SET name = ? WHERE id = ?", (name, u["id"]))
        db.commit()
        row = db.execute("SELECT * FROM users WHERE id = ?", (u["id"],)).fetchone()
    return {"user": _public(row)}


@router.post("/auth/password")
def change_password(body: PasswordIn, authorization: str | None = Header(default=None)):
    """Change the password after re-checking the current one. Every other sign-in is ended; this device gets a new token."""
    u = _require(authorization)
    _check_password(u, body.current_password)
    if len(body.new_password) < 8:
        raise AuthError(422, "weak_password", "Use a password with at least 8 characters.")
    if body.new_password == body.current_password:
        raise AuthError(422, "same_password", "Choose a password that is different from your current one.")
    salt = secrets.token_hex(16)
    with _lock:
        db = _db()
        db.execute("UPDATE users SET pw_hash = ?, salt = ? WHERE id = ?", (_hash_pw(body.new_password, salt), salt, u["id"]))
        db.execute("DELETE FROM tokens WHERE user_id = ?", (u["id"],))
        db.commit()
        token = _issue_token(u["id"])
    return {"token": token, "user": u}


@router.post("/auth/delete-account")
def delete_account(body: DeleteAccountIn, authorization: str | None = Header(default=None)):
    """Delete the account and everything stored for it: saved analyses, roadmap progress and sign-ins."""
    u = _require(authorization)
    if body.confirm.strip().upper() != "DELETE":
        raise AuthError(422, "confirmation_required", "Type DELETE to confirm that you want to delete your account.")
    _check_password(u, body.password)
    with _lock:
        db = _db()
        db.execute("DELETE FROM progress WHERE user_id = ?", (u["id"],))
        db.execute("DELETE FROM analyses WHERE user_id = ?", (u["id"],))
        db.execute("DELETE FROM tokens WHERE user_id = ?", (u["id"],))
        db.execute("DELETE FROM users WHERE id = ?", (u["id"],))
        db.commit()
        db.execute("VACUUM")   # don't leave the deleted resume text in free pages of the file
    store.delete_owned_by(u["id"])
    return {"deleted": True}


@router.get("/auth/export")
def export_data(authorization: str | None = Header(default=None)):
    """Everything stored for this account, as JSON (profile, saved analyses with resume text, roadmap progress)."""
    u = _require(authorization)
    with _lock:
        db = _db()
        rows = db.execute("SELECT id, created, payload FROM analyses WHERE user_id = ? ORDER BY created", (u["id"],)).fetchall()
        prog = db.execute("SELECT roadmap_key, done, updated FROM progress WHERE user_id = ?", (u["id"],)).fetchall()
    return {
        "exported_at": time.time(),
        "user": u,
        "saved_analyses": [{"id": r["id"], "created": r["created"], **json.loads(r["payload"])} for r in rows],
        "roadmap_progress": [{"roadmap": r["roadmap_key"], "done": json.loads(r["done"]), "updated": r["updated"]} for r in prog],
    }


# ------------------------------------------------------------------------------------------------ roadmap progress
_ROADMAP_KEY = re.compile(r"^[A-Za-z0-9._:\-]{1,80}\|[a-z_]{1,20}$")
MAX_ITEMS = 400


class ProgressIn(BaseModel):
    roadmap: str = Field(min_length=3, max_length=102)
    done: list[str] = Field(default_factory=list, max_length=MAX_ITEMS)


@router.get("/progress")
def get_progress(authorization: str | None = Header(default=None)):
    """Ticks for every roadmap of the signed-in user, keyed by "<career code>|<roadmap mode>"."""
    u = _require(authorization)
    with _lock:
        rows = _db().execute("SELECT roadmap_key, done FROM progress WHERE user_id = ?", (u["id"],)).fetchall()
    return {"progress": {r["roadmap_key"]: json.loads(r["done"]) for r in rows}}


@router.post("/progress")
def set_progress(body: ProgressIn, authorization: str | None = Header(default=None)):
    u = _require(authorization)
    if not _ROADMAP_KEY.match(body.roadmap):
        raise AuthError(422, "invalid_roadmap", "Unknown roadmap.")
    done = sorted({d[:200] for d in body.done if isinstance(d, str) and d.strip()})
    with _lock:
        db = _db()
        if done:
            db.execute("INSERT OR REPLACE INTO progress (user_id, roadmap_key, done, updated) VALUES (?, ?, ?, ?)",
                       (u["id"], body.roadmap, json.dumps(done), time.time()))
        else:
            db.execute("DELETE FROM progress WHERE user_id = ? AND roadmap_key = ?", (u["id"], body.roadmap))
        db.commit()
    return {"roadmap": body.roadmap, "done": done}
