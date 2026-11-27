"""Which resume lines count as sentence-level evidence, and the similarity thresholds used for it.

One statement rule (is_activity_statement) applies to O*NET task evidence and to semantic evidence for abstract
skills, knowledge and transferable skills. Thresholds are per evidence type, because a resume sentence is compared
with a full task statement in one case and with a short O*NET element definition in the other, and the second
gives systematically lower cosines. Both values are returned with every analysis (analysis["evidence_rules"]) and
shown on the Methodology page. Requirements that the resume NAMES exactly (software, or a multi-word skill
name) are matched separately and do not depend on these thresholds.
"""
from __future__ import annotations

import re

from .quality import ACTION_VERBS, GERUND_PAST
from .textutil import YEAR_RE
from .validation import DEGREE_RE, ROLE_RE, section_of

_MONTH_RE = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\bpresent\b|\bcurrent\b", re.I)

# Minimum MiniLM cosine between a resume statement and an O*NET task statement.
TASK_EVIDENCE_MIN = 0.35
# At or above this, a sentence/task match is shown as a close match; between TASK_EVIDENCE_MIN and this it is shown
# as related wording. Hand audit 2026-11-27: 81% of matches at >= 0.50 were right or partly right, 57% below.
TASK_CLOSE_MIN = 0.50
# Minimum MiniLM cosine for a skill / knowledge element to count as shown in the resume.
SKILL_EVIDENCE_MIN = 0.40
# Between this and SKILL_EVIDENCE_MIN the closest sentence is shown as related wording; the item stays not confirmed.
SKILL_RELATED_MIN = 0.33


def evidence_rules() -> dict:
    return {
        "task_evidence_min": TASK_EVIDENCE_MIN,
        "task_close_min": TASK_CLOSE_MIN,
        "skill_evidence_min": SKILL_EVIDENCE_MIN,
        "skill_related_min": SKILL_RELATED_MIN,
        "statement_rule": "Only statements describing an activity count as sentence evidence: section headings, degree and "
                          "institution lines, coursework lists, comma-separated skill lists and profile or objective lines "
                          "(for example 'Engineer with 4 years of experience' or 'looking for a role in ...') are excluded. A listed "
                          "item such as 'Python' still counts when it names a requirement exactly.",
    }

_LABEL_LIST_RE = re.compile(r"^[A-Za-z][A-Za-z /&+-]{1,40}:\s*\S")
# Summary / objective lines describe the person, not something they did: "Backend software engineer with 4 years of
# experience ...", "Civil engineering graduate looking for ...", "Teacher moving into instructional design".
_PROFILE_RE = re.compile(
    r"\b(\d+\+?|one|two|three|four|five|six|seven|eight|nine|ten|several|many)\s+years?\b(?:\s+of)?\s+(?:\w+\s+){0,3}experience\b"
    r"|\byears? of experience\b|\blooking for\b|\bseeking\b|\bmoving into\b|\baspiring\b|\bpassionate about\b"
    r"|\bcareer objective\b|\bopen to\b",
    re.I,
)
_COURSEWORK_RE = re.compile(r"\b(relevant )?(course ?work|courses|modules|subjects)\b\s*:", re.I)


def is_activity_statement(s: str) -> bool:
    """Whether a resume line describes something the person did (usable as task evidence).

    Headings, education lines, coursework lists and comma-separated skill lists are excluded: they can be
    semantically close to an O*NET task ("B.S. in Computer Science" ~ "Supervise programmers") without
    showing that the person performed it."""
    t = s.strip()
    words_ = t.split()
    if len(words_) < 5 or section_of(t):
        return False
    if _COURSEWORK_RE.search(t):
        return False
    items = [p for p in re.split(r"[,;|•·]", t) if p.strip()]
    first = re.sub(r"[^a-z]", "", words_[0].lower())
    starts_with_action = first in ACTION_VERBS or first in GERUND_PAST
    # "Languages: Python, SQL, R" / "BI & Analytics: Tableau, Power BI, ..." style label lists
    if _LABEL_LIST_RE.match(t) and len(items) >= 3:
        return False
    # profile / objective lines
    if not starts_with_action and _PROFILE_RE.search(t):
        return False
    # bare comma lists: many short items, no action verb
    if len(items) >= 4 and not starts_with_action and sum(len(p.split()) for p in items) / len(items) <= 3.5:
        return False
    # degree / institution lines
    if DEGREE_RE.search(t) and not starts_with_action and len(words_) <= 20:
        return False
    # job-header lines: "Software Engineering Intern | Acme Cloud (June 2025 - Aug 2025)"
    if not starts_with_action and (YEAR_RE.search(t) or _MONTH_RE.search(t)) and (ROLE_RE.search(t) or "|" in t) and len(words_) <= 16:
        return False
    # "Staff Nurse, Riverton General Hospital, 2019 - 2025" (dates may already be redacted)
    if not starts_with_action and ROLE_RE.search(t) and ("," in t or "|" in t) and len(words_) <= 10 and not re.search(r"\b(with|for|and)\b.*\b(years?|experience)\b", t, re.I):
        return False
    return True
