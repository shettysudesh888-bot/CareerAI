"""Resume vs. job-description match.

The user pastes a real job description (JD). CareerAI compares it with the resume text in their session, using the
same machinery as the main analysis:

  * tools and software: the O*NET software vocabulary and SkillMatcher.extract (exact names and documented aliases),
  * requirement statements: the MiniLM sentence model (embeddings.encode) between each JD requirement and the resume's
    activity statements, with the same thresholds as O*NET task evidence (evidence.TASK_EVIDENCE_MIN / TASK_CLOSE_MIN)
    and the same statement rule (evidence.is_activity_statement),
  * education: the degree patterns used by resume validation (validation.DEGREE_RE) plus an ordered degree level.

What it never does: give a hiring probability, an ATS score or a percentage "match", or write anything into the
resume. Every "shown" item points at the resume line that shows it; everything else is "not shown", which does not
mean the person lacks it. Suggestions are conditional ("if you have done this, say so") and never invent facts.
The JD text is not stored: it is used for this one request and then discarded.
"""
from __future__ import annotations

import re
from typing import Any, Callable

import numpy as np
from fastapi import APIRouter
from pydantic import BaseModel, Field

from .evidence import TASK_CLOSE_MIN, TASK_EVIDENCE_MIN, is_activity_statement
from .textutil import clean_text, lines, sentences, strip_bullet
from .validation import DEGREE_RE

MIN_WORDS = 40
MAX_CHARS = 25_000
MAX_STATEMENTS = 30

# ------------------------------------------------------------------------------------------------ JD structure
_SKIP_HEAD = re.compile(
    r"\b(about (us|the company|the team|company)|who we are|our (company|story|mission|culture)|benefits|perks|what we offer|"
    r"compensation|salary|ctc|equal opportunit|diversity|how to apply|application process|why join|location|work location|"
    r"job type|schedule|shift|contact)\b", re.I)
_PREF_HEAD = re.compile(r"\b(preferred|nice[- ]to[- ]have|good[- ]to[- ]have|bonus|plus points?|desirable|desired|added advantage)\b", re.I)
_REQ_HEAD = re.compile(
    r"\b(requirements?|qualifications?|must[- ]haves?|what (we're|we are|you'll need|you need)|who you are|skills|eligibility|"
    r"required|minimum|basic|experience|you (have|bring)|key skills)\b", re.I)
_RESP_HEAD = re.compile(r"\b(responsibilit|what you('ll| will) do|your role|the role|duties|day[- ]to[- ]day|job description|"
                        r"key result|role overview|in this role)", re.I)
_PREF_LINE = re.compile(r"\b(preferred|nice to have|good to have|is a plus|a plus|bonus|desirable|added advantage|ideally)\b", re.I)
_REQ_LINE = re.compile(r"\b(must|required|mandatory|minimum|at least|strong|solid|proven|essential)\b", re.I)

_LOCATION_LINE = re.compile(r"^[^.]{0,60}\b(remote|hybrid|on-?site|work from (home|office)|full[- ]time|part[- ]time|india)\b[^.]{0,40}$", re.I)
_YEARS = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*(\d{1,2}))?\s*\+?\s*(?:years?|yrs?)\b", re.I)
_EXPERIENCE_WORD = re.compile(r"\bexperience|\bexp\b|\bexperienced\b", re.I)

