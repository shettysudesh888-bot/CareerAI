"""In-memory, time-limited analysis sessions. Nothing is written to disk; restarting the server clears everything."""
from __future__ import annotations

import secrets
import threading
import time

from . import config


class SessionStore:
    def __init__(self, ttl_minutes: int, max_sessions: int):
        self.ttl = ttl_minutes * 60
        self.max = max_sessions
        self._d: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _purge(self):
        now = time.time()
        for k in [k for k, v in self._d.items() if now - v["touched"] > self.ttl]:
            del self._d[k]
        while len(self._d) > self.max:
            oldest = min(self._d, key=lambda k: self._d[k]["touched"])
            del self._d[oldest]

    def create(self, **data) -> str:
        sid = secrets.token_urlsafe(18)
        with self._lock:
            self._purge()
            self._d[sid] = {"created": time.time(), "touched": time.time(), **data}
        return sid

    def get(self, sid: str) -> dict | None:
        with self._lock:
            self._purge()
            s = self._d.get(sid)
            if s:
                s["touched"] = time.time()
            return s

    def update(self, sid: str, **data) -> dict | None:
        with self._lock:
            s = self._d.get(sid)
            if s:
                s.update(data); s["touched"] = time.time()
            return s

    def delete(self, sid: str) -> bool:
        with self._lock:
            return self._d.pop(sid, None) is not None

    def delete_owned_by(self, user_id: int) -> int:
        """Remove every live session linked to a user's saved history (used when the account is deleted)."""
        with self._lock:
            gone = [k for k, v in self._d.items() if v.get("history_owner") == user_id]
            for k in gone:
                del self._d[k]
            return len(gone)

    def count(self) -> int:
        with self._lock:
            self._purge()
            return len(self._d)


store = SessionStore(config.SESSION_TTL_MINUTES, config.MAX_SESSIONS)
