"""Guard for the hard rule: content-quality fixes must not change the ranking model.

Re-runs the 12 recorded resumes (4 reference personas + 8 test fixtures) against the official O*NET 31.0 index
and checks the top-3 codes, order and every score component. Skipped when the real index or models are absent."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
BASELINE = HERE / "fixtures" / "ranking_baseline_onet31.json"
SAMPLES = HERE.parent.parent / "CareerAI_Frontend_Reference" / "SAMPLE_API_RESPONSES.json"


def _real_index():
    from app import config, embeddings
    try:
        embeddings.verify_model_files()
    except embeddings.ModelUnavailable:
        return None
    # config.INDEX_DIR may already point at the TEST FIXTURE index (conftest); use the configured real location.
    manifest = config._path("CAREERAI_INDEX_DIR", config.DATA_DIR / "index") / "manifest.json"
    if not manifest.is_file() or json.loads(manifest.read_text(encoding="utf-8")).get("kind") != "official_onet":
        return None
    return config.INDEX_DIR


def test_rankings_match_recorded_baseline():
    if _real_index() is None or not SAMPLES.is_file():
        pytest.skip("official O*NET index, models or reference samples not available")
    import subprocess
    import sys
    # Run in a fresh interpreter: the session fixtures in conftest swap the index to the TEST FIXTURE catalog.
    code = r'''
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from app.analysis import run_analysis
base = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["cases"]
samples = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
out = {}
for k, case in base.items():
    if "sample" in case:
        text = samples[case["sample"]]["extract_and_validation"]["text"]
    else:
        text = (Path(sys.argv[1]) / "tests" / "fixtures" / "resumes" / (case["fixture"] + ".txt")).read_text(encoding="utf-8")
    a = run_analysis(text, case["preferences"])
    out[k] = [{"code": c["code"], "scores": c["scores"]} for c in a["careers"]]
print("JSON:" + json.dumps(out))
'''
    r = subprocess.run([sys.executable, "-c", code, str(HERE.parent), str(BASELINE), str(SAMPLES)], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-3000:]
    got = json.loads(next(l for l in r.stdout.splitlines() if l.startswith("JSON:"))[5:])
    base = json.loads(BASELINE.read_text(encoding="utf-8"))["cases"]
    for k, case in base.items():
        assert [c["code"] for c in got[k]] == [c["code"] for c in case["top3"]], k
        for g, b in zip(got[k], case["top3"]):
            for comp, v in b["scores"].items():
                assert g["scores"][comp] == pytest.approx(v, abs=1e-4), (k, g["code"], comp)
