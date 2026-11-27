"""Offline self-check run at the end of setup: loads the index and model and analyses a sample resume.

    python backend/scripts/self_check.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
SAMPLE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "resumes" / "registered_nurse.txt"


def main() -> int:
    from app import embeddings
    from app.analysis import run_analysis
    from app.index import get_index
    t0 = time.time()
    info = embeddings.verify_model_files()
    print(f"[check] MiniLM weights verified ({info['weights_sha256'][:16]}...)")
    idx = get_index()
    print(f"[check] index: {idx.kind}, O*NET {idx.onet_version}, {len(idx.occupations)} occupations")
    a = run_analysis(SAMPLE.read_text(encoding="utf-8"))
    for c in a["careers"]:
        print(f"[check]   #{c['rank']} {c['code']} {c['title']}  combined={c['primary_score']:.2f} semantic={c['semantic_similarity']:.3f}")
    codes = [c["code"] for c in a["careers"]]
    ok = len(set(codes)) == 3 and all(idx.by_code[c]["title"] == t["title"] for c, t in zip(codes, a["careers"]))
    # O*NET 31.0 contains the Registered Nurses broad occupation and its
    # acute/critical-care detailed occupations. A correct nursing-family hit
    # is robust to the legitimate ordering among those sibling codes.
    nurse_ok = any(code.startswith("29-1141.") for code in codes)
    print(f"[check] sample nurse resume -> Registered Nurses family (29-1141.*) in top 3: {nurse_ok}")
    print(f"[check] {'OK' if ok and nurse_ok else 'FAILED'} in {time.time() - t0:.1f} s")
    return 0 if ok and nurse_ok else 1


if __name__ == "__main__":
    sys.exit(main())
