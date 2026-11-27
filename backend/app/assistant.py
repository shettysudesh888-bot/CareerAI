"""Career assistant.

Guided mode (default): a rule-based assistant. It matches the question to a topic with keyword rules and
answers ONLY from the stored analysis (scores, evidence, O*NET requirements, roadmap, quality checks).
It is not a generative AI model and says so.

External mode (optional): an OpenAI-compatible chat-completions endpoint configured on the server
(.env). The API key never leaves the server. It is used only when the server is configured AND the user
ticks the consent box for that message. What is sent: the question plus a compact analysis summary
(career titles and codes, scores, skill statuses, quality findings). The resume text and contact
details are not sent.
"""
from __future__ import annotations

import json
import re

from . import config
from . import gemini

GUIDED_NOTICE = "Guided assistant: rule-based answers built from your analysis data. It is not a generative AI model."
TOPICS = [
    ("privacy", r"\b(privacy|private|store|stored|save|saved|delete|data retention|who can see|secure)\b"),
    ("scores", r"\b(score|similarity|probabilit|percent|accura|confiden|reliab|how sure|trust|z-?score)\w*"),
    ("compare", r"\b(compar|differen|versus|vs\.?|which (one|career) (is )?better|between)\w*"),
    ("skills", r"\b(skill|gap|missing|lack|requirement|need to know|tools?|software|knowledge)\w*"),
    ("roadmap", r"\b(roadmap|learn|study|course|next step|plan|prepare|project idea|milestone|improve my chances)\w*"),
    ("resume", r"\b(resume|cv|quality|wording|rewrite|improve|ats|format|bullet)\w*"),
    ("jobs", r"\b(job|jobs|vacanc|apply|linkedin|indeed|hiring|openings?|salary|salaries|pay)\w*"),
    ("source", r"\b(o\*?net|source|data from|where does|methodolog|how does (it|this) work|model|minilm|tf-?idf)\w*"),
    ("why", r"\b(why|explain|reason|match|recommend|top|fit|suit)\w*"),
    ("help", r"\b(help|hi|hello|hey|what can you do)\b"),
]
FOLLOW_UPS = ["Why is my top career recommended?", "Which skills are not shown in my resume?", "What should I learn first?",
              "How do the three careers compare?", "How can I improve my resume?", "What do the scores mean?"]


def detect_topic(message: str) -> str:
    m = message.lower()
    for name, rx in TOPICS:
        if re.search(rx, m):
            return name
    return "unknown"


def _career(analysis: dict, message: str, code: str | None, target_careers: dict | None = None) -> dict:
    pool = list(analysis["careers"])
    if target_careers:
        for tc in target_careers.values():
            if all(c["code"] != tc["code"] for c in pool):
                pool.append(tc)
    low = message.lower()
    if code:
        for c in pool:
            if c["code"] == code:
                return c
    for c in pool:
        short = re.sub(r",.*$", "", c["title"]).lower()
        if c["code"] in message or short in low or short.rstrip("s") in low:
            return c
    return analysis["careers"][0]


def _fmt_score(c: dict) -> str:
    s = c["scores"]
    parts = [f"combined {c['primary_score']:.2f}"]
    if "semantic" in s:
        parts.append(f"semantic {s['semantic']:.3f}")
    if "lexical" in s:
        parts.append(f"lexical {s['lexical']:.3f}")
    return ", ".join(parts)


