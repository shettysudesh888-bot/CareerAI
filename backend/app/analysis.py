"""Orchestrates one analysis: prediction, evidence, skills, quality, roadmap, comparison and job links."""
from __future__ import annotations

import time

import numpy as np

from . import embeddings
from .index import get_index
from .prediction import get_predictor
from .evidence import TASK_CLOSE_MIN, TASK_EVIDENCE_MIN, evidence_rules, is_activity_statement
from .quality import assess
from .roadmap import build_jobs, build_roadmap
from .skills import SkillMatcher
from .textutil import redact_contact, sentences

STRENGTH = {"strong": 0.45, "moderate": 0.33}   # MiniLM cosine between resume and occupation vector (heuristic)
_matcher = None


def get_matcher() -> SkillMatcher:
    global _matcher
    idx = get_index()
    if _matcher is None or _matcher.software_vocab is not idx.software_vocab:
        _matcher = SkillMatcher(idx.software_vocab, idx.element_ids, idx.element_emb, idx.content_model)
    return _matcher


def strength_label(semantic: float | None) -> str:
    if semantic is None:
        return "unknown"
    return "strong" if semantic >= STRENGTH["strong"] else "moderate" if semantic >= STRENGTH["moderate"] else "weak"


def task_evidence(idx, occ: dict, sents: list[str], sent_emb: np.ndarray, k: int = 4) -> list[dict]:
    a, b = occ.get("task_offsets", [0, 0])
    if b <= a or not len(sents):
        return []
    sims = sent_emb @ idx.task_emb[a:b].T
    best_task = sims.argmax(axis=1)
    best_sim = sims.max(axis=1)
    usable = np.array([is_activity_statement(s) for s in sents], dtype=bool)
    out, used = [], set()
    for i in np.argsort(-best_sim):
        if not usable[i]:
            continue
        if best_sim[i] < TASK_EVIDENCE_MIN or len(out) >= k:
            break
        t = int(best_task[i])
        if t in used:
            continue
        used.add(t)
        out.append({"resume_text": sents[int(i)], "onet_task": occ["tasks"][t]["text"], "similarity": round(float(best_sim[i]), 3),
                    "strength": "close" if best_sim[i] >= TASK_CLOSE_MIN else "related"})
    return out