# Ordered degree levels. "graduate" alone (Indian JDs: "Any graduate") counts as a bachelor's degree.
_LEVELS = [
    (5, "Doctorate", re.compile(r"\b(ph\.?\s?d|doctorate|doctoral)\b", re.I)),
    (4, "Master's degree", re.compile(
        r"\b(master'?s?|post[- ]?graduat\w*|mba|mca|m\.?\s?tech|m\.?\s?sc|m\.?\s?com|m\.\s?(?:s|a|e)\.?)(?![a-z])|\bpg (?:degree|diploma)\b", re.I)),
    (3, "Bachelor's degree", re.compile(
        r"\b(bachelor'?s?|under[- ]?graduat\w*|any graduate|graduate degree|graduation|bca|bba|b\.?\s?tech|b\.?\s?sc|b\.?\s?com|"
        r"b\.\s?(?:s|a|e)\.?|degree)(?![a-z])", re.I)),
    (2, "Diploma", re.compile(r"\b(diploma|polytechnic|iti)\b", re.I)),
    (1, "Higher secondary (12th)", re.compile(r"\b(12th|hsc|higher secondary|intermediate|puc)\b", re.I)),
]
_FIELDS = {
    "Computer science / IT": r"computer science|\bcse\b|information (technology|systems)|\bit\b|computer applications|\bmca\b|\bbca\b|software engineering",
    "Engineering": r"engineering|\bb\.?\s?tech\b|\bb\.?\s?e\b|\bm\.?\s?tech\b",
    "Statistics / mathematics": r"statistic|mathematic|\bmaths?\b|actuarial",
    "Data science / analytics": r"data science|analytics",
    "Business / management": r"business|management|\bmba\b|\bbba\b|commerce|\bb\.?\s?com\b|finance|economics",
    "Science": r"\bphysics|chemistry|biology|life science|biotech",
    "Design": r"design|fine arts|\bhci\b",
    "Hospitality / culinary": r"hotel management|culinary|hospitality|catering",
    "Healthcare": r"nursing|pharmacy|medical|\bmbbs\b|health",
}
_EDU_LINE = re.compile(r"\b(degree|graduate|graduation|qualification|education|diploma|bachelor|master|b\.?\s?tech|b\.?\s?e\b|m\.?\s?tech|"
                       r"b\.?\s?sc|m\.?\s?sc|mba|mca|bca|ph\.?\s?d|12th|10th)\b", re.I)

# Transferable strengths: asked for in the JD AND shown by a resume activity statement.
_STRENGTHS: dict[str, tuple[str, str]] = {
    # name: (pattern in JD, pattern in resume statement)
    "Communication": (r"communicat|present(ation|ing)|articulat|written and verbal|verbal and written",
                      r"present(ed|ing)|communicat|wrote|authored|documented|report(ed|ing) to|explained|trained"),
    "Teamwork and collaboration": (r"collaborat|team ?work|team player|cross[- ]functional|work(ing)? with (other )?teams",
                                   r"collaborat|cross[- ]functional|worked with|partnered|coordinated with|with (the )?\w+ teams?"),
    "Leadership and mentoring": (r"\blead(ership|ing)?\b|mentor|guide (junior|team)|people management|supervis",
                                 r"\bled\b|\blead\b|mentor|supervis|managed (a|the)? ?team|headed|guided|coached"),
    "Problem solving": (r"problem[- ]solv|troubleshoot|debug|root cause|analytical (and|&) problem",
                        r"solved|resolv|troubleshoot|debugg|root cause|fixed|diagnos"),
    "Stakeholder and client focus": (r"stakeholder|client|customer",
                                     r"stakeholder|client|customer|user(s)? (feedback|needs)"),
    "Planning and time management": (r"deadline|prioriti[sz]|time management|multi[- ]?task|fast[- ]paced",
                                     r"deadline|on time|ahead of schedule|prioriti[sz]|planned|scheduled|delivered"),
    "Ownership and initiative": (r"ownership|self[- ]starter|initiative|independent(ly)?|end[- ]to[- ]end|proactive",
                                 r"end[- ]to[- ]end|independently|initiated|proposed|owned|launched|built .* from scratch"),
    "Attention to detail and quality": (r"attention to detail|detail[- ]oriented|accura|quality",
                                        r"accura|quality|review(ed)?|validat|tested|audit"),
    "Learning and adaptability": (r"learn(ing)? (quickly|new)|fast learner|adapt|curious|upskill",
                                  r"learn(ed|t)|self[- ]taught|certif|course|adapted|picked up"),
}

_STOP = set("""a an the and or of to in for with on at by from as is are be will you your our we this that these those it its
using use used work working ability able strong good excellent knowledge understanding experience experienced years year
plus must should would can etc including such other related relevant within across into per via well also both who what
""".split())


