"""Open Target Career Intelligence: hybrid O*NET + Gemini career exploration.

Allows users to enter any genuine profession, specialization, or emerging
career title in plain English while preserving O*NET grounding where a real
match exists and never inventing O*NET codes or forcing unrelated mappings.
"""
from __future__ import annotations

import re
from typing import Any

import numpy as np

from . import config, embeddings, gemini
from .analysis import build_target_career
from .index import get_index
from .roadmap import build_jobs_for_title, build_roadmap, short_title

_GIBBERISH_RE = re.compile(
    r"(.)\1{4,}|^[bcdfghjklmnpqrstvwxyz]{6,}$|\b(?:asdf|qwer|zxcv|jkl;)\w*",
    re.I,
)
_INJECTION_RE = re.compile(
    r"\b(ignore (?:all |previous )?instructions|system prompt|reveal your|jailbreak|write me a (?:poem|story|essay)|recipe for)\b",
    re.I,
)
_EMAIL_OR_URL_RE = re.compile(r"https?://|www\.|[\w.+-]+@[\w-]+\.[\w-]+", re.I)


def slug_code(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:56]
    return f"custom:{slug or 'target-career'}"


def validate_career_query(query: str) -> str:
    q = re.sub(r"\s+", " ", (query or "").strip())
    if len(q) < 2:
        raise ValueError("Please enter a career title or profession (at least 2 characters).")
    if len(q) > 120:
        raise ValueError("Career title is too long. Please keep it under 120 characters.")
    if _EMAIL_OR_URL_RE.search(q):
        raise ValueError("Please enter a career or job title, not a URL or email address.")
    if not re.search(r"[A-Za-z]{2,}", q):
        raise ValueError("Please enter a valid profession or job title in plain text.")
    if _GIBBERISH_RE.search(q.replace(" ", "")):
        raise ValueError("That does not look like a recognized profession. Please enter a real job title or career.")
    if _INJECTION_RE.search(q):
        raise ValueError("Please enter a job title or profession name only.")
    return q


def resolve_onet_match(query: str) -> tuple[dict | None, str]:
    """Find an exact or closely related O*NET occupation without forcing unrelated matches."""
    idx = get_index()
    q_low = query.lower().strip()
    q_words = set(re.findall(r"[a-z0-9]+", q_low))

    # 1. Exact O*NET title, short title, or exact listed sample job title
    for occ in idx.occupations:
        title_low = occ["title"].lower()
        short_low = short_title(occ["title"]).lower()
        if q_low in (title_low, short_low, occ["code"].lower()):
            return occ, "exact_onet"
        if any(q_low == jt.lower() for jt in occ.get("job_titles", [])):
            return occ, "exact_onet"

    # 2. Semantic similarity check via MiniLM
    if idx.occ_emb is not None and len(idx.occupations):
        q_emb = embeddings.encode([query])[0]
        sims = idx.occ_emb @ q_emb
        best_i = int(np.argmax(sims))
        best_sim = float(sims[best_i])
        cand = idx.occupations[best_i]
        cand_words = set(re.findall(r"[a-z0-9]+", cand["title"].lower()))
        overlap = len(q_words & cand_words) / max(1, len(q_words))
        if best_sim >= 0.78 and overlap >= 0.5:
            return cand, "exact_onet"
        if best_sim >= 0.58:
            return cand, "related_onet"

    return None, "custom_ai"


def _redacted_candidate_summary(analysis: dict) -> dict[str, Any]:
    stage = (analysis.get("preferences") or {}).get("experience_stage") or "unspecified"
    return {
        "career_stage": stage,
        "resume_skills": [s["name"] for s in analysis.get("resume_skills", [])[:25]],
        "sections_detected": (analysis.get("validation") or {}).get("stats", {}).get("sections", []),
        "quality_improvements": [i["text"] for i in analysis.get("improvements", [])[:3]],
        "top_recommended_careers": [
            {"title": c["title"], "evidenced": c["evidence"].get("skills_evidenced", [])[:8]}
            for c in analysis.get("careers", [])[:3]
        ],
    }


def _empty_requirements(note: str) -> dict[str, Any]:
    return {
        "items": [],
        "listed": 0,
        "evidenced": 0,
        "coverage": None,
        "by_category": {},
        "data_note": note,
    }