def run_analysis(text: str, preferences: dict | None = None) -> dict:
    t0 = time.time()
    prefs = preferences or {}
    idx = get_index()
    predictor = get_predictor()
    matcher = get_matcher()
    clean = redact_contact(text)
    extracted = matcher.extract(clean)
    ranked = predictor.rank(clean, 3, prefs)
    sents = sentences(clean)
    sent_emb = embeddings.encode(sents) if sents else np.zeros((0, 384), np.float32)
    # Short explicitly listed skills are evidence units too, not just long sentences.
    skill_sents = list(dict.fromkeys(sents + [it['name'] for it in extracted['listed']]))
    skill_emb = embeddings.encode(skill_sents) if skill_sents != sents else sent_emb
    hybrid_scores = None
    if predictor.name != "hybrid-minilm-tfidf":     # for other predictors, report semantic similarity for transparency
        from .prediction.hybrid import HybridRetrievalPredictor
        hybrid_scores = HybridRetrievalPredictor().raw_scores(clean)

    careers = []
    for rc in ranked:
        occ = idx.by_code.get(rc.code)
        if occ is None:
            continue
        sem = rc.scores.get("semantic")
        if sem is None and hybrid_scores is not None:
            sem = float(hybrid_scores["semantic"][idx.pos[rc.code]])
        reqs = matcher.requirements(occ, extracted, skill_sents, skill_emb)
        jz = idx.job_zones.get(occ["job_zone"]) if occ.get("job_zone") else None
        careers.append({
            "rank": rc.rank, "code": occ["code"], "title": occ["title"], "description": occ["description"],
            "onet_url": f"https://www.onetonline.org/link/summary/{occ['code']}",
            "scores": {k: round(v, 4) for k, v in rc.scores.items()}, "primary_score": round(rc.primary_score, 4),
            "semantic_similarity": round(sem, 4) if sem is not None else None, "strength": strength_label(sem),
            "evidence": {"task_matches": task_evidence(idx, occ, sents, sent_emb),
                         "shared_terms": rc.details.get("shared_terms", []),
                         "skills_evidenced": [r["name"] for r in reqs["items"] if r["status"] == "evidenced"][:10]},
            "details": {k: v for k, v in rc.details.items() if k != "shared_terms"},
            "job_zone": jz, "job_zone_number": occ.get("job_zone"), "data_availability": occ["data_availability"],
            "requirements": reqs,
            "roadmap": build_roadmap(occ, reqs, jz, prefs.get("experience_stage")),
            "jobs": build_jobs(occ, prefs.get("location", ""), prefs.get("country", "us")),
            "sample_job_titles": occ["job_titles"][:8],
            "top_tasks": [t["text"] for t in occ["tasks"][:6]],
        })
    if not careers:
        raise RuntimeError("the predictor returned no occupations present in the O*NET catalog")

    top = careers[0]
    gap = (careers[0]["primary_score"] - careers[1]["primary_score"]) if len(careers) > 1 else None
    if top["strength"] == "weak":
        mq = {"level": "weak", "message": "None of the O*NET occupations is closely similar to this resume. Treat these results as exploratory: "
                                          "add more detail about your work, study and projects, or check that the right text was analysed."}
    elif gap is not None and gap < 0.15:
        mq = {"level": "close", "message": "The top recommendations have very similar scores. The order between them is not meaningful; consider all of them."}
    else:
        mq = {"level": top["strength"], "message": f"The top recommendation is a {top['strength']} match by CareerAI's similarity heuristic."}

    listed = extracted["listed"]
    listed_lines = {it["line"] for it in listed}
    in_context = sum(1 for s in extracted["onet_software"] if s["line"] not in listed_lines)
    quality = assess(text, len(extracted["onet_software"]), len(listed), in_context)

    resume_skills = []
    seen = set()
    for s in extracted["onet_software"]:
        resume_skills.append({"name": s["name"], "source": "O*NET vocabulary match", "evidence": s["line"], "in_context": s["line"] not in listed_lines})
        seen.add(s["name"].lower())
    for it in listed:
        if it["name"].lower() in seen or any(n.lower() in seen for n in it.get("onet_names", [])):
            continue
        resume_skills.append({"name": it["name"], "source": "Listed in your skills section", "evidence": it["line"], "in_context": False,
                              "onet_names": it.get("onet_names", [])})

    def _nm(r):  # O*NET uses some names for both a skill and a knowledge area (e.g. Mathematics)
        return r["name"] + (" (knowledge)" if r["category"] == "knowledge" else "")

    comparison = [{"rank": c["rank"], "code": c["code"], "title": c["title"], "primary_score": c["primary_score"], "scores": c["scores"],
                   "semantic_similarity": c["semantic_similarity"], "strength": c["strength"],
                   "requirements_listed": c["requirements"]["listed"], "requirements_evidenced": c["requirements"]["evidenced"],
                   "coverage": c["requirements"]["coverage"], "by_category": c["requirements"]["by_category"],
                   "evidenced": [_nm(r) for r in c["requirements"]["items"] if r["status"] == "evidenced"][:8],
                   "not_found": [_nm(r) for r in c["requirements"]["items"] if r["status"] == "not_found"][:8],
                   "not_confirmed": [_nm(r) for r in c["requirements"]["items"] if r["status"] == "not_confirmed"][:8],
                   "job_zone": c["job_zone_number"], "job_zone_name": (c["job_zone"] or {}).get("name"),
                   "preparation": (c["job_zone"] or {}).get("education"), "task_evidence_count": len(c["evidence"]["task_matches"])}
                  for c in careers]

    improvements = []
    for d in sorted(quality["dimensions"], key=lambda d: d["score"] / d["max"]):
        for s in d["suggestions"][:1]:
            improvements.append({"text": s, "area": d["name"], "basis": "resume heuristic"})
    for r in [r for r in top["requirements"]["items"] if r["status"] == "not_found" and (r.get("in_demand") or r.get("hot"))][:2]:
        improvements.append({"text": f"If you have used {r['name']}, say so in the experience or project where you used it. "
                                     f"O*NET lists it for {top['title']}.", "area": "Career evidence", "basis": "O*NET requirement"})

    domain_prediction = {"status": "disabled"}
    if idx.kind != "test_fixture":
        from . import config
        if config._bool("CAREERAI_ENABLE_DOMAIN", True):
            try:
                from .domain import predict_domains
                domain_prediction = {"status": "ok", **predict_domains(clean)}
            except Exception:
                import logging
                logging.getLogger(__name__).exception("Domain prediction unavailable")
                domain_prediction = {"status": "unavailable"}

    return {
        "career_domains": domain_prediction,
        "predictor": predictor.describe(), "catalog": idx.describe(), "careers": careers, "match_quality": mq,
        "comparison": comparison, "resume_skills": resume_skills, "quality": quality, "improvements": improvements[:6],
        "preferences": prefs,
        "evidence_rules": {**evidence_rules(), "strength": dict(STRENGTH)},
        "notices": {
            "similarity": "Scores are similarity measures between your resume text and O*NET occupation information. They are not probabilities, "
                          "confidence levels or accuracy estimates, and they do not predict hiring outcomes.",
            "skills": "'Not found in resume' means the resume does not name the tool or software. 'Not confirmed' means CareerAI could not "
                      "confirm an abstract skill or knowledge area from your wording. Neither means you lack it.",
            "data": idx.describe()["license"],
            "fixture": idx.kind == "test_fixture",
        },
        "timing_ms": round(1000 * (time.time() - t0)),
    }


