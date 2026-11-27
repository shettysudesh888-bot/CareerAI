"""Shared fixtures. Builds the TEST FIXTURE catalog (not O*NET data) and its index once per test session.
Requires the verified MiniLM model in models/all-MiniLM-L6-v2 (run backend/scripts/download_model.py)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
FIX = Path(__file__).resolve().parent / "fixtures"
RESUMES = FIX / "resumes"


@pytest.fixture(scope="session")
def fixture_index(tmp_path_factory):
    from app import config, embeddings
    try:
        embeddings.verify_model_files()
    except embeddings.ModelUnavailable as e:
        pytest.skip(f"MiniLM model not available: {e}")
    raw = tmp_path_factory.mktemp("onet_fixture")
    out = tmp_path_factory.mktemp("index_fixture")
    subprocess.run([sys.executable, str(FIX / "make_fixture_catalog.py"), str(raw)], check=True)
    r = subprocess.run([sys.executable, str(BACKEND / "scripts" / "build_index.py"), "--onet-dir", str(raw), "--out", str(out), "--kind", "test_fixture"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    from app import analysis, index
    from app.prediction import base
    index.reset_for_tests(out)
    base.reset_for_tests()
    analysis._matcher = None
    config.PREDICTOR = "hybrid"
    return {"raw": raw, "index": out}


@pytest.fixture(scope="session")
def client(fixture_index):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


def resume(name: str) -> str:
    return (RESUMES / f"{name}.txt").read_text(encoding="utf-8")
