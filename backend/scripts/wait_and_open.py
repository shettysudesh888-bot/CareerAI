"""Wait until the CareerAI server answers /api/health, then open the browser (used by START_CAREERAI.bat)."""
from __future__ import annotations

import json
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config  # noqa: E402


def main() -> int:
    url = f"http://{config.HOST}:{config.PORT}"
    no_browser = "--no-browser" in sys.argv
    deadline = time.time() + 180
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=5) as r:
                h = json.loads(r.read())
            print(f"[careerai] server is up: status={h['status']}")
            for p in h.get("problems", []):
                print(f"[careerai] note: {p}")
            if not no_browser:
                webbrowser.open(url)
            print(f"[careerai] open {url} in your browser")
            return 0 if h["status"] == "ok" else 1
        except Exception:  # noqa: BLE001
            time.sleep(1.5)
    print("[careerai] ERROR: the server did not respond within 3 minutes. Check the 'CareerAI server' window for errors.")
    return 2


if __name__ == "__main__":
    sys.exit(main())
