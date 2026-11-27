"""Explainable resume-quality assessment and wording suggestions.

The 0-100 score is an INTERNAL HEURISTIC made of five transparent 0-20 dimensions. It is not an ATS score,
not a recruiter rating and not a hiring probability. Wording suggestions only restructure the user's own
sentences; any missing fact is left as a bracketed placeholder for the user to fill in, never invented.
"""
from __future__ import annotations

import re

from .textutil import BULLET_RE, EMAIL_RE, PHONE_RE, YEAR_RE, lines, sentences, strip_bullet, words
from .validation import detect_sections, section_of

ACTION_VERBS = set("""achieved administered advised analyzed analysed applied architected arranged assessed assisted audited authored automated
balanced built calculated championed coached collaborated compiled completed composed conducted configured consolidated constructed
consulted contributed coordinated created cut debugged decreased defined delivered deployed designed developed devised diagnosed directed
documented drafted drove edited educated eliminated enabled engineered enhanced established evaluated examined executed expanded facilitated
forecast formulated founded generated guided handled identified implemented improved increased initiated inspected installed instructed
integrated interviewed introduced investigated launched led maintained managed mentored migrated modeled modelled monitored negotiated
operated optimized optimised organized organised oversaw performed piloted planned prepared presented prioritized processed produced
programmed promoted proposed published raised recommended reconciled recruited redesigned reduced refactored reorganized reported
represented researched resolved restructured reviewed revised scheduled secured served simplified solved spearheaded standardized
streamlined strengthened supervised supported surveyed taught tested trained transformed translated treated troubleshot tutored updated
upgraded validated verified volunteered won wrote""".split())
WEAK = re.compile(r"^(i\s+)?(was\s+)?(responsible for|in charge of|worked on|working on|helped (to )?|assisted (in|with)|duties included|tasks included|involved in)\s*", re.I)
GERUND_PAST = {"managing": "Managed", "developing": "Developed", "handling": "Handled", "creating": "Created", "maintaining": "Maintained",
               "coordinating": "Coordinated", "preparing": "Prepared", "leading": "Led", "building": "Built", "designing": "Designed",
               "writing": "Wrote", "testing": "Tested", "teaching": "Taught", "supporting": "Supported", "analyzing": "Analyzed",
               "analysing": "Analysed", "monitoring": "Monitored", "conducting": "Conducted", "overseeing": "Oversaw", "running": "Ran",
               "making": "Made", "providing": "Provided", "planning": "Planned", "organizing": "Organized", "organising": "Organised",
               "training": "Trained", "supervising": "Supervised", "reviewing": "Reviewed", "implementing": "Implemented",
               "improving": "Improved", "processing": "Processed", "delivering": "Delivered", "tracking": "Tracked", "reporting": "Reported",
               "drafting": "Drafted", "researching": "Researched", "administering": "Administered", "documenting": "Documented",
               "assessing": "Assessed", "evaluating": "Evaluated", "configuring": "Configured", "deploying": "Deployed", "debugging": "Debugged",
               "installing": "Installed", "updating": "Updated", "reconciling": "Reconciled", "auditing": "Audited", "inspecting": "Inspected",
               "presenting": "Presented", "mentoring": "Mentored", "scheduling": "Scheduled", "resolving": "Resolved", "producing": "Produced"}
QUANT = re.compile(r"\d|%|\$|₹|€|£|\b(one|two|three|four|five|six|seven|eight|nine|ten|twelve|hundred|thousand|million|dozen)\b", re.I)
FIRST_PERSON = re.compile(r"\b(i|me|my|mine|myself)\b", re.I)
SCORE_DISCLAIMER = ("Internal heuristic score calculated by CareerAI from the five dimensions below. It is not an ATS (applicant tracking "
                    "system) score, not a recruiter rating and not a hiring probability.")


def _sections(ls):
    return detect_sections([strip_bullet(l) for l in ls])


def _content_lines(ls):
    """Lines that are statements (bullets or sentences of 5+ words), excluding headings."""
    out = []
    for l in ls:
        s = strip_bullet(l)
        if len(s.split()) >= 5 and not section_of(s):
            out.append((l, s))
    return out