def guided_answer(analysis: dict, message: str, career_code: str | None = None, *, target_careers: dict | None = None) -> dict:
    topic = detect_topic(message)
    c = _career(analysis, message, career_code, target_careers=target_careers)
    is_custom = bool(c.get("details", {}).get("custom_career"))
    src = [f"Target career: {c['title']}" if is_custom else f"O*NET {analysis['catalog']['onet_version']} ({c['code']})", "CareerAI analysis of your resume"]
    L: list[str] = []
    if topic == "why" and not c.get("rank") and re.search(r"\btop\b|\brecommended\b", message.lower()):
        # "Why is my top career recommended?" asked while a target career is in view: answer for the top match.
        c = analysis["careers"][0]
        src[0] = f"O*NET {analysis['catalog']['onet_version']} ({c['code']})"
    if topic == "why":
        if c.get("rank"):
            L.append(f"{c['title']} ({c['code']}) is ranked #{c['rank']} of the top 3, with {_fmt_score(c)} ({c['strength']} match by CareerAI's heuristic).")
        else:
            L.append(f"{c['title']} is a target career you added. Target careers are not ranked; this shows how your resume lines up with it.")
        tm = c["evidence"]["task_matches"]
        if tm:
            L.append("Resume statements that are most similar to this occupation's O*NET tasks:")
            for e in tm[:3]:
                L.append(f"• \"{e['resume_text']}\" ↔ O*NET task: \"{e['onet_task']}\" (similarity {e['similarity']:.2f})")
        if c["evidence"]["shared_terms"]:
            L.append("Words shared with the O*NET description: " + ", ".join(c["evidence"]["shared_terms"][:8]) + ".")
        if c["evidence"]["skills_evidenced"]:
            L.append("O*NET-listed items your resume shows: " + ", ".join(c["evidence"]["skills_evidenced"][:6]) + ".")
        L.append(analysis["match_quality"]["message"])
    elif topic == "scores":
        L.append(analysis["predictor"]["score_semantics"])
        L.append(f"For {c['title']}: {_fmt_score(c)}. The semantic value is a cosine similarity between MiniLM embeddings (roughly -1 to 1); "
                 "the lexical value is a TF-IDF cosine (0 to 1); the combined value is in standard deviations above the average occupation.")
        L.append("CareerAI has not been evaluated against real hiring outcomes, so no accuracy figure applies to these results.")
    elif topic == "skills":
        r = c["requirements"]
        ca = c.get("custom_analysis") or {}
        if not r["listed"] and ca:
            L.append(f"For your custom target career {c['title']} ({c.get('source_label', 'AI-guided')}):")
            if ca.get("evidenced_skills"):
                L.append("Shown in your resume: " + ", ".join(ca["evidenced_skills"][:10]) + ".")
            if ca.get("transferable_skills"):
                L.append("Transferable strengths: " + ", ".join(ca["transferable_skills"][:8]) + ".")
            if ca.get("skills_to_develop"):
                L.append("Skills to develop or demonstrate: " + ", ".join(ca["skills_to_develop"][:10]) + ".")
            L.append("Not mentioned in your resume does not mean you lack a skill.")
        elif not r["listed"]:
            L.append(r["data_note"])
        else:
            ev = [x["name"] for x in r["items"] if x["status"] == "evidenced"]
            nf = [x for x in r["items"] if x["status"] == "not_found"]
            nc = [x for x in r["items"] if x["status"] == "not_confirmed"]
            L.append(f"For {c['title']}, CareerAI checked {r['listed']} O*NET items; your resume shows {len(ev)}.")
            if ev:
                L.append("Shown in your resume: " + ", ".join(ev[:10]) + ".")
            if nf:
                L.append("Tools not found in your resume: " + ", ".join(x["name"] for x in nf[:10]) + ".")
            if nc:
                L.append("Skills and knowledge CareerAI could not confirm from your wording: " + ", ".join(x["name"] for x in nc[:10]) + ".")
            L.append(analysis["notices"]["skills"])
    elif topic == "roadmap":
        rm = c["roadmap"]
        L.append(f"Career roadmap for {c['title']} ({rm.get('mode_label', 'Standard O*NET-based roadmap')}):")
        if rm.get("objective"):
            L.append(f"Objective: {rm['objective']}")
        if rm.get("estimated_duration") or rm.get("weekly_effort"):
            L.append(f"Estimated pace: {rm.get('estimated_duration', '')} · {rm.get('weekly_effort', '')}".strip(" ·"))
        for p in rm.get("phases", [])[:5]:
            topics = ", ".join(t["title"] for t in p.get("topics", [])[:3])
            L.append(f"• Phase {p['phase_number']}: {p['title']} ({p.get('estimated_effort', '')}) — {p['objective']}" + (f" [Topics: {topics}]" if topics else ""))
        if rm.get("phases") and rm["phases"][0].get("practical_exercises"):
            ex = rm["phases"][0]["practical_exercises"][0]
            L.append(f"First practical exercise: {ex['title']} — {ex['description']}")
        if rm.get("data_note"):
            L.append(rm["data_note"])
    elif topic == "compare":
        L.append("Comparison of your top 3 (similarity is not a probability):")
        for r in analysis["comparison"]:
            cov = f"{r['requirements_evidenced']}/{r['requirements_listed']} O*NET items shown" if r["requirements_listed"] else "no O*NET skill data"
            jz = f", Job Zone {r['job_zone']}" if r["job_zone"] else ""
            L.append(f"#{r['rank']} {r['title']}: combined {r['primary_score']:.2f}, {r['strength']} match, {cov}{jz}.")
        src = [f"O*NET {analysis['catalog']['onet_version']}", "CareerAI analysis of your resume"]
    elif topic == "resume":
        q = analysis["quality"]
        L.append(f"Resume assessment: {q['score']}/100 ({q['label']}). This is an internal heuristic, not an ATS score or hiring probability.")
        for d in sorted(q["dimensions"], key=lambda d: d["score"] / d["max"])[:3]:
            if d["suggestions"]:
                L.append(f"• {d['name']} ({d['score']}/{d['max']}): {d['suggestions'][0]}")
        if q["rewrites"]:
            w = q["rewrites"][0]
            L.append(f"Wording example: \"{w['original']}\" → \"{w['suggestion']}\"")
        src = ["CareerAI resume checks"]
    elif topic == "jobs":
        j = c["jobs"]
        L.append(f"Search links for {c['title']} (these open LinkedIn and Indeed searches; they are not verified vacancies):")
        for s in j["searches"][:3]:
            L.append(f"• {s['keyword']}: LinkedIn {s['linkedin']} | Indeed {s['indeed']}")
        if re.search(r"salar|pay", message.lower()):
            L.append("CareerAI does not include wage data, so it cannot answer salary questions.")
        src = ["LinkedIn and Indeed search URLs built by CareerAI", f"O*NET job titles ({c['code']})"]
    elif topic == "source":
        cat = analysis["catalog"]
        L.append(f"Occupation data: O*NET {cat['onet_version']} ({cat['occupations']} occupations). {cat['license']}")
        L.append("Ranking uses the pretrained sentence-transformers/all-MiniLM-L6-v2 model for semantic similarity and TF-IDF for word overlap. "
                 "A separate ResumeAtlas MiniLM was trained on resume categories and contributes a small domain prior; it does not replace the ranking model or train on your personal resume.")
        src = ["O*NET Resource Center", "CareerAI methodology"]
    elif topic == "privacy":
        L.append("Your resume is kept only in this server's memory for the current session (it expires after "
                 f"{config.SESSION_TTL_MINUTES} minutes of inactivity) and is never written to disk. 'Start over' deletes it immediately.")
        L.append("Nothing is sent to external services unless an administrator configured an external AI provider and you explicitly opt in for a message.")
        src = ["CareerAI privacy design"]
    elif topic == "help":
        L.append("I can explain your results using your analysis data: why a career was recommended, what the scores mean, "
                 "which O*NET skills your resume shows, a learning roadmap, a comparison of the three careers, resume improvements and job-search links.")
        src = []
    else:
        L.append("I could not match that question to a topic I can answer from your analysis. I answer questions about your recommended careers, "
                 "scores, skills, roadmap, comparison, resume quality, job searches, data sources and privacy.")
        src = []
    return {"mode": "guided", "answer": "\n".join(L), "intent": topic, "sources": src,
            "suggestions": [f for f in FOLLOW_UPS][:4], "notice": GUIDED_NOTICE}


