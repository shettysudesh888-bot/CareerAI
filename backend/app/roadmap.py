"""Unified career development roadmap engine and job-search links.

Produces a structured, 3-6 phase career development plan in one unified schema
used by both the deterministic O*NET-based builder (`mode="standard"`) and the
schema-validated Gemini personalization engine (`mode="gemini"`).
"""
from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import quote_plus

INDEED_DOMAINS = {
    "us": "www.indeed.com", "in": "in.indeed.com", "uk": "uk.indeed.com", "ca": "ca.indeed.com",
    "au": "au.indeed.com", "de": "de.indeed.com", "sg": "sg.indeed.com", "ae": "ae.indeed.com",
    "ie": "ie.indeed.com", "nz": "nz.indeed.com",
}

PACE_OPTIONS = {"relaxed", "balanced", "intensive"}
OBJECTIVE_LABELS = {
    "first_role": "Prepare for an entry-level role",
    "skill_growth": "Strengthen core role capabilities",
    "transition": "Transition into this occupation",
    "advancement": "Advance and deepen specialization",
}

REGULATED_KEYWORDS = re.compile(
    r"\b(nurs(?:e|es|ing)|physicians?|surgeons?|doctors?|pharmacists?|dentists?|therapists?|medical|clinical|"
    r"attorneys?|lawyers?|paralegals?|legal|accountants?|auditors?|cpas?|civil engineers?|structural engineers?|"
    r"architects?|electricians?|plumbers?|pilots?|aviation|teachers?|educators?|social workers?|counselors?|"
    r"cooks?|chefs?|food|culinary|dietitians?)\b",
    re.I,
)

# Only exact verified URLs from this curated catalog may be rendered as direct links.
TRUSTED_EXACT_URLS: dict[str, tuple[str, str]] = {
    "https://www.onetonline.org/": ("O*NET OnLine", "Official occupational framework"),
    "https://www.mynextmove.org/": ("My Next Move (U.S. DOL)", "Career exploration & preparation"),
    "https://www.bls.gov/ooh/": ("BLS Occupational Outlook Handbook", "Occupational overview & outlook"),
    "https://www.khanacademy.org/": ("Khan Academy", "Foundational math, science & finance"),
    "https://ocw.mit.edu/": ("MIT OpenCourseWare", "Open university coursework"),
    "https://developer.mozilla.org/": ("MDN Web Docs", "Official web standards documentation"),
    "https://docs.python.org/3/": ("Python Documentation", "Official Python reference"),
    "https://react.dev/": ("React Documentation", "Official React documentation"),
    "https://www.postgresql.org/docs/": ("PostgreSQL Documentation", "Official SQL & database reference"),
    "https://www.coursera.org/": ("Coursera", "Reputable university & industry courses"),
    "https://www.edx.org/": ("edX", "Reputable university & professional courses"),
}


def _lc_first(s: str) -> str:
    return s[:1].lower() + s[1:] if s and not s[:2].isupper() else s


def short_title(title: str) -> str:
    t = re.sub(r",\s*(Except|Including)\b.*$", "", title)
    t = re.sub(r",\s*All Other$", "", t)
    return t.strip()


_IRREGULAR = {"men": "man", "women": "woman", "people": "person", "staff": "staff", "personnel": "personnel",
              "children": "child", "series": "series", "chiefs": "chief"}
_NO_SINGULAR = re.compile(r"\b(all other|except|including)\b", re.I)


def _singular_word(w: str) -> str:
    low = w.lower()
    if low in _IRREGULAR:
        out = _IRREGULAR[low]
    elif low.endswith("ies") and len(low) > 4:
        out = low[:-3] + "y"
    elif low.endswith(("sses", "ches", "shes", "xes")):
        out = low[:-2]
    elif low.endswith("s") and not low.endswith(("ss", "us", "is")):
        out = low[:-1]
    else:
        out = low
    return out[:1].upper() + out[1:] if w[:1].isupper() else out


def _singular_segment(seg: str) -> str:
    """Singularise the head noun of a simple noun phrase ("Software Developers" -> "Software Developer")."""
    head, sep, tail = seg.partition(" of ")
    ws = head.split()
    if not ws:
        return seg
    ws[-1] = _singular_word(ws[-1])
    return " ".join(ws) + (sep + tail if sep else "")


