"""Start the CareerAI server (used by START_CAREERAI.bat). Writes run/careerai.pid so STOP can end exactly this process."""
from __future__ import annotations

import json
import os
import socket
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
from app import config  # noqa: E402

PID_FILE = config.RUN_DIR / "careerai.pid"


def port_free(host: str, port: int) -> bool:
    """True if nothing is listening on host:port. A connection test (not a bind test), so a socket that is
    still closing after a recent stop does not block a restart."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex((host, port)) != 0


def main() -> int:
    config.RUN_DIR.mkdir(parents=True, exist_ok=True)
    if PID_FILE.exists():
        try:
            import psutil
            info = json.loads(PID_FILE.read_text())
            if psutil.pid_exists(info["pid"]) and "run_server.py" in " ".join(psutil.Process(info["pid"]).cmdline()):
                print(f"[careerai] already running (PID {info['pid']}) at http://{info.get('host', config.HOST)}:{info.get('port', config.PORT)}")
                return 0
        except Exception:  # noqa: BLE001
            pass
        PID_FILE.unlink(missing_ok=True)
    if not port_free(config.HOST, config.PORT):
        print(f"[careerai] ERROR: port {config.PORT} is already used by another program. Set CAREERAI_PORT in .env to a free port.")
        return 2
    PID_FILE.write_text(json.dumps({"pid": os.getpid(), "port": config.PORT, "host": config.HOST, "project": str(config.PROJECT_DIR),
                                    "started": time.strftime("%Y-%m-%d %H:%M:%S")}))
    try:
        import uvicorn
        print(f"[careerai] starting on http://{config.HOST}:{config.PORT}  (close this window or run STOP_CAREERAI.bat to stop)")
        os.chdir(BACKEND)
        uvicorn.run("app.main:app", host=config.HOST, port=config.PORT, log_level="info", workers=1)
    finally:
        try:
            if json.loads(PID_FILE.read_text()).get("pid") == os.getpid():
                PID_FILE.unlink()
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