def assess(text: str, onet_skills_found: int, listed_skills: int, skills_in_context: int) -> dict:
    ls = lines(text)
    found = _sections(ls)
    content = _content_lines(ls)
    bullets = [s for l, s in content if BULLET_RE.match(l)]
    stmt = [s for _, s in content]
    first_words = [re.sub(r"[^a-z]", "", s.split()[0].lower()) for s in stmt if s.split()]
    action = sum(w in ACTION_VERBS for w in first_words)
    quant = sum(bool(QUANT.search(s)) for s in stmt)
    weak = [s for s in stmt if WEAK.match(s)]
    fp = sum(len(FIRST_PERSON.findall(s)) for s in stmt)
    ws = words(text)
    sents = sentences(text, min_words=3, max_items=400)
    avg_len = (sum(len(s.split()) for s in sents) / len(sents)) if sents else 0
    long_lines = sum(len(s.split()) > 40 for s in stmt)
    dims = []

    # 1 structure
    core = [s for s in ("experience", "projects", "education", "skills") if s in found]
    score = min(20, 4 * len(core) + (2 if "summary" in found else 0) + (2 if bullets else 0))
    f, sug = [f"Sections found: {', '.join(found) or 'none'}."], []
    if "experience" not in found and "projects" not in found:
        sug.append("Add an Experience or Projects section; it is where most evidence for a career match comes from.")
    if "skills" not in found:
        sug.append("Add a Skills section listing the tools, software and methods you actually use.")
    if "education" not in found:
        sug.append("Add an Education section (degree, institution, years).")
    if not bullets:
        sug.append("Use bullet points for responsibilities and results so they are easy to scan.")
    dims.append({"key": "structure", "name": "Structure", "score": score, "max": 20, "findings": f, "suggestions": sug})

    # 2 completeness
    has_contact = bool(EMAIL_RE.search(text) or PHONE_RE.search(text))
    has_dates = bool(YEAR_RE.search(text))
    # Contact availability is useful operationally but is not substantive resume
    # quality.  Keep it as a separate finding so a CV is not rewarded for PII.
    score = (7 if has_dates else 0) + (7 if "education" in found else 0) + min(6, listed_skills // 2 + (2 if onet_skills_found else 0))
    f = [f"Contact details {'present' if has_contact else 'not found'}.", f"Dates {'present' if has_dates else 'not found'}.",
         f"{listed_skills} item(s) listed under a skills heading; {onet_skills_found} recognised O*NET tool or software name(s)."]
    sug = []
    if not has_contact:
        f.append("Contact information is separate from this quality score.")
        sug.append("For an application-ready copy, include a professional contact method. CareerAI removes it before matching and does not store it.")
    if not has_dates:
        sug.append("Add dates (month and year) for education and each role or project.")
    if listed_skills < 6:
        sug.append("List more of the specific tools and methods you have used, in a dedicated Skills section.")
    dims.append({"key": "completeness", "name": "Completeness", "score": min(score, 20), "max": 20, "findings": f, "suggestions": sug})

    # 3 readability
    score = 20
    f = [f"Sentences average {avg_len:.0f} words." if sents else "No full sentences detected."]
    sug = []
    if avg_len > 28:
        score -= 6; sug.append("Shorten long sentences; aim for one idea per bullet (about 10-25 words).")
    if long_lines:
        score -= min(6, 2 * long_lines); f.append(f"{long_lines} line(s) longer than 40 words."); sug.append("Split very long lines into separate bullets.")
    if fp > 3:
        score -= 4; f.append(f"First-person words used {fp} times."); sug.append("Drop 'I' and 'my' in bullets; start with the action instead.")
    if len(ws) < 150:
        score -= 6; f.append(f"Only {len(ws)} words in total."); sug.append("Add more detail about what you did, how and with what result.")
    elif len(ws) > 1200:
        score -= 4; f.append(f"{len(ws)} words in total (long)."); sug.append("Keep the resume focused: remove older or less relevant detail.")
    dims.append({"key": "readability", "name": "Readability", "score": max(score, 0), "max": 20, "findings": f, "suggestions": sug})

    # 4 evidence quality
    score = min(8, onet_skills_found * 2) + min(8, skills_in_context * 2) + (4 if len(stmt) >= 6 else 2 if stmt else 0)
    f = [f"{skills_in_context} recognised skill(s) appear in experience or project sentences, not only in a list.",
         f"{len(stmt)} descriptive statement(s) found."]
    sug = []
    if skills_in_context < 3:
        sug.append("Show skills in use: mention the tool or method inside the bullet that describes the work it was used for.")
    if len(stmt) < 6:
        sug.append("Describe more of your work, study or project activities in full sentences or bullets.")
    dims.append({"key": "evidence", "name": "Evidence quality", "score": min(score, 20), "max": 20, "findings": f, "suggestions": sug})

    # 5 achievements
    n = max(len(stmt), 1)
    score = round(10 * min(1.0, action / n / 0.6) + 10 * min(1.0, quant / n / 0.4)) if stmt else 0
    f = [f"{action} of {len(stmt)} statements start with an action verb.", f"{quant} of {len(stmt)} statements include a number, amount or scale.",
         f"{len(weak)} statement(s) start with weak phrasing (e.g. 'Responsible for', 'Worked on')."]
    sug = []
    if stmt and action / n < 0.5:
        sug.append("Start bullets with a verb that says what you did (e.g. Built, Analyzed, Taught, Reconciled).")
    if stmt and quant / n < 0.3:
        sug.append("Where you know them, add facts about scale or results (how many, how often, what changed). Never estimate figures you cannot support.")
    if weak:
        sug.append("Replace 'Responsible for' and 'Worked on' with the action itself. See the wording suggestions.")
    dims.append({"key": "achievements", "name": "Achievement descriptions", "score": min(score, 20), "max": 20, "findings": f, "suggestions": sug})

    total = sum(d["score"] for d in dims)
    label = "Strong" if total >= 80 else "Good" if total >= 65 else "Fair" if total >= 45 else "Needs work"
    return {"score": total, "max": 100, "label": label, "dimensions": dims, "disclaimer": SCORE_DISCLAIMER,
            "rewrites": rewrite_suggestions(stmt), "stats": {"statements": len(stmt), "action_verb_starts": action, "quantified": quant, "weak": len(weak)}}


METRIC_PLACEHOLDER = "[add a measurable result, e.g. [X%] faster, [N] users or [$X] saved, only if accurate]"


def _first_word(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.split()[0].lower()) if s.split() else ""


def _rewrite(s: str) -> tuple[str, list[str], str] | None:
    """One wording suggestion for a statement, or None. Returns (suggestion, reasons, kind).

    Never adds facts: anything the user must supply (numbers, scale, results) is a bracketed placeholder."""
    why, out, kind = [], s.strip().rstrip("."), ""
    m = WEAK.match(out)
    if m:
        # "Assisted" is an important responsibility qualifier. Turning it into
        # "Managed" would fabricate seniority, so leave it for the user to edit.
        if "assisted" in m.group(0).lower():
            return None
        kind = "weak_opening"
        rest = out[m.end():].strip()
        first = rest.split()[0].lower() if rest.split() else ""
        if first in GERUND_PAST:
            out = GERUND_PAST[first] + rest[len(first):]
            why.append(f"Starts with the action ('{GERUND_PAST[first]}') instead of '{m.group(0).strip()}'.")
        elif m.group(3) and m.group(3).lower().startswith(("worked on", "working on")):
            out = "Contributed to " + rest
            why.append("Replaces 'Worked on' with a clearer description of your part. Use a more specific verb if one is accurate.")
        else:
            out = rest[:1].upper() + rest[1:]
            why.append(f"Removes the passive opening '{m.group(0).strip()}'. Start with the specific action you took.")
    elif re.match(r"^i\s+", out, re.I):
        kind = "first_person"
        out = out[2:].strip()
        out = out[:1].upper() + out[1:]
        why.append("Drops the first-person 'I' that resumes usually omit.")
    elif _first_word(out) in GERUND_PAST:
        kind = "tense"
        first = out.split()[0]
        out = GERUND_PAST[_first_word(out)] + out[len(first):]
        why.append("Uses a past-tense action verb, which reads as a completed achievement.")
    elif _first_word(out) in ACTION_VERBS and not QUANT.search(out) and len(out.split()) >= 6:
        kind = "missing_result"
        why.append("Already starts with a strong action verb, but says nothing about scale or result.")
    if not why:
        return None
    if not QUANT.search(out):
        out += " " + METRIC_PLACEHOLDER
        if kind != "missing_result":
            why.append("No scale or result is mentioned; add one only if you can support it.")
        else:
            why.append("Fill in the placeholder with a real figure, or delete it if you do not have one.")
    return (out + ("" if out.endswith("]") else "."), why, kind)


def rewrite_suggestions(statements: list[str], limit: int = 8) -> list[dict]:
    """Weak openings and tense fixes first, then action statements that lack a result (at most 2 of those)."""
    found = []
    for s in statements:
        r = _rewrite(s)
        if r:
            found.append({"original": s, "suggestion": r[0], "why": r[1], "kind": r[2]})
    primary = [x for x in found if x["kind"] != "missing_result"]
    secondary = [x for x in found if x["kind"] == "missing_result"][:2]
    return (primary + secondary)[:limit]