def singular_role(title: str) -> str | None:
    """A singular job noun for use inside sentences, or None when the O*NET title has no safe singular form.

    "Software Developers" -> "Software Developer"; "Chefs and Head Cooks" -> "Chef or Head Cook";
    "Cooks, Restaurant" -> "Restaurant Cook"; "First-Line Supervisors of Food Preparation and Serving Workers" ->
    "First-Line Supervisor of Food Preparation and Serving Workers". Headings keep the official O*NET title."""
    t = short_title(title or "").strip()
    if not t or _NO_SINGULAR.search(t):
        return None
    if "," in t:
        head, _, qual = t.partition(",")
        qual = qual.strip()
        if "," in qual or " and " in qual or len(qual.split()) > 3 or " of " in head:
            return None
        t = f"{qual} {head.strip()}"
    if " of " in t:
        return _singular_segment(t)
    parts = t.split(" and ")
    if len(parts) == 2 and all(1 <= len(p.split()) <= 4 for p in parts):
        a, b = parts
        # "Chefs and Head Cooks" (two roles) vs. "Heating and Cooling Mechanics" (one role with two modifiers)
        if a.split()[-1].lower().endswith("s") and a.split()[-1].lower() not in {"sales", "operations", "logistics", "systems", "relations"}:
            return f"{_singular_segment(a)} or {_singular_segment(b)}"
        return _singular_segment(t)
    if len(parts) > 2:
        return None
    return _singular_segment(t)


def _article(word: str) -> str:
    w = word.lower()
    if w.startswith(("uni", "use", "usu", "eu", "one")):
        return "a"
    return "an" if w[:1] in "aeiou" else "a"


def as_role(title: str) -> str:
    """'as a Software Developer' for sentences; falls back to 'in the <official title> occupation'."""
    r = singular_role(title)
    return f"as {_article(r)} {r}" if r else f"in the {short_title(title)} occupation"


def role_noun(title: str) -> str:
    """Singular role for noun-adjunct use ('a typical Software Developer task'), or the official short title."""
    return singular_role(title) or short_title(title)


def is_regulated_occupation(title: str) -> bool:
    return bool(REGULATED_KEYWORDS.search(title or ""))


def _default_objective(stage: str | None, custom: str | None) -> tuple[str, str]:
    c = (custom or "").strip()
    if c:
        return c[:140], OBJECTIVE_LABELS.get(c, c[:140])
    if stage == "fresher":
        return "first_role", OBJECTIVE_LABELS["first_role"]
    if stage == "career_change":
        return "transition", OBJECTIVE_LABELS["transition"]
    if stage == "experienced":
        return "advancement", OBJECTIVE_LABELS["advancement"]
    return "skill_growth", OBJECTIVE_LABELS["skill_growth"]


def _pace_multiplier(pace: str) -> float:
    return {"relaxed": 1.35, "balanced": 1.0, "intensive": 0.72}.get(pace, 1.0)


def _weeks_label(base_weeks: float, pace: str, weekly_hours: int) -> str:
    hours_factor = 8.0 / max(2, min(40, weekly_hours))
    est = max(1.5, base_weeks * _pace_multiplier(pace) * hours_factor)
    low = max(1, int(round(est * 0.85)))
    high = max(low + 1, int(round(est * 1.2)))
    return f"{low}–{high} weeks (est.) · ~{weekly_hours} hrs/week"


def _total_duration_label(phases: list[dict], pace: str, weekly_hours: int) -> str:
    n = len(phases)
    hours_factor = 8.0 / max(2, min(40, weekly_hours))
    total_weeks = n * 3.0 * _pace_multiplier(pace) * hours_factor
    low = max(n, int(round(total_weeks * 0.85)))
    high = max(low + 2, int(round(total_weeks * 1.2)))
    return f"{low}–{high} weeks (estimate)"


ONET_CODE_RE = re.compile(r"^\d{2}-\d{4}\.\d{2}$")


def _trusted_url(url: str | None, occ_code: str) -> str | None:
    if not url or not isinstance(url, str):
        return None
    u = url.strip()
    if ONET_CODE_RE.match(occ_code):
        onet_summary = f"https://www.onetonline.org/link/summary/{occ_code}"
        if u == onet_summary:
            return u
    if u in TRUSTED_EXACT_URLS:
        return u
    return None


def _slug_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{digest}"


def _occupation_resources(occ: dict, focus_terms: list[str]) -> list[dict[str, Any]]:
    code = occ["code"]
    title = short_title(occ["title"])
    resources: list[dict[str, Any]] = []
    if ONET_CODE_RE.match(code):
        onet_url = f"https://www.onetonline.org/link/summary/{code}"
        resources.append({
            "title": f"O*NET Summary: {title}",
            "kind": "documentation",
            "source": "O*NET OnLine",
            "search_term": f"{title} {code} O*NET",
            "url": onet_url,
        })
    for term in focus_terms[:2]:
        resources.append({
            "title": f"Study & practice: {term}",
            "kind": "search_term",
            "source": "Reputable courses or official documentation",
            "search_term": f"{title} {term} tutorial OR fundamentals",
            "url": None,
        })
    return resources


