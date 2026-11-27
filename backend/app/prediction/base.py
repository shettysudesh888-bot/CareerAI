"""Prediction-service interface.

The frontend and the analysis layer depend only on `CareerPredictor.rank()`, which returns ranked
O*NET codes with named scores. Evidence, skills, roadmap and comparison are computed afterwards from
the O*NET catalog, independently of the predictor, so a different model (e.g. CareerAI V3.1) can be
plugged in through CAREERAI_PREDICTOR without changing the frontend.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .. import config


@dataclass
class RankedCareer:
    code: str
    rank: int
    primary_score: float                       # the score used for ranking (meaning given by `score_semantics`)
    scores: dict[str, float] = field(default_factory=dict)
    details: dict = field(default_factory=dict)


class CareerPredictor(Protocol):
    name: str
    version: str
    score_semantics: str                        # human-readable explanation shown in the UI

    def describe(self) -> dict: ...

    def rank(self, text: str, k: int = 3, preferences: dict | None = None) -> list[RankedCareer]: ...


_predictor = None


def get_predictor() -> CareerPredictor:
    global _predictor
    if _predictor is None:
        if config.PREDICTOR == "v31":
            from .v31_adapter import V31Predictor
            _predictor = V31Predictor(config.V31_DIR)
        elif config.PREDICTOR == "hybrid":
            from .hybrid import HybridRetrievalPredictor
            _predictor = HybridRetrievalPredictor()
        else:
            raise ValueError(f"unknown CAREERAI_PREDICTOR={config.PREDICTOR!r} (use 'hybrid' or 'v31')")
    return _predictor


def reset_for_tests() -> None:
    global _predictor
    _predictor = None
