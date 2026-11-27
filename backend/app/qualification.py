"""Cautious preparation-fit signal for ranking.

O*NET Job Zones are broad preparation descriptions, not licensing rules.  This
module only uses explicit degree and duration wording as a small tie-breaker;
it never excludes an occupation or infers a credential.
"""
from __future__ import annotations

import re

import numpy as np

from . import config


def _weight() -> float:
    try:
        value = float(__import__("os").environ.get("CAREERAI_QUALIFICATION_WEIGHT", "0.08"))
    except ValueError:
        value = 0.08
    return min(max(value, 0.0), 0.10)


def _education_level(text: str) -> float | None:
    t = text.lower()
    if re.search(r"\b(ph\.?d|doctorate|doctoral|md|mbbs|jd)\b", t):
        return 5.0
    if re.search(r"\b(master'?s?|m\.?(?:s|a|ba|eng))\b", t):
        return 4.0
    if re.search(r"\b(bachelor'?s?|b\.?(?:s|a|sc|tech|eng))\b", t):
        return 3.0
    if re.search(r"\b(associate(?:'?s)?|diploma|certificate)\b", t):
        return 2.0
    if re.search(r"\b(high school|secondary school)\b", t):
        return 1.0
    return None


def _experience_level(text: str) -> float | None:
    years = [float(x) for x in re.findall(r"\b(\d{1,2}(?:\.\d+)?)\+?\s+years?(?:\s+of)?\s+(?:relevant\s+)?experience\b", text.lower())]
    if not years:
        return None
    y = max(years)
    return 1.0 if y < 1 else 2.0 if y < 2 else 3.0 if y < 5 else 4.0 if y < 8 else 5.0


def ranking_signal(text: str, idx) -> tuple[np.ndarray | None, dict]:
    """Return a standardised soft alignment to Job Zone, or no signal if unknown."""
    if idx.kind == "test_fixture" or not _weight():
        return None, {"used": False, "reason": "disabled for test catalog or zero weight"}
    education, experience = _education_level(text), _experience_level(text)
    known = [v for v in (education, experience) if v is not None]
    if not known:
        return None, {"used": False, "reason": "no explicit education or experience duration"}
    level = (0.65 * education + 0.35 * experience) if education is not None and experience is not None else known[0]
    zones = np.array([float(o.get("job_zone") or level) for o in idx.occupations], dtype=np.float64)
    # Smooth, bounded preference. A one-zone difference is still useful; no
    # career is filtered out and absent Job Zone data remains neutral.
    raw = -np.minimum(np.abs(zones - level), 4.0) / 4.0
    mask = idx.rankable
    sd = float(raw[mask].std())
    if not sd:
        return None, {"used": False, "reason": "Job Zone data has no variation"}
    return (raw - float(raw[mask].mean())) / sd, {"used": True, "profile_level": round(level, 2), "education_level": education, "experience_level": experience, "weight": _weight()}