def _safety_note(title: str) -> str | None:
    if not is_regulated_occupation(title):
        return None
    return (
        "Practice using safe, simulated case studies or sandboxed exercises only. "
        "Clinical, legal, financial sign-off, or licensed fieldwork requires formal qualification and supervision."
    )


_ELEMENT_MEANS: dict = {"key": None, "means": {}}


def _element_means() -> dict[tuple[str, str], float]:
    """Mean O*NET importance of each skill/knowledge element across the catalog (cached per loaded index)."""
    try:
        from .index import get_index
        idx = get_index()
    except Exception:  # noqa: BLE001 - roadmap must still build without a loaded index (tests, custom careers)
        return {}
    if _ELEMENT_MEANS["key"] is not idx:
        sums: dict[tuple[str, str], list[float]] = {}
        for o in idx.occupations:
            for cat in ("essential_skills", "knowledge", "transferable_skills"):
                for x in o.get(cat) or []:
                    if x.get("importance") is not None:
                        sums.setdefault((cat, x["name"]), []).append(float(x["importance"]))
        _ELEMENT_MEANS["means"] = {k: sum(v) / len(v) for k, v in sums.items()}
        _ELEMENT_MEANS["key"] = idx
    return _ELEMENT_MEANS["means"]


def _by_distinctiveness(rows: list[dict], cat: str) -> list[dict]:
    """Order gap elements by how much MORE important they are for this occupation than for occupations in general.

    Generic elements that are rated important almost everywhere (e.g. "English Language", "Active Listening")
    drop below the ones that set this occupation apart (e.g. "Mathematics", "Programming" for Data Scientists)."""
    means = _element_means()
    return sorted(rows, key=lambda r: (-((r.get("importance") or 0) - means.get((cat, r["name"]), 0.0)), -(r.get("importance") or 0)))


def _drop_generic(rows: list[dict], cat: str, keep_min: int = 1) -> list[dict]:
    """Drop gap elements that are no more important here than in the average occupation (e.g. "English Language",
    "Reading Comprehension"), keeping at least `keep_min` so a phase is never empty. Rows arrive most distinctive first."""
    means = _element_means()
    if not means:
        return rows
    keep = [r for r in rows if (r.get("importance") or 0) - means.get((cat, r["name"]), 0.0) > 0.25]
    return keep if len(keep) >= keep_min else rows[:keep_min]


# O*NET basic skills that apply to almost every job. They still appear in the roadmap, but after the concrete
# knowledge areas, tools and role-specific skills, so phase 1 never opens with "Active Learning".
GENERIC_ELEMENTS = {
    "Active Learning", "Active Listening", "Critical Thinking", "Reading Comprehension", "Speaking", "Writing",
    "Monitoring", "Learning Strategies", "English Language", "Time Management", "Social Perceptiveness",
    "Coordination", "Service Orientation",
}


def _concrete_first(rows: list[dict]) -> list[dict]:
    """Stable re-order: role-specific elements first, near-universal basic skills (GENERIC_ELEMENTS) last."""
    return sorted(rows, key=lambda r: r["name"] in GENERIC_ELEMENTS)


def _task_phrase(task: str, max_words: int = 8) -> str:
    """A short title-style phrase from an O*NET task: 'Analyze large data sets using statistical software...' ->
    'Analyze large data sets'."""
    full = task.strip().rstrip(".")
    t = re.split(r"[;:(]| to (?:ensure|determine|identify|meet|support|provide)\b| using | such as | in order to ", full, maxsplit=1)[0]
    # cut at the first comma only when that still leaves a meaningful phrase ("Analyze, manipulate, or process ..." keeps going)
    head = t.split(",")[0]
    if len(head.split()) >= 4:
        t = head
    ws = t.split()
    if len(ws) > max_words:
        ws = ws[:max_words]
        while ws and ws[-1].lower() in {"and", "or", "of", "the", "a", "an", "to", "for", "with", "in", "on", "by"}:
            ws.pop()
        return " ".join(ws) + "…"
    return " ".join(ws)


