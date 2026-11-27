"""Optional: exercises the V3.1 adapter if a CareerAI V3.1 project folder is available (CAREERAI_V31_TEST_DIR)."""
import os
from pathlib import Path

import pytest

V31 = os.environ.get("CAREERAI_V31_TEST_DIR", "")


@pytest.mark.skipif(not (V31 and (Path(V31) / "predict.py").is_file()), reason="CareerAI V3.1 project not available")
def test_v31_adapter_ranks_known_codes(fixture_index):
    from app.prediction.v31_adapter import V31Predictor
    from tests.conftest import resume
    p = V31Predictor(V31, experiment="tfidf_linear_svm")
    r = p.rank(resume("registered_nurse"), 3)
    assert len(r) == 3 and r[0].code == "29-1141.00" and len({x.code for x in r}) == 3
    assert "Not a probability" in p.score_semantics