def build_target_career(text: str, code: str, preferences: dict | None = None) -> dict:
    """Analyse an explicitly selected occupation without changing ML recommendations."""
    prefs = preferences or {}
    idx = get_index()
    occ = idx.by_code.get(code)
    if not occ:
        raise ValueError(f"Unknown O*NET occupation: {code}")
    clean = redact_contact(text)
    matcher = get_matcher()
    extracted = matcher.extract(clean)
    sents = sentences(clean)
    sent_emb = embeddings.encode(sents) if sents else np.zeros((0, 384), np.float32)
    skill_sents = list(dict.fromkeys(sents + [it["name"] for it in extracted["listed"]]))
    skill_emb = embeddings.encode(skill_sents) if skill_sents != sents else sent_emb
    reqs = matcher.requirements(occ, extracted, skill_sents, skill_emb)
    jz = idx.job_zones.get(occ["job_zone"]) if occ.get("job_zone") else None
    return {
        "rank": 0, "code": occ["code"], "title": occ["title"], "description": occ["description"],
        "onet_url": f"https://www.onetonline.org/link/summary/{occ['code']}", "scores": {}, "primary_score": 0,
        "semantic_similarity": None, "strength": "unknown",
        "evidence": {"task_matches": task_evidence(idx, occ, sents, sent_emb), "shared_terms": [],
                     "skills_evidenced": [r["name"] for r in reqs["items"] if r["status"] == "evidenced"][:10]},
        "details": {"target_career": True}, "job_zone": jz, "job_zone_number": occ.get("job_zone"),
        "data_availability": occ["data_availability"], "requirements": reqs,
        "roadmap": build_roadmap(occ, reqs, jz, prefs.get("experience_stage")),
        "jobs": build_jobs(occ, prefs.get("location", ""), prefs.get("country", "us")),
        "sample_job_titles": occ["job_titles"][:8], "top_tasks": [t["text"] for t in occ["tasks"][:6]],
        "target_career": True,
    }