def build_roadmap(
    occ: dict,
    reqs: dict,
    job_zone: dict | None,
    stage: str | None,
    *,
    pace: str = "balanced",
    weekly_hours: int = 8,
    career_objective: str = "",
    improvements: list[dict] | None = None,
) -> dict[str, Any]:
    """Build a structured 3-5 phase O*NET-based roadmap in the unified schema."""
    pace = pace if pace in PACE_OPTIONS else "balanced"
    weekly_hours = max(2, min(40, int(weekly_hours or 8)))
    obj_key, obj_label = _default_objective(stage, career_objective)
    using_defaults = (pace == "balanced" and weekly_hours == 8 and not (career_objective or "").strip())

    items = reqs.get("items", [])
    gaps = [r for r in items if r["status"] != "evidenced"]
    sw = sorted([r for r in gaps if r["category"] == "software"], key=lambda r: (not r.get("in_demand"), not r.get("hot")))
    ess = _by_distinctiveness([r for r in gaps if r["category"] == "essential_skills"], "essential_skills")
    # O*NET uses some names both as a skill and as a knowledge area (e.g. Mathematics): teach each topic once
    ess_names = {r["name"] for r in ess}
    kno = _by_distinctiveness([r for r in gaps if r["category"] == "knowledge" and r["name"] not in ess_names], "knowledge")
    trn = _by_distinctiveness([r for r in gaps if r["category"] == "transferable_skills" and r["name"] not in ess_names], "transferable_skills")
    ess, kno, trn = _drop_generic(ess, "essential_skills"), _drop_generic(kno, "knowledge"), _drop_generic(trn, "transferable_skills")
    ess, kno, trn = _concrete_first(ess), _concrete_first(kno), _concrete_first(trn)
    evid = [r for r in items if r["status"] == "evidenced"]
    tasks = [t["text"] for t in occ.get("tasks", [])][:6]

    title = short_title(occ["title"])
    role = role_noun(occ["title"])
    safety = _safety_note(occ["title"])
    phases: list[dict[str, Any]] = []

    # Phase 1: Core Foundations & Role Orientation
    p1_topics = []
    # Phase 1 opens with concrete knowledge areas and role-specific skills; generic basics only fill an empty phase.
    concrete = [r for r in kno + ess if r["name"] not in GENERIC_ELEMENTS]
    p1_src = concrete[:3] if len(concrete) >= 2 else (concrete + [r for r in ess + kno if r["name"] in GENERIC_ELEMENTS])[:2]
    p1_names = {r["name"] for r in p1_src}
    for r in p1_src:
        p1_topics.append({
            "id": f"p1-t{len(p1_topics) + 1}",
            "title": r["name"],
            "priority": "core",
            "rationale": f"Rated {r['importance']:.1f}/5 in O*NET for {title}." if r.get("importance") else f"Core foundation for {title}.",
        })
    if not p1_topics:
        p1_topics.append({
            "id": "p1-t1",
            "title": f"{role} Core Workflow & Terminology",
            "priority": "core",
            "rationale": "Establishes context across the occupation's primary responsibilities.",
        })

    p1_actions = [
        {"id": "p1-a1", "text": f"Review the core responsibilities of {title} and map which ones overlap with your existing experience."},
        {"id": "p1-a2", "text": f"Study {p1_topics[0]['title']} using structured reference material and summarize key concepts in your own notes."},
    ]
    if sw[:1]:
        p1_actions.append({"id": "p1-a3", "text": f"Set up a learning environment for {sw[0]['name']} and complete an introductory walkthrough."})
    else:
        p1_actions.append({"id": "p1-a3", "text": "Identify 2–3 concrete examples from your past work or study that relate to these foundational topics."})

    p1_exercises = [{
        "id": "p1-e1",
        "title": f"Concept brief: {p1_topics[0]['title']} for the {role} role",
        "description": (
            f"Write a one-page breakdown of how {p1_topics[0]['title']} applies to a typical {role} task"
            + (f", such as: \"{_lc_first(tasks[0]).rstrip('.')}.\"" if tasks else ".")
        ),
        "safety_note": safety,
    }]

    phases.append({
        "id": "phase-1",
        "phase_number": 1,
        "title": "Core Foundations & Role Orientation",
        "objective": f"Build a clear baseline in the foundational concepts and expectations for {title}.",
        "why_it_matters": (
            f"You already show evidence for {len(evid)} O*NET items; this phase targets high-priority gaps without assuming unmentioned skills are absent."
            if evid else f"Establishes the core vocabulary and concepts O*NET highlights for {title}."
        ),
        "estimated_effort": _weeks_label(3, pace, weekly_hours),
        "topics": p1_topics,
        "actions": p1_actions,
        "practical_exercises": p1_exercises,
        "tools": [r["name"] for r in sw[:2]],
        "resources": _occupation_resources(occ, [t["title"] for t in p1_topics]),
        "deliverable": f"A structured study brief connecting {p1_topics[0]['title']} to {role} responsibilities.",
        "milestone": f"Can explain the core workflow of the {role} role and demonstrate baseline familiarity with Phase 1 topics.",
    })

    # Phase 2: Applied Tools & Technical / Domain Practice (if software or knowledge/skills exist)
    p2_topics = []
    for r in sw[:3]:
        p2_topics.append({
            "id": f"p2-t{len(p2_topics) + 1}",
            "title": r["name"],
            "priority": "core" if (r.get("in_demand") or r.get("hot")) else "supporting",
            "rationale": f"Listed in O*NET technology skills for {title}" + (" (in-demand)." if r.get("in_demand") else "."),
        })
    for r in [r for r in kno + ess if r["name"] not in p1_names][:4]:
        if len(p2_topics) >= 4:
            break
        p2_topics.append({
            "id": f"p2-t{len(p2_topics) + 1}",
            "title": r["name"],
            "priority": "core",
            "rationale": f"Important domain area (O*NET {r['importance']:.1f}/5)." if r.get("importance") else f"Domain knowledge for {title}.",
        })

    if p2_topics:
        p2_actions = [
            {"id": "p2-a1", "text": f"Complete guided hands-on practice focused on {p2_topics[0]['title']}."},
            {"id": "p2-a2", "text": f"Document repeatable steps or checklists for {p2_topics[-1]['title']} as you practise."},
            {"id": "p2-a3", "text": "Review your work against quality standards used in the profession and note areas to refine."},
        ]
        p2_task = tasks[1] if len(tasks) > 1 else (tasks[0] if tasks else "")
        p2_exercises = [{
            "id": "p2-e1",
            "title": f"Practice task: {_task_phrase(p2_task)}" if p2_task else f"Practice task: {p2_topics[0]['title']}",
            "description": (
                f"Complete a simulated exercise where you {_lc_first(p2_task).rstrip('.')} and document your methodology and outcome."
                if p2_task else f"Complete a scoped practical exercise applying {p2_topics[0]['title']} to a realistic {role} scenario."
            ),
            "safety_note": safety,
        }]
        phases.append({
            "id": "phase-2",
            "phase_number": len(phases) + 1,
            "title": "Applied Methods & Role-Relevant Tools",
            "objective": f"Develop practical fluency in the methods and tools most relevant to {title}.",
            "why_it_matters": "Moving from conceptual familiarity to repeatable hands-on execution builds credible evidence for your resume.",
            "estimated_effort": _weeks_label(4, pace, weekly_hours),
            "topics": p2_topics,
            "actions": p2_actions,
            "practical_exercises": p2_exercises,
            "tools": [r["name"] for r in sw[:3]],
            "resources": _occupation_resources(occ, [t["title"] for t in p2_topics]),
            "deliverable": "A documented practice exercise showing your approach, decisions, and output.",
            "milestone": f"Completed at least one end-to-end guided exercise using {p2_topics[0]['title']}.",
        })

    # Phase 3: Portfolio Project & Transferable Collaboration
    p3_topics = []
    for r in trn[:3]:
        p3_topics.append({
            "id": f"p3-t{len(p3_topics) + 1}",
            "title": r["name"],
            "priority": "supporting",
            "rationale": f"Transferable capability rated {r['importance']:.1f}/5 in O*NET." if r.get("importance") else "Transferable workplace skill.",
        })
    if not p3_topics:
        p3_topics.append({
            "id": "p3-t1",
            "title": "End-to-End Case Execution & Documentation",
            "priority": "core",
            "rationale": f"Demonstrates ability to carry out core {role} work independently.",
        })

    core_task = tasks[0] if tasks else f"deliver a core {role} work sample"
    phases.append({
        "id": f"phase-{len(phases) + 1}",
        "phase_number": len(phases) + 1,
        "title": "Portfolio Project & Workplace Readiness",
        "objective": f"Produce a tangible, verifiable work sample aligned with {role} responsibilities.",
        "why_it_matters": "Employers look for concrete evidence of how you solve problems, communicate results, and handle real workflows.",
        "estimated_effort": _weeks_label(4, pace, weekly_hours),
        "topics": p3_topics,
        "actions": [
            {"id": f"p{len(phases) + 1}-a1", "text": "Scope a self-contained portfolio project or case study based on a core occupational task."},
            {"id": f"p{len(phases) + 1}-a2", "text": "Execute the project step-by-step, keeping clear documentation of your process and constraints."},
            {"id": f"p{len(phases) + 1}-a3", "text": "Write a concise summary explaining the problem, your actions, and the measurable result."},
        ],
        "practical_exercises": [{
            "id": f"p{len(phases) + 1}-e1",
            "title": f"Portfolio project: {_task_phrase(core_task)}",
            "description": f"Design and complete a safe, simulated project in which you {_lc_first(core_task).rstrip('.')}. Present the final artifact as a portfolio case study.",
            "safety_note": safety,
        }],
        "tools": [r["name"] for r in sw[2:4]],
        "resources": _occupation_resources(occ, [title + " portfolio project", p3_topics[0]["title"]]),
        "deliverable": "One complete portfolio case study with documented steps, artifact, and outcome summary.",
        "milestone": "Portfolio project completed and ready to reference on your resume and in interviews.",
    })

    # Final Phase: Career Preparation, Credentials Check & Job Search
    final_num = len(phases) + 1
    imp_texts = [i["text"] for i in (improvements or [])[:2]]
    jz_summary = ""
    if job_zone:
        jz_summary = " ".join(x for x in (job_zone.get("education"), job_zone.get("experience")) if x)

    final_topics = [
        {
            "id": f"p{final_num}-t1",
            "title": "Resume Evidence & Tailoring",
            "priority": "core",
            "rationale": "Highlight verified experience, tools, and completed projects clearly without overstating.",
        },
        {
            "id": f"p{final_num}-t2",
            "title": "Interview & Role Preparation",
            "priority": "core",
            "rationale": f"Prepare structured examples aligned with {role} tasks and workplace scenarios.",
        },
    ]
    if job_zone:
        final_topics.append({
            "id": f"p{final_num}-t3",
            "title": f"Qualification & Preparation Check (Job Zone {job_zone['zone']})",
            "priority": "supporting",
            "rationale": jz_summary or "Compare your background with typical education, training, and licensing expectations.",
        })

    final_actions = [
        {
            "id": f"p{final_num}-a1",
            "text": imp_texts[0] if imp_texts else f"Update your resume to highlight relevant projects, tools, and outcomes aligned with {role} roles.",
        },
        {
            "id": f"p{final_num}-a2",
            "text": "Prepare 4–5 structured interview stories (situation, action, result) covering your practical exercises and past work.",
        },
        {
            "id": f"p{final_num}-a3",
            "text": f"Verify whether {role} roles require formal degrees, certifications, or licensing in your target region.",
        },
        {
            "id": f"p{final_num}-a4",
            "text": "Run targeted job searches, compare live postings against your evidence, and submit tailored applications.",
        },
    ]

    phases.append({
        "id": f"phase-{final_num}",
        "phase_number": final_num,
        "title": "Career Preparation & Opportunity Readiness",
        "objective": f"Translate your learning and practical work into strong applications and interview readiness for {role} roles.",
        "why_it_matters": "Skill development alone is not enough; clear resume evidence, credential awareness, and targeted outreach bridge to real opportunities.",
        "estimated_effort": _weeks_label(2, pace, weekly_hours),
        "topics": final_topics,
        "actions": final_actions,
        "practical_exercises": [{
            "id": f"p{final_num}-e1",
            "title": "Mock Interview & Resume Audit",
            "description": f"Conduct a timed mock interview for a {role} position using your portfolio case study, and audit your resume bullet points for clarity and factual accuracy.",
            "safety_note": None,
        }],
        "tools": [],
        "resources": _occupation_resources(occ, [f"{title} interview preparation", f"{title} licensing requirements"]),
        "deliverable": f"Tailored resume version for {role} roles, interview story bank, and target application shortlist.",
        "milestone": f"Ready to apply to {role} roles with verified evidence and clear awareness of any formal requirements.",
    })

    milestones = [
        {
            "id": f"ms-{p['phase_number']}",
            "phase_number": p["phase_number"],
            "title": p["title"],
            "description": p["milestone"],
        }
        for p in phases
    ]

    data_note = None
    if not items:
        if occ.get("custom_career"):
            data_note = "Standard structured plan for this custom target career. Personalize with Gemini for role-specific topics and exercises."
        else:
            data_note = "O*NET has limited skill or software data for this occupation, so this standard plan uses its description, tasks, and preparation level."

    return {
        "id": _slug_id("rm", occ["code"], "standard", pace, str(weekly_hours), obj_key),
        "mode": "standard",
        "mode_label": "Standard O*NET-based roadmap",
        "career_code": occ["code"],
        "career_title": occ["title"],
        "objective": f"{obj_label} {as_role(occ['title'])}, building practical evidence and role readiness step by step.",
        "career_stage": stage or "unspecified",
        "preferences": {
            "pace": pace,
            "weekly_hours": weekly_hours,
            "career_objective": obj_key,
            "using_defaults": using_defaults,
        },
        "estimated_duration": _total_duration_label(phases, pace, weekly_hours),
        "weekly_effort": f"~{weekly_hours} hrs/week" + (" (default)" if using_defaults else ""),
        "phase_count": len(phases),
        "phases": phases,
        "milestones": milestones,
        "qualification_notice": (
            "Progress tracks plan completion, not verified skill proficiency or formal qualification. "
            "Check with the relevant professional body or employer for licensing or degree requirements."
        ),
        "disclaimer": "Timelines and effort estimates are planning guides, not guarantees of employment or readiness.",
        "data_note": data_note,
    }