def build_open_target_career(
    session_text: str,
    analysis: dict,
    query: str,
    preferences: dict | None = None,
    *,
    code: str | None = None,
    clarification: str = "",
    consent_external: bool = False,
) -> dict[str, Any]:
    """Resolve and analyze any target career using O*NET + optional Gemini intelligence."""
    prefs = preferences or analysis.get("preferences") or {}
    loc = prefs.get("location", "")
    country = prefs.get("country", "us")
    stage = prefs.get("experience_stage") or None

    # If an explicit O*NET code was chosen from autocomplete
    if code:
        base = build_target_career(session_text, code, prefs)
        base["match_type"] = "exact_onet"
        base["source_label"] = f"Exact O*NET match ({base['code']})"
        base["related_onet"] = None
        base["custom_analysis"] = None
        if consent_external and config.llm_configured():
            try:
                summary = _redacted_candidate_summary(analysis)
                ai = gemini.analyze_target_career(
                    summary,
                    base["title"],
                    onet_candidate={"code": base["code"], "title": base["title"], "description": base["description"][:300]},
                )
                if ai.get("status") == "ok":
                    base["custom_analysis"] = ai
                    base["source_label"] = f"O*NET ({base['code']}) + Gemini guidance"
            except gemini.GeminiError as e:
                base["ai_notice"] = str(e)
        return {"status": "ok", "career": base}

    clean_query = validate_career_query(query)
    occ, match_type = resolve_onet_match(clarification or clean_query)

    # Try Gemini intelligence when configured and consented
    if consent_external and config.llm_configured():
        summary = _redacted_candidate_summary(analysis)
        onet_ref = (
            {"code": occ["code"], "title": occ["title"], "description": occ["description"][:300], "match_kind": match_type}
            if occ
            else None
        )
        try:
            ai = gemini.analyze_target_career(
                summary,
                clean_query,
                clarification=clarification,
                onet_candidate=onet_ref,
            )
        except gemini.GeminiError as e:
            return _fallback_without_ai(session_text, clean_query, occ, match_type, prefs, ai_notice=str(e))

        if ai["status"] == "invalid":
            raise ValueError(ai["reason"])
        if ai["status"] == "needs_clarification":
            return {
                "status": "needs_clarification",
                "clarification_prompt": ai["clarification_prompt"],
                "clarification_options": ai["clarification_options"],
            }

        # Valid AI analysis ("ok")
        norm_title = ai["normalized_title"]
        if match_type == "exact_onet" and occ is not None:
            career = build_target_career(session_text, occ["code"], prefs)
            career["match_type"] = "exact_onet"
            career["source_label"] = f"O*NET ({occ['code']}) + Gemini guidance"
            career["related_onet"] = None
            career["custom_analysis"] = ai
            career["ai_notice"] = None
        else:
            custom_code = slug_code(norm_title)
            related_ref = (
                {
                    "code": occ["code"],
                    "title": occ["title"],
                    "onet_url": f"https://www.onetonline.org/link/summary/{occ['code']}",
                }
                if (occ is not None and match_type == "related_onet")
                else None
            )
            custom_occ = {
                "code": custom_code,
                "title": norm_title,
                "description": ai["overview"],
                "tasks": [{"text": r} for r in ai["responsibilities"]],
                "custom_career": True,
            }
            empty_reqs = _empty_requirements(
                "This custom or emerging role does not have an exact O*NET occupation code. "
                "Skills below are grounded in your resume and AI-generated role guidance."
            )
            rm_summary = {
                "target_career": {
                    "code": custom_code,
                    "title": norm_title,
                    "description": ai["overview"],
                    "onet_url": None,
                    "related_onet": related_ref,
                    "evidenced_skills": ai["evidenced_skills"],
                    "transferable_skills": ai["transferable_skills"],
                    "skills_to_develop": ai["skills_to_develop"],
                    "typical_tools": ai["typical_tools"],
                    "top_tasks": ai["responsibilities"],
                },
                "candidate_profile": summary,
            }
            try:
                rm = gemini.roadmap(rm_summary, custom_occ, stage=stage)
            except gemini.GeminiError:
                rm = build_roadmap(custom_occ, empty_reqs, None, stage, improvements=analysis.get("improvements"))

            career = {
                "rank": 0,
                "code": custom_code,
                "title": norm_title,
                "description": ai["overview"],
                "onet_url": None,
                "scores": {},
                "primary_score": 0,
                "semantic_similarity": None,
                "strength": "unknown",
                "evidence": {
                    "task_matches": [],
                    "shared_terms": [],
                    "skills_evidenced": ai["evidenced_skills"][:10],
                },
                "details": {"target_career": True, "custom_career": True},
                "job_zone": None,
                "job_zone_number": None,
                "data_availability": {"custom_ai": True, "onet": False},
                "requirements": empty_reqs,
                "roadmap": rm,
                "jobs": build_jobs_for_title(norm_title, ai["sample_job_titles"], loc, country),
                "sample_job_titles": ai["sample_job_titles"],
                "top_tasks": ai["responsibilities"],
                "target_career": True,
                "match_type": "related_onet" if related_ref else "custom_ai",
                "source_label": (
                    f"AI-guided · related O*NET {related_ref['code']}" if related_ref else "AI-guided custom career"
                ),
                "related_onet": related_ref,
                "custom_analysis": ai,
                "ai_notice": None,
            }
        return {"status": "ok", "career": career}

    # Fallback when Gemini is unavailable or consent was not given
    why = (
        "Consent is required to generate AI-personalized guidance for custom careers."
        if config.llm_configured()
        else "Gemini is not configured on this server."
    )
    return _fallback_without_ai(session_text, clean_query, occ, match_type, prefs, ai_notice=why)