def analysis_summary(analysis: dict, career_code: str | None, *, target_careers: dict | None = None) -> dict:
    """Compact, resume-text-free summary used as context for an external model."""
    out = {
        "careers": [{"rank": c["rank"], "code": c["code"], "title": c["title"], "scores": c["scores"], "strength": c["strength"],
                     "evidenced": [r["name"] for r in c["requirements"]["items"] if r["status"] == "evidenced"][:12],
                     "not_found_in_resume": [r["name"] for r in c["requirements"]["items"] if r["status"] == "not_found"][:12],
                     "not_confirmed_from_wording": [r["name"] for r in c["requirements"]["items"] if r["status"] == "not_confirmed"][:12],
                     "job_zone": c["job_zone_number"], "top_tasks": c["top_tasks"][:4]} for c in analysis["careers"]],
        "selected_career": career_code, "match_quality": analysis["match_quality"],
        "resume_quality": {"score": analysis["quality"]["score"], "label": analysis["quality"]["label"],
                           "findings": {d["name"]: d["findings"] for d in analysis["quality"]["dimensions"]}},
        "score_semantics": analysis["predictor"]["score_semantics"],
    }
    if target_careers and career_code and career_code in target_careers:
        tc = target_careers[career_code]
        ca = tc.get("custom_analysis") or {}
        out["selected_target_career"] = {
            "code": tc["code"],
            "title": tc["title"],
            "match_type": tc.get("match_type"),
            "overview": tc.get("description", "")[:350],
            "evidenced_skills": ca.get("evidenced_skills") or tc["evidence"].get("skills_evidenced", []),
            "skills_to_develop": ca.get("skills_to_develop", []),
            "responsibilities": tc.get("top_tasks", [])[:5],
        }
    return out