def _content(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9][a-z0-9+#.]*", text.lower()) if w not in _STOP and len(w) > 1}


def _heading_kind(line: str) -> str | None:
    """'skip' / 'preferred' / 'required' / 'responsibility' when the line is a JD section heading, else None."""
    t = strip_bullet(line).strip()
    words = t.rstrip(":").split()
    if not words or len(words) > 8 or len(t) > 70:
        return None
    looks_heading = t.endswith(":") or len(words) <= 5 and not re.search(r"[.!?]$", t)
    if not looks_heading:
        return None
    if _SKIP_HEAD.search(t):
        return "skip"
    if _PREF_HEAD.search(t):
        return "preferred"
    if _RESP_HEAD.search(t):
        return "responsibility"
    if _REQ_HEAD.search(t):
        return "required"
    return None


def parse_jd(text: str) -> dict:
    """Split a JD into requirement statements (with section and priority), education lines and stated years."""
    statements: list[dict] = []
    education: list[str] = []
    years: list[dict] = []
    section = "general"
    title = None
    for raw in lines(text):
        kind = _heading_kind(raw)
        if kind:
            section = kind
            continue
        line = strip_bullet(raw)
        if title is None and len(line.split()) <= 8 and not line.endswith(".") and section == "general":
            title = line[:80]
        if section == "skip":
            continue
        for s in sentences(line, min_words=3, max_items=10):
            if _EDU_LINE.search(s) and DEGREE_RE.search(s) or re.search(r"\b(any graduate|graduation|degree in)\b", s, re.I):
                education.append(s)
                continue
            ym = _YEARS.search(s)
            if ym and _EXPERIENCE_WORD.search(s):
                lo = int(ym.group(1))
                hi = int(ym.group(2)) if ym.group(2) else None
                years.append({"text": s, "min": lo, "max": hi})
                # "3+ years of Python" also names a skill, so it stays a requirement statement too
                rest = _content(_YEARS.sub(" ", s)) - {"experience", "exp", "industry", "professional", "relevant", "total", "minimum", "field"}
                if len(rest) < 4:
                    continue
            if len(s.split()) < 3:
                continue
            # title, location and other short header lines before the first section heading are not requirements
            if section == "general" and (len(s.split()) < 6 or _LOCATION_LINE.search(s)):
                continue
            prio = "preferred" if section == "preferred" or _PREF_LINE.search(s) else "required" if section == "required" or _REQ_LINE.search(s) else (
                "responsibility" if section == "responsibility" else "general")
            statements.append({"text": s, "section": section, "priority": prio})
    # de-duplicate, keep required/general/responsibility before preferred
    seen, uniq = set(), []
    order = {"required": 0, "general": 1, "responsibility": 1, "preferred": 2}
    for st in sorted(statements, key=lambda x: order[x["priority"]]):
        k = st["text"].lower()
        if k not in seen:
            seen.add(k)
            uniq.append(st)
    return {"title": title, "statements": uniq[:MAX_STATEMENTS], "education": education[:6], "years": years[:4],
            "dropped_statements": max(0, len(uniq) - MAX_STATEMENTS)}


# ------------------------------------------------------------------------------------------------ education
def degree_level(text: str) -> tuple[int, str] | None:
    """Highest degree level a line mentions (for resume lines)."""
    for lvl, name, rx in _LEVELS:
        if rx.search(text):
            return lvl, name
    return None


def lowest_degree_level(text: str) -> tuple[int, str] | None:
    """Lowest degree level a JD line accepts: "Bachelor's or Master's degree" -> Bachelor's."""
    found = []
    for lvl, name, rx in _LEVELS:
        hits = [m.group(0).lower() for m in rx.finditer(text)]
        if hits:
            found.append((lvl, name, all(h == "degree" for h in hits)))
    # "Master's degree": the bare word "degree" only means a bachelor's when no other level is named
    named = [(lvl, name) for lvl, name, generic in found if not generic]
    pool = named or [(lvl, name) for lvl, name, _ in found]
    return min(pool) if pool else None


def _fields(text: str) -> list[str]:
    return [name for name, rx in _FIELDS.items() if re.search(rx, text, re.I)]


def compare_education(jd_lines: list[str], resume_text: str) -> dict:
    resume_edu = [strip_bullet(l) for l in lines(resume_text) if DEGREE_RE.search(l) and degree_level(l)]
    if not jd_lines:
        return {"status": "not_stated", "jd_lines": [], "resume_lines": resume_edu[:3], "required_level": None, "resume_level": None,
                "fields_required": [], "fields_shown": [], "note": "The job description doesn't state an education requirement."}
    req = [lowest_degree_level(l) for l in jd_lines]
    req = [r for r in req if r]
    required = min(req, key=lambda r: r[0]) if req else None          # "Bachelor's or Master's" -> Bachelor's is enough
    have = [degree_level(l) for l in resume_edu]
    have = [h for h in have if h]
    best = max(have, key=lambda r: r[0]) if have else None
    f_req = sorted({f for l in jd_lines for f in _fields(l)})
    f_shown = sorted({f for l in resume_edu for f in _fields(l)} & set(f_req))
    if not best:
        status, note = "not_shown", "Your resume doesn't show a degree line CareerAI can read. If you have one, list it in an Education section."
    elif not required:
        status, note = "check", "The job description mentions education, but not a level CareerAI can compare. Check the wording yourself."
    elif best[0] >= required[0]:
        status = "met"
        note = f"Your resume lists a {best[1].lower()}, and the ad asks for at least a {required[1].lower()}."
        if f_req and not f_shown:
            status, note = "check", note + " The subject the ad names isn't visible in your education line, so check that it fits."
    else:
        status, note = "below", f"The ad asks for a {required[1].lower()}; your resume shows a {best[1].lower()}. Some employers accept equivalent experience, so read the ad closely."
    return {"status": status, "jd_lines": jd_lines, "resume_lines": resume_edu[:3], "required_level": required[1] if required else None,
            "resume_level": best[1] if best else None, "fields_required": f_req, "fields_shown": f_shown, "note": note}


# ------------------------------------------------------------------------------------------------ experience years
_RESUME_YEARS = re.compile(r"\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b(?:\s+of)?(?:\s+\w+){0,4}\s+experience\b|\bexperience\b[^.]{0,30}?\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b", re.I)


def compare_years(jd_years: list[dict], resume_text: str) -> dict:
    if not jd_years:
        return {"status": "not_stated", "jd": [], "resume_line": None, "resume_years": None,
                "note": "The job description doesn't ask for a number of years."}
    need = min(y["min"] for y in jd_years)
    m = _RESUME_YEARS.search(resume_text)
    line = None
    stated = None
    if m:
        stated = int(m.group(1) or m.group(2))
        start = resume_text.rfind("\n", 0, m.start()) + 1
        end = resume_text.find("\n", m.end())
        line = strip_bullet(resume_text[start:end if end != -1 else None])[:200]
    if need == 0:
        status, note = "met", "The ad is open to freshers (0 years)."
    elif stated is None:
        status, note = "not_stated", (f"The ad asks for {need}+ years. Your resume doesn't state a total, so make your job dates clear "
                                      "(month and year) or add the total to your summary if it is accurate.")
    elif stated >= need:
        status, note = "met", f"Your resume states {stated} years; the ad asks for {need}+."
    else:
        status, note = "below", f"Your resume states {stated} years; the ad asks for {need}+. Relevant internships and projects can still count, so mention them."
    return {"status": status, "jd": jd_years, "required_min": need, "resume_years": stated, "resume_line": line, "note": note}


# ------------------------------------------------------------------------------------------------ main comparison
Encoder = Callable[[list[str]], np.ndarray]


def compare(jd_text: str, resume_text: str, *, matcher: Any = None, encode: Encoder | None = None, analysis: dict | None = None) -> dict:
    """Compare one JD with one resume. `matcher` is the SkillMatcher (O*NET software names); `encode` the sentence model.
    Either may be None, in which case that part falls back to shared wording and says so in `method`."""
    jd = clean_text(jd_text)[:MAX_CHARS]
    resume = clean_text(resume_text)
    parsed = parse_jd(jd)

    # ---- tools named in the JD (O*NET software vocabulary)
    tools: list[dict] = []
    if matcher is not None:
        jd_sw = matcher.extract(jd)["onet_software"]
        res_sw = {s["name"]: s for s in matcher.extract(resume)["onet_software"]}
        seen_keys: set[str] = set()
        for s in jd_sw:
            if s["matched_text"] in seen_keys or len(tools) >= 25:
                continue      # O*NET lists near-duplicate names for one product ("Structure(d) query language SQL")
            seen_keys.add(s["matched_text"])
            ev = res_sw.get(s["name"]) or next((v for k, v in res_sw.items() if v["matched_text"] == s["matched_text"]), None)
            m = re.search(re.escape(s["matched_text"]), jd, re.I)
            tools.append({"name": s["name"], "label": m.group(0) if m else s["name"], "jd_text": s["matched_text"], "status": "shown" if ev else "not_shown",
                          "resume_line": ev["line"] if ev else None})
    tool_names_shown = {t["name"] for t in tools if t["status"] == "shown"}
    tool_keys_shown = {t["jd_text"] for t in tools if t["status"] == "shown"}

    # ---- requirement statements vs resume statements
    res_units = sentences(resume, min_words=4, max_items=120)
    activity = [u for u in res_units if is_activity_statement(u)]
    stmts = parsed["statements"]
    sims = None
    method = "sentence_model"
    if encode is not None and stmts and activity:
        try:
            a = encode([s["text"] for s in stmts])
            b = encode(activity)
            sims = a @ b.T
        except Exception:  # noqa: BLE001  model failed to load: fall back to shared wording
            sims = None
    if sims is None:
        method = "shared_wording"
    res_content = [_content(u) for u in activity]
    resume_lower = resume.lower()
    results = []
    for i, st in enumerate(stmts):
        entry: dict[str, Any] = {**st, "status": "not_shown", "evidence": None, "similarity": None, "tools": []}
        # named tools inside this statement
        if matcher is not None:
            by_key: dict[str, str] = {}
            for x in matcher.extract(st["text"])["onet_software"]:
                by_key.setdefault(x["matched_text"], x["name"])     # one entry per product as written in the ad
            entry["tools"] = list(by_key.values())
            if by_key:
                hit = [n for k, n in by_key.items() if k in tool_keys_shown]
                miss = [n for k, n in by_key.items() if k not in tool_keys_shown]
                if not miss:
                    entry.update(status="shown", evidence={"type": "named", "text": ", ".join(hit)})
                elif hit:
                    entry.update(status="partly", evidence={"type": "named", "text": ", ".join(hit), "missing": miss})
        best_j, best = None, 0.0
        if sims is not None:
            j = int(np.argmax(sims[i]))
            best_j, best = j, float(sims[i, j])
            if best >= TASK_CLOSE_MIN:
                kind = "shown"
            elif best >= TASK_EVIDENCE_MIN:
                kind = "related"
            else:
                kind = None
        else:
            words = _content(st["text"])
            kind = None
            if words and res_content:
                overlaps = [len(words & rc) / len(words) for rc in res_content]
                j = int(np.argmax(overlaps))
                best_j, best = j, overlaps[j]
                kind = "shown" if best >= 0.6 else "related" if best >= 0.35 else None
            if kind is None and words and len([w for w in words if w in resume_lower]) / len(words) >= 0.75 and len(words) <= 6:
                kind = "related"
        if kind and best_j is not None:
            better = entry["status"] == "not_shown" or (entry["status"] == "partly" and kind == "shown")
            if better:
                entry.update(status=kind, evidence={"type": "sentence" if sims is not None else "shared_wording", "text": activity[best_j]},
                             similarity=round(best, 3))
        results.append(entry)

    # ---- relevant experience: the resume statements behind "shown"/"related", strongest first, one per resume line
    seen = set()
    experience = []
    for r in sorted([r for r in results if r["evidence"] and r["evidence"]["type"] != "named"], key=lambda r: -(r["similarity"] or 0)):
        t = r["evidence"]["text"]
        if t in seen:
            continue
        seen.add(t)
        experience.append({"resume_text": t, "jd_text": r["text"], "similarity": r["similarity"],
                           "strength": "close" if r["status"] == "shown" else "related"})

    # ---- transferable strengths
    jd_l = jd.lower()
    strengths = []
    for name, (jd_rx, res_rx) in _STRENGTHS.items():
        if not re.search(jd_rx, jd_l):
            continue
        ev = next((u for u in activity if re.search(res_rx, u, re.I)), None)
        strengths.append({"name": name, "status": "shown" if ev else "not_shown", "resume_text": ev})

    education = compare_education(parsed["education"], resume)
    years = compare_years(parsed["years"], resume)

    counts = {
        "requirements": len(results),
        "shown": sum(r["status"] == "shown" for r in results),
        "partly": sum(r["status"] == "partly" for r in results),
        "related": sum(r["status"] == "related" for r in results),
        "not_shown": sum(r["status"] == "not_shown" for r in results),
        "required_not_shown": sum(r["status"] == "not_shown" and r["priority"] == "required" for r in results),
        "tools": len(tools),
        "tools_shown": len(tool_names_shown),
        "strengths": sum(s["status"] == "shown" for s in strengths),
    }

    improvements = _improvements(results, tools, education, years, strengths, analysis)
    interview = _interview(results, tools, strengths, experience)

    return {
        "title": parsed["title"],
        "counts": counts,
        "tools": tools,
        "requirements": results,
        "experience": experience[:8],
        "years": years,
        "education": education,
        "strengths": strengths,
        "improvements": improvements,
        "interview": interview,
        "method": method,
        "thresholds": {"close": TASK_CLOSE_MIN, "related": TASK_EVIDENCE_MIN},
        "dropped_statements": parsed["dropped_statements"],
        "notice": ("This compares wording in the job description with wording in your resume. It is not a hiring probability "
                   "or an ATS score. \"Not shown\" means CareerAI couldn't find it in your resume, not that you lack it."),
    }


def _short(t: str, n: int = 110) -> str:
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def _improvements(results, tools, education, years, strengths, analysis) -> list[dict]:
    out: list[tuple[int, dict]] = []
    missing_tools = [t for t in tools if t["status"] == "not_shown"]
    if missing_tools:
        names = ", ".join(t["name"] for t in missing_tools[:5])
        out.append((1, {"priority": "high", "area": "Tools",
                        "text": f"If you have used {names}, name them in the project or job line where you used them, not only in a skills list.",
                        "why": "The ad names these tools and your resume doesn't."}))
    for r in [r for r in results if r["status"] == "not_shown" and r["priority"] == "required"][:3]:
        out.append((2, {"priority": "high", "area": "Required",
                        "text": f"Not shown: “{_short(r['text'])}”. If you have done this, add one line saying what you did and the result.",
                        "why": "Listed as required in the ad."}))
    if education["status"] in ("not_shown", "check", "below"):
        out.append((2, {"priority": "high" if education["status"] == "not_shown" else "medium", "area": "Education",
                        "text": education["note"], "why": "The ad states an education requirement."}))
    if years["status"] in ("not_stated", "below"):
        out.append((3, {"priority": "medium", "area": "Experience", "text": years["note"], "why": "The ad asks for a number of years."}))
    for r in [r for r in results if r["status"] == "partly" and r["evidence"] and r["evidence"]["type"] == "named"][:2]:
        out.append((3, {"priority": "medium", "area": "Tools",
                        "text": f"\u201c{_short(r['text'], 90)}\u201d: your resume names {r['evidence']['text']} but not "
                                f"{', '.join(r['evidence'].get('missing', []))}. Add it where you used it, if you have.",
                        "why": "Only part of this requirement is shown."}))
    for r in [r for r in results if r["status"] in ("related", "partly") and r["evidence"] and r["evidence"]["type"] != "named"][:3]:
        ev = r["evidence"]["text"] if r["evidence"] else ""
        out.append((3, {"priority": "medium", "area": "Wording",
                        "text": f"Make the link clearer: your line “{_short(ev, 90)}” is only related to “{_short(r['text'], 90)}”. "
                                "Describe what you did in the ad's words, if that is accurate.",
                        "why": "Related wording is easy for a recruiter to miss."}))
    rewrites = {rw["original"]: rw for rw in ((analysis or {}).get("quality") or {}).get("rewrites", [])}
    for r in results:
        ev = (r["evidence"] or {}).get("text")
        if ev in rewrites:
            out.append((4, {"priority": "medium", "area": "Wording",
                            "text": f"This line supports a requirement but reads weakly: “{_short(ev, 90)}”. Suggested: “{rewrites[ev]['suggestion']}” "
                                    "(fill the brackets with your real numbers).",
                            "why": "From your resume review."}))
            rewrites.pop(ev)
    missing_strengths = [s["name"] for s in strengths if s["status"] == "not_shown"]
    if missing_strengths:
        out.append((4, {"priority": "low", "area": "Strengths",
                        "text": "The ad asks for " + ", ".join(missing_strengths[:3]).lower() + ". If you have an example, show it in a bullet with a result.",
                        "why": "No resume statement shows it yet."}))
    for r in [r for r in results if r["status"] == "not_shown" and r["priority"] == "preferred"][:2]:
        out.append((5, {"priority": "low", "area": "Preferred",
                        "text": f"Nice to have: “{_short(r['text'])}”. Mention it only if you have real experience with it.",
                        "why": "Listed as preferred, not required."}))
    out.sort(key=lambda x: x[0])
    return [o for _, o in out][:10]


def _interview(results, tools, strengths, experience) -> list[dict]:
    out = []
    for e in experience[:3]:
        out.append({"kind": "story", "text": f"Prepare a short example (situation, action, result) about “{_short(e['resume_text'], 100)}”. "
                                             f"It is your closest evidence for “{_short(e['jd_text'], 90)}”."})
    shown = [t["name"] for t in tools if t["status"] == "shown"][:4]
    if shown:
        out.append({"kind": "technical", "text": "Expect technical questions on " + ", ".join(shown) + ". Both the ad and your resume name them."})
    for r in [r for r in results if r["status"] == "not_shown" and r["priority"] in ("required", "general")][:2]:
        out.append({"kind": "gap", "text": f"You may be asked about “{_short(r['text'], 100)}”. Prepare an honest answer: "
                                           "any related work you've done, and how you would get up to speed."})
    missing = [t["name"] for t in tools if t["status"] == "not_shown"][:3]
    if missing:
        out.append({"kind": "gap", "text": "If asked about " + ", ".join(missing) + ", say plainly what you have and haven't used, and name similar tools you know."})
    s = [x["name"] for x in strengths if x["status"] == "shown"][:3]
    if s:
        out.append({"kind": "behavioural", "text": "Have one example ready for each strength the ad asks for and your resume shows: " + ", ".join(s).lower() + "."})
    out.append({"kind": "research", "text": "Read the company's own website and recent news before the interview, and prepare two questions about the role."})
    return out[:8]


# ------------------------------------------------------------------------------------------------ route
class JdMatchIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=60_000)


class JdError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


router = APIRouter(prefix="/api")


@router.post("/jd-match")
def jd_match(body: JdMatchIn):
    from . import embeddings
    from .analysis import get_matcher
    from .index import IndexUnavailable
    from .sessions import store

    s = store.get(body.session_id)
    if not s:
        raise JdError(404, "session_not_found", "This analysis session has expired or was cleared. Please start again.")
    if not s.get("analysis"):
        raise JdError(404, "analysis_not_found", "Run an analysis first.")
    jd = clean_text(body.text)
    n = len(jd.split())
    if n < MIN_WORDS:
        raise JdError(422, "jd_too_short", f"Paste the full job description (at least {MIN_WORDS} words). This text has {n}.")
    try:
        matcher = get_matcher()
    except IndexUnavailable:
        matcher = None
    try:
        embeddings.get_model()
        encode = embeddings.encode
    except embeddings.ModelUnavailable:
        encode = None
    return compare(jd, s.get("text") or "", matcher=matcher, encode=encode, analysis=s["analysis"])
