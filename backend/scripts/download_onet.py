"""Download the official O*NET 31.0 database CSV files needed by CareerAI.

    python backend/scripts/download_onet.py [--force]

Source: https://www.onetcenter.org/database.html (O*NET 31.0, CSV format), CC BY 4.0, USDOL/ETA.
O*NET does not publish file checksums, so integrity is checked by (1) a successful HTTPS download,
(2) parsing every file with the expected columns and (3) comparing data-row counts with the counts
stated in the official O*NET 31.0 data dictionary. SHA-256 hashes of what was downloaded are written
to data/onet/31.0/download_log.json so the exact files can be identified later.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config  # noqa: E402
from app.onet.source import OnetFormatError, load_catalog, sha256_file  # noqa: E402


def fetch(url: str, dest: Path, attempts: int = 3) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    last = None
    for i in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "CareerAI-setup/1.0 (+local install)"})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                if r.status != 200:
                    raise OSError(f"HTTP {r.status}")
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
            if tmp.stat().st_size == 0:
                raise OSError("empty response")
            tmp.replace(dest)
            return
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"  attempt {i}/{attempts} failed: {e}")
            time.sleep(2 * i)
    raise SystemExit(f"[onet] ERROR: could not download {url}: {last}\n"
                     "Check your internet connection or proxy, or download the file manually from "
                     "https://www.onetcenter.org/database.html (CSV) into " + str(dest.parent))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="download again even if files exist")
    ap.add_argument("--dir", default=str(config.ONET_RAW_DIR))
    a = ap.parse_args()
    d = Path(a.dir)
    d.mkdir(parents=True, exist_ok=True)
    print(f"[onet] O*NET {config.ONET_VERSION} -> {d}")
    for name in config.ONET_FILES:
        dest = d / name
        if dest.is_file() and dest.stat().st_size > 0 and not a.force:
            print(f"  {name}: present, skipping download")
            continue
        print(f"  downloading {name} ...")
        fetch(config.ONET_BASE_URL + name, dest)
    print("[onet] checking structure and row counts ...")
    try:
        occs, _, report = load_catalog(d, config.ONET_FILES)
    except OnetFormatError as e:
        print(f"[onet] ERROR: {e}")
        return 2
    count_problems = [w for w in report["warnings"] if "official dictionary states" in w]
    for w in report["warnings"]:
        print(f"[onet] WARNING: {w}")
    log = {"version": config.ONET_VERSION, "source": config.ONET_BASE_URL, "downloaded_or_checked_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
           "license": config.ONET_LICENSE, "files": {n: {"sha256": sha256_file(d / n), "bytes": (d / n).stat().st_size,
                                                         "rows": report["files"].get(n, {}).get("rows"), "expected_rows": config.ONET_FILES[n]}
                                                     for n in config.ONET_FILES},
           "occupations": len(occs), "warnings": report["warnings"]}
    (d / "download_log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")
    if count_problems:
        print("[onet] ERROR: row counts differ from the official O*NET 31.0 dictionary. The download may be incomplete or "
              "the files may belong to another release. Re-run with --force.")
        return 3
    print(f"[onet] OK: {len(occs)} occupations; hashes recorded in {d / 'download_log.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