SYSTEM_PROMPT = ("You are CareerAI's assistant. Answer using ONLY the analysis summary provided. Scores are similarity measures, not probabilities. "
                 "'not_found_in_resume' means the resume does not show an item, not that the person lacks it. Never invent qualifications, "
                 "achievements, salaries or job vacancies. If the summary does not contain the answer, say so. Be concise.")


def external_answer(analysis: dict, message: str, career_code: str | None, transport=None, *, target_careers: dict | None = None) -> dict:
    summary = analysis_summary(analysis, career_code, target_careers=target_careers)
    if gemini.configured():
        text = gemini.answer(summary, message, transport=transport)
        return {"mode": "external", "answer": text, "intent": "external", "sources": [f"Gemini ({config.GEMINI_MODEL})", "CareerAI analysis summary"],
                "suggestions": FOLLOW_UPS[:3], "notice": "AI-generated by Gemini from a redacted analysis summary, not your resume text. Check important statements against O*NET and your records."}
    import httpx
    payload = {"model": config.LLM_MODEL, "temperature": 0.2, "max_tokens": 600,
               "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": "Analysis summary (JSON):\n" + json.dumps(summary) +
                             "\n\nQuestion: " + message}]}
    with httpx.Client(timeout=config.LLM_TIMEOUT_SECONDS, transport=transport) as client:
        r = client.post(f"{config.LLM_BASE_URL}/chat/completions", json=payload,
                        headers={"Authorization": f"Bearer {config.LLM_API_KEY}", "Content-Type": "application/json"})
        r.raise_for_status()
        data = r.json()
    text = data["choices"][0]["message"]["content"].strip()
    name = config.LLM_PROVIDER_NAME or "external provider"
    return {"mode": "external", "answer": text, "intent": "external", "sources": [f"{name} ({config.LLM_MODEL})", "CareerAI analysis summary"],
            "suggestions": FOLLOW_UPS[:3], "notice": f"Generated by an external AI model ({name}). It received a summary of your analysis, "
                                                     "not your resume text. Check important statements against your results."}