def validate_roadmap_payload(
    raw: dict[str, Any],
    occ: dict,
    *,
    mode: str = "gemini",
    pace: str = "balanced",
    weekly_hours: int = 8,
    career_objective: str = "",
    stage: str | None = None,
) -> dict[str, Any]:
    """Strictly validate and normalize a Gemini-generated roadmap JSON payload.

    Raises ValueError if the structure is invalid or inconsistent with the occupation.
    """
    if not isinstance(raw, dict):
        raise ValueError("Roadmap payload must be a JSON object")

    raw_phases = raw.get("phases")
    if not isinstance(raw_phases, list) or not (3 <= len(raw_phases) <= 6):
        raise ValueError("Roadmap must contain between 3 and 6 phases")

    obj_key, obj_label = _default_objective(stage, career_objective)
    using_defaults = (pace == "balanced" and weekly_hours == 8 and not (career_objective or "").strip())
    title = short_title(occ["title"])
    safety_default = _safety_note(occ["title"])

    seen_ids: set[str] = set()

    def unique_id(candidate: Any, fallback: str) -> str:
        val = str(candidate).strip()[:48] if isinstance(candidate, str) and candidate.strip() else fallback
        if val in seen_ids:
            val = f"{fallback}-{len(seen_ids) + 1}"
        seen_ids.add(val)
        return val

    phases: list[dict[str, Any]] = []
    for idx, rp in enumerate(raw_phases, start=1):
        if not isinstance(rp, dict):
            raise ValueError(f"Phase {idx} must be an object")
        p_title = str(rp.get("title", "")).strip()[:120]
        p_obj = str(rp.get("objective", "")).strip()[:320]
        if not p_title or not p_obj:
            raise ValueError(f"Phase {idx} is missing title or objective")

        why = str(rp.get("why_it_matters", "")).strip()[:360] or f"Supports progression toward {title}."
        effort = str(rp.get("estimated_effort", "")).strip()[:80] or _weeks_label(3, pace, weekly_hours)
        deliverable = str(rp.get("deliverable", "")).strip()[:280] or f"Completed Phase {idx} practice artifact."
        milestone = str(rp.get("milestone", "")).strip()[:280] or f"Phase {idx} learning objective demonstrated."

        # Topics
        topics = []
        for t_idx, rt in enumerate(rp.get("topics") or [], start=1):
            if isinstance(rt, dict) and str(rt.get("title", "")).strip():
                prio = rt.get("priority", "core")
                if prio not in ("core", "supporting"):
                    prio = "core"
                topics.append({
                    "id": unique_id(rt.get("id"), f"p{idx}-t{t_idx}"),
                    "title": str(rt["title"]).strip()[:120],
                    "priority": prio,
                    "rationale": str(rt.get("rationale", "")).strip()[:240] or f"Relevant to {title}.",
                })
            elif isinstance(rt, str) and rt.strip():
                topics.append({
                    "id": unique_id(None, f"p{idx}-t{t_idx}"),
                    "title": rt.strip()[:120],
                    "priority": "core",
                    "rationale": f"Relevant to {title}.",
                })
        if not topics:
            raise ValueError(f"Phase {idx} must include at least one prioritized topic")

        # Actions (interactive checkboxes)
        actions = []
        for a_idx, ra in enumerate(rp.get("actions") or [], start=1):
            if isinstance(ra, dict) and str(ra.get("text", "")).strip():
                actions.append({
                    "id": unique_id(ra.get("id"), f"p{idx}-a{a_idx}"),
                    "text": str(ra["text"]).strip()[:280],
                })
            elif isinstance(ra, str) and ra.strip():
                actions.append({
                    "id": unique_id(None, f"p{idx}-a{a_idx}"),
                    "text": ra.strip()[:280],
                })
        if not actions:
            raise ValueError(f"Phase {idx} must include at least one learning action")

        # Practical exercises
        exercises = []
        for e_idx, re_item in enumerate(rp.get("practical_exercises") or [], start=1):
            if isinstance(re_item, dict) and str(re_item.get("description", "")).strip():
                sn = re_item.get("safety_note")
                exercises.append({
                    "id": unique_id(re_item.get("id"), f"p{idx}-e{e_idx}"),
                    "title": str(re_item.get("title") or f"Phase {idx} Practice").strip()[:120],
                    "description": str(re_item["description"]).strip()[:420],
                    "safety_note": str(sn).strip()[:260] if isinstance(sn, str) and sn.strip() else safety_default,
                })
        if not exercises:
            exercises.append({
                "id": unique_id(None, f"p{idx}-e1"),
                "title": f"Phase {idx} Applied Exercise",
                "description": f"Complete a scoped practical exercise applying {topics[0]['title']} to {title}.",
                "safety_note": safety_default,
            })

        # Tools (only relevant tools, bounded)
        tools = [str(x).strip()[:60] for x in (rp.get("tools") or []) if isinstance(x, str) and x.strip()][:5]

        # Resources (strict URL allowlist!)
        resources = []
        for rr in (rp.get("resources") or [])[:4]:
            if not isinstance(rr, dict) or not str(rr.get("title", "")).strip():
                continue
            kind = rr.get("kind", "search_term")
            if kind not in ("documentation", "platform", "search_term", "subject"):
                kind = "search_term"
            resources.append({
                "title": str(rr["title"]).strip()[:120],
                "kind": kind,
                "source": str(rr.get("source", "Recommended topic")).strip()[:100],
                "search_term": str(rr.get("search_term", rr["title"])).strip()[:120],
                "url": _trusted_url(rr.get("url"), occ["code"]),
            })
        if not resources:
            resources = _occupation_resources(occ, [topics[0]["title"]])

        phases.append({
            "id": unique_id(rp.get("id"), f"phase-{idx}"),
            "phase_number": idx,
            "title": p_title,
            "objective": p_obj,
            "why_it_matters": why,
            "estimated_effort": effort,
            "topics": topics[:5],
            "actions": actions[:6],
            "practical_exercises": exercises[:3],
            "tools": tools,
            "resources": resources,
            "deliverable": deliverable,
            "milestone": milestone,
        })

    milestones = [
        {
            "id": f"ms-{p['phase_number']}",
            "phase_number": p["phase_number"],
            "title": p["title"],
            "description": p["milestone"],
        }
        for p in phases
    ]

    objective_text = str(raw.get("objective", "")).strip()[:240] or f"{obj_label} {as_role(occ['title'])}."
    est_duration = str(raw.get("estimated_duration", "")).strip()[:80] or _total_duration_label(phases, pace, weekly_hours)

    return {
        "id": _slug_id("rm", occ["code"], mode, pace, str(weekly_hours), obj_key, str(len(phases))),
        "mode": mode,
        "mode_label": "AI-personalized roadmap (Gemini)" if mode == "gemini" else "Standard O*NET-based roadmap",
        "career_code": occ["code"],
        "career_title": occ["title"],
        "objective": objective_text,
        "career_stage": stage or "unspecified",
        "preferences": {
            "pace": pace,
            "weekly_hours": weekly_hours,
            "career_objective": obj_key,
            "using_defaults": using_defaults,
        },
        "estimated_duration": est_duration,
        "weekly_effort": f"~{weekly_hours} hrs/week" + (" (default)" if using_defaults else ""),
        "phase_count": len(phases),
        "phases": phases,
        "milestones": milestones,
        "qualification_notice": str(raw.get("qualification_notice", "")).strip()[:320] or (
            "Progress tracks plan completion, not verified skill proficiency or formal qualification. "
            "Verify formal licensing or degree requirements with the relevant body."
        ),
        "disclaimer": str(raw.get("disclaimer", "")).strip()[:260] or (
            "Timelines and effort estimates are planning guides, not guarantees of employment or readiness."
        ),
        "data_note": None,
    }