def _fallback_without_ai(
    session_text: str,
    clean_query: str,
    occ: dict | None,
    match_type: str,
    prefs: dict,
    *,
    ai_notice: str,
) -> dict[str, Any]:
    loc = prefs.get("location", "")
    country = prefs.get("country", "us")
    stage = prefs.get("experience_stage") or None

    if occ is not None and match_type in ("exact_onet", "related_onet"):
        career = build_target_career(session_text, occ["code"], prefs)
        career["match_type"] = match_type
        career["source_label"] = (
            f"Exact O*NET match ({occ['code']})"
            if match_type == "exact_onet"
            else f"Related O*NET reference ({occ['code']})"
        )
        career["related_onet"] = (
            {"code": occ["code"], "title": occ["title"], "onet_url": career["onet_url"]}
            if match_type == "related_onet"
            else None
        )
        career["custom_analysis"] = None
        career["ai_notice"] = f"{ai_notice} Showing O*NET occupation data instead."
        if match_type == "related_onet":
            # Keep user's entered title for job links
            career["jobs"] = build_jobs_for_title(clean_query, career["sample_job_titles"], loc, country)
        return {"status": "ok", "career": career}

    custom_code = slug_code(clean_query)
    custom_occ = {"code": custom_code, "title": clean_query, "description": "", "tasks": [], "custom_career": True}
    empty_reqs = _empty_requirements(
        f"'{clean_query}' has no exact O*NET match, and personalized AI analysis is currently unavailable ({ai_notice}). "
        "Job-search links remain available below."
    )
    career = {
        "rank": 0,
        "code": custom_code,
        "title": clean_query,
        "description": f"Custom target career: {clean_query}. Personalized AI analysis is temporarily unavailable ({ai_notice}).",
        "onet_url": None,
        "scores": {},
        "primary_score": 0,
        "semantic_similarity": None,
        "strength": "unknown",
        "evidence": {"task_matches": [], "shared_terms": [], "skills_evidenced": []},
        "details": {"target_career": True, "custom_career": True},
        "job_zone": None,
        "job_zone_number": None,
        "data_availability": {"custom_ai": False, "onet": False},
        "requirements": empty_reqs,
        "roadmap": build_roadmap(custom_occ, empty_reqs, None, stage),
        "jobs": build_jobs_for_title(clean_query, [], loc, country),
        "sample_job_titles": [clean_query],
        "top_tasks": [],
        "target_career": True,
        "match_type": "unmatched_no_ai",
        "source_label": "Custom career · AI analysis unavailable",
        "related_onet": None,
        "custom_analysis": None,
        "ai_notice": ai_notice,
    }
    return {"status": "ok", "career": career}
