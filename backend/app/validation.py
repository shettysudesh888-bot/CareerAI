"""Explainable resume-content validation: ACCEPT, REVIEW or REJECT, with every contributing reason listed.

The rules are deliberately simple and transparent. They check whether the text looks like a resume
(sections, dates, contact details, skills), not how good the resume is. Freshers and unconventional
resumes pass when they show education, projects or skills instead of work history.
"""
from __future__ import annotations

import re

from .textutil import EMAIL_RE, PHONE_RE, YEAR_RE, lines, strip_bullet

SECTIONS = {
    "experience": r"(work |professional |relevant )?experience|employment( history)?|work history|career history|internships?",
    "education": r"education(al)?( background| qualifications?)?|academic( background| qualifications?)?|qualifications",
    "skills": r"(technical |professional |key |core )?skills|core competencies|competencies|technologies|tools|areas of expertise",
    "projects": r"(academic |key |personal )?projects?|project work|portfolio",
    "summary": r"(professional )?summary|profile|career objective|objective|about me",
    "certifications": r"certifications?|licen[sc]es?( (and|&) certifications?)?|credentials|courses|training",
    "achievements": r"achievements|accomplishments|awards|honou?rs|recognition",
    "volunteering": r"volunteer(ing)?( experience)?|extracurricular( activities)?|leadership",
}
HEAD_RE = {k: re.compile(rf"^\s*(?:{v})\s*:?\s*$", re.I) for k, v in SECTIONS.items()}
INLINE_HEAD_RE = {k: re.compile(rf"^\s*(?:{v})\s*:", re.I) for k, v in SECTIONS.items()}
# Compound headings such as "TECHNICAL SKILLS & COMPETENCIES" or "Education & Continuing Education":
# a short heading-shaped line (no sentence punctuation, mostly capitalised words) that CONTAINS a section keyword.
CONTAINS_HEAD_RE = {k: re.compile(rf"\b(?:{v})\b", re.I) for k, v in SECTIONS.items()}
_HEAD_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*")
_HEAD_CONNECTORS = {"and", "of", "the", "for", "in", "with", "to", "&"}


def is_heading_line(line: str) -> bool:
    """A short line shaped like a section heading (e.g. 'TECHNICAL SKILLS & COMPETENCIES', 'Education and Training:')."""
    s = line.strip().rstrip(":").strip()
    if not s or len(s) > 60 or re.search(r"[.!?;,]|\d{3,}|@", s):
        return False
    ws = _HEAD_WORD_RE.findall(s)
    if not 1 <= len(ws) <= 6:
        return False
    content = [w for w in ws if w.lower() not in _HEAD_CONNECTORS]
    return bool(content) and (s.isupper() or all(w[0].isupper() for w in content))


def section_of(line: str) -> str | None:
    """The resume section a heading line introduces, or None. Exact headings win over compound ones."""
    for k in SECTIONS:
        if HEAD_RE[k].match(line) or (len(line) < 60 and INLINE_HEAD_RE[k].match(line)):
            return k
    if is_heading_line(line):
        for k in SECTIONS:
            if CONTAINS_HEAD_RE[k].search(line):
                return k
    return None


def detect_sections(ls: list[str]) -> list[str]:
    """Section keys found in the given (bullet-stripped) lines, in SECTIONS order."""
    hit = {section_of(l) for l in ls}
    return [k for k in SECTIONS if k in hit]
DEGREE_RE = re.compile(r"\b(b\.?\s?(sc|tech|e|a|com|ba|bs)\b|bachelor|master|m\.?\s?(sc|tech|ba|s|a)\b|mba|ph\.?d|diploma|associate degree|"
                       r"high school|secondary school|university|college|institute|gpa|cgpa)", re.I)
ROLE_RE = re.compile(r"\b(intern|engineer|developer|analyst|manager|assistant|associate|teacher|nurse|designer|consultant|officer|"
                     r"specialist|technician|coordinator|accountant|executive|lead|administrator|supervisor|scientist|clerk|representative)\b", re.I)
NEGATIVE = {
    "cover_letter": (re.compile(r"\b(dear (hiring|sir|madam|recruit)|to whom it may concern|yours (sincerely|faithfully)|i am writing to apply)", re.I),
                     "Looks like a cover letter rather than a resume."),
    "invoice": (re.compile(r"\b(invoice (no|number|#)|amount due|bill to|subtotal|tax invoice|purchase order)\b", re.I),
                "Contains invoice or billing language."),
    "academic_paper": (re.compile(r"\b(abstract\b.*|et al\.|doi:|keywords:|in this paper we)", re.I),
                       "Contains academic-paper language (abstract, citations)."),
    "placeholder": (re.compile(r"lorem ipsum|dolor sit amet|\[your name\]|your name here", re.I),
                    "Contains template placeholder text (e.g. 'Lorem ipsum')."),
}


