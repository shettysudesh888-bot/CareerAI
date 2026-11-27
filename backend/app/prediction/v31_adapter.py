"""Optional adapter for a separately trained and evaluated CareerAI V3.1 model (off by default).

Enable with CAREERAI_PREDICTOR=v31 and CAREERAI_V31_DIR=<folder containing the V3.1 project>, e.g. the
extracted CareerAI_V3_1_Final.zip. The V3.1 model covers only its own 25 occupations; its scores are
Linear SVM decision margins or XGBoost outputs, not probabilities. Everything else in CareerAI (evidence,
skills, roadmap, comparison, report) is still computed from the O*NET catalog for the returned codes.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

from ..index import get_index
from ..textutil import redact_contact
from .base import RankedCareer


class V31Predictor:
    name = "careerai-v3.1"
    version = "3.1"

    def __init__(self, directory: str, experiment: str | None = None):
        d = Path(directory).expanduser()
        if not (d / "predict.py").is_file():
            raise RuntimeError(f"CAREERAI_V31_DIR does not contain the V3.1 project (predict.py not found): {d}")
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
        predict = importlib.import_module("predict")
        self.experiment = experiment or predict.default_experiment()
        self.pipe = predict.Pipeline(self.experiment)
        self.score_semantics = (f"CareerAI V3.1 supervised model ({self.experiment}), trained on synthetic resumes for 25 occupations. "
                                f"Scores are {self.pipe.score_type}. Not a probability.")
        idx = get_index()
        self.unknown = [c["onet_code"] for c in self.pipe.classes if c["onet_code"] not in idx.by_code]

    def describe(self) -> dict:
        return {"name": self.name, "version": self.version, "type": "supervised classifier (25 occupations)", "experiment": self.experiment,
                "codes_missing_from_catalog": self.unknown, "score_semantics": self.score_semantics}

    def rank(self, text: str, k: int = 3, preferences: dict | None = None) -> list[RankedCareer]:
        preds = self.pipe.predict([redact_contact(text)], k=min(k, len(self.pipe.classes)))[0]
        return [RankedCareer(code=p["onet_code"], rank=p["rank"], primary_score=float(p["score"]), scores={"v31_score": float(p["score"])},
                             details={"label": p["occupation_label"]}) for p in preds]