def job_keywords(occ: dict, limit: int = 4) -> list[str]:
    kws = [short_title(occ["title"])]
    for t in occ.get("job_titles", []):
        if len(t.split()) <= 4 and t.lower() not in {k.lower() for k in kws}:
            kws.append(t)
        if len(kws) >= limit:
            break
    return kws


def job_links(keyword: str, location: str = "", country: str = "us") -> dict:
    country = (country or "us").lower()
    domain = INDEED_DOMAINS.get(country, INDEED_DOMAINS["us"])
    loc = (location or "").strip()[:80]
    li = f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(keyword)}" + (f"&location={quote_plus(loc)}" if loc else "")
    ind = f"https://{domain}/jobs?q={quote_plus(keyword)}" + (f"&l={quote_plus(loc)}" if loc else "")
    return {"keyword": keyword, "linkedin": li, "indeed": ind}


def build_jobs(occ: dict, location: str = "", country: str = "us") -> dict:
    kws = job_keywords(occ)
    return {
        "keywords": kws,
        "searches": [job_links(k, location, country) for k in kws],
        "location": location,
        "country": country,
        "notice": "These are search links to LinkedIn and Indeed, not verified job vacancies. Results and availability are controlled by those sites.",
    }


def build_jobs_for_title(title: str, sample_titles: list[str] | None = None, location: str = "", country: str = "us") -> dict:
    kws = [short_title(title) or title.strip()]
    for t in (sample_titles or []):
        if t and t.lower() not in {k.lower() for k in kws} and len(t.split()) <= 5:
            kws.append(t)
        if len(kws) >= 4:
            break
    return {
        "keywords": kws,
        "searches": [job_links(k, location, country) for k in kws],
        "location": location,
        "country": country,
        "notice": "These are search links to LinkedIn and Indeed, not verified job vacancies. Results and availability are controlled by those sites.",
    }
