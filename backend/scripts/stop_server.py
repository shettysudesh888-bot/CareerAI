"""Stop the CareerAI server started by START_CAREERAI.bat (used by STOP_CAREERAI.bat).

Only the process recorded in run/careerai.pid is stopped, and only after confirming that its command line
is this project's run_server.py. No process is ever stopped by name, so other Python programs and other
CareerAI installations are never affected.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config  # noqa: E402

PID_FILE = config.RUN_DIR / "careerai.pid"


def main() -> int:
    import psutil
    if not PID_FILE.exists():
        print("[careerai] not running (no PID file).")
        return 0
    try:
        info = json.loads(PID_FILE.read_text())
        pid = int(info["pid"])
    except Exception:  # noqa: BLE001
        print("[careerai] PID file is unreadable; removing it.")
        PID_FILE.unlink(missing_ok=True)
        return 0
    if not psutil.pid_exists(pid):
        print(f"[careerai] process {pid} is no longer running; cleaning up.")
        PID_FILE.unlink(missing_ok=True)
        return 0
    p = psutil.Process(pid)
    cmd = " ".join(p.cmdline())
    script = str(Path(__file__).with_name("run_server.py"))
    if "run_server.py" not in cmd or (script.lower() not in cmd.lower() and str(config.PROJECT_DIR).lower() not in cmd.lower()
                                      and Path(p.cwd()).resolve() != (config.PROJECT_DIR / "backend").resolve()):
        print(f"[careerai] PID {pid} belongs to another program ({cmd[:120]}). It was NOT stopped. Removing the stale PID file.")
        PID_FILE.unlink(missing_ok=True)
        return 1
    p.terminate()
    try:
        p.wait(timeout=10)
    except psutil.TimeoutExpired:
        p.kill()
        p.wait(timeout=5)
    PID_FILE.unlink(missing_ok=True)
    print(f"[careerai] stopped (PID {pid}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