def _reason(code, message, effect, points=0):
    return {"code": code, "message": message, "effect": effect, "points": points}


def validate(text: str, onet_skill_hits: int = 0) -> dict:
    t = text or ""
    # Resume headings are often Markdown headings ("## Skills") in pasted text.
    ls = [strip_bullet(line) for line in lines(t)]
    words = t.split()
    n = len(words)
    reasons, points, hard = [], 0, None
    nonspace = [c for c in t if not c.isspace()]
    letters = sum(c.isalpha() for c in nonspace)
    alpha_ratio = letters / max(len(nonspace), 1)
    ascii_letters = sum(c.isascii() for c in nonspace if c.isalpha())

    if n < 30:
        hard = _reason("too_short", f"Only {n} word{'' if n == 1 else 's'} of text. A resume needs enough content to analyse (at least 30 words; 120+ recommended).", "reject")
    elif alpha_ratio < 0.55:
        hard = _reason("garbled", f"Only {alpha_ratio:.0%} of characters are letters; the text looks garbled or non-textual.", "reject")
    code_like = sum(1 for l in ls if re.search(r"[{};]\s*$|^\s*(def|class|import|function|public|var|let|const)\b", l))
    if ls and code_like / len(ls) > 0.3:
        hard = _reason("source_code", "The text looks like program source code, not a resume.", "reject")
    for key, (rx, msg) in NEGATIVE.items():
        if rx.search(t):
            if key == "placeholder":
                hard = hard or _reason(key, msg, "reject")
            else:
                reasons.append(_reason(key, msg, "concern", -2 if key != "academic_paper" else -1))
                points += -2 if key != "academic_paper" else -1

    found = detect_sections(ls)
    sec_pts = min(len(found), 4)
    points += sec_pts
    if found:
        reasons.append(_reason("sections", f"Resume sections found: {', '.join(found)}.", "supports", sec_pts))
    else:
        reasons.append(_reason("no_sections", "No standard resume section headings found (e.g. Experience, Education, Skills, Projects).", "concern", 0))

    if EMAIL_RE.search(t) or PHONE_RE.search(t):
        points += 1
        reasons.append(_reason("contact", "Contact details are present (they are not stored and are removed before scoring).", "supports", 1))
    years = YEAR_RE.findall(t)
    if years:
        points += 1
        reasons.append(_reason("dates", f"{len(years)} date reference(s) found (study or employment periods).", "supports", 1))
    if DEGREE_RE.search(t):
        points += 1
        reasons.append(_reason("education_terms", "Education or qualification terms found.", "supports", 1))
    roles = len(ROLE_RE.findall(t))
    if roles:
        points += 1
        reasons.append(_reason("role_terms", f"Job or role titles mentioned ({roles}).", "supports", 1))
    if onet_skill_hits:
        p = 2 if onet_skill_hits >= 3 else 1
        points += p
        reasons.append(_reason("skills", f"{onet_skill_hits} skill or tool name(s) recognised from the O*NET vocabulary.", "supports", p))
    if 30 <= n < 120:
        points -= 1
        reasons.append(_reason("short", f"The text is short ({n} words); results may be less reliable.", "concern", -1))
    if n > 3000:
        reasons.append(_reason("long", f"The text is very long ({n} words). Check that only the resume was included.", "concern", 0))
    if letters and ascii_letters / letters < 0.85:
        points -= 1
        reasons.append(_reason("language", "Much of the text is not in the Latin alphabet. CareerAI analyses English resumes only.", "concern", -1))

    if hard:
        decision = "REJECT"
        reasons.insert(0, hard)
    elif points >= 5 and not any(r["code"] in ("cover_letter", "invoice") for r in reasons):
        decision = "ACCEPT"
    elif points >= 2:
        decision = "REVIEW"
    else:
        decision = "REJECT"
        reasons.insert(0, _reason("not_resume", "Too few resume characteristics were found to analyse this text as a resume.", "reject"))
    summary = {
        "ACCEPT": "This looks like a resume. You can continue.",
        "REVIEW": "This may be a resume, but some signals are weak or unusual. Check the extracted text and confirm to continue.",
        "REJECT": "This does not look like a resume that can be analysed. See the reasons below.",
    }[decision]
    return {"decision": decision, "summary": summary, "points": points, "reasons": reasons,
            "stats": {"words": n, "lines": len(ls), "sections": found, "letter_ratio": round(alpha_ratio, 3)},
            "method": "Rule-based checks (sections, dates, contact, education and role terms, recognised skills, negative patterns). "
                      "ACCEPT needs 5+ points and no cover-letter or invoice signal; REVIEW 2-4 points; otherwise REJECT."}
