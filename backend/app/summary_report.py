"""One-page career snapshot PDF (ReportLab canvas), styled like the "Sapphire" web UI.

Shows the strongest match, key numbers, the top careers and the skill gaps for one career on a single A4 page.
The multi-page report in report.py is unchanged; this module only reads the stored analysis.
"""
from __future__ import annotations

import io
import time

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as rl_canvas

# Sapphire tokens (frontend/src/styles/tokens.css)
INK = colors.HexColor("#0F172A")
INK2 = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
RULE = colors.HexColor("#E2E8F0")
PAPER = colors.HexColor("#F4F6FB")
ACCENT = colors.HexColor("#1D4ED8")
ACCENT_WASH = colors.HexColor("#EEF3FF")
ACCENT_LINE = colors.HexColor("#C7D6FE")
HERO_A = colors.HexColor("#0B1A46")
HERO_B = colors.HexColor("#1D3FB8")
EV, EV_BG, EV_LINE = colors.HexColor("#047857"), colors.HexColor("#ECFDF5"), colors.HexColor("#A7F3D0")
NC, NC_BG, NC_LINE = colors.HexColor("#B45309"), colors.HexColor("#FFFBEB"), colors.HexColor("#FDE68A")
NF, NF_BG, NF_LINE = colors.HexColor("#475569"), colors.HexColor("#F1F5F9"), colors.HexColor("#CBD5E1")
VIOLET, VIOLET_BG = colors.HexColor("#6D28D9"), colors.HexColor("#F5F3FF")
SKY, SKY_BG = colors.HexColor("#0369A1"), colors.HexColor("#F0F9FF")
WHITE = colors.white

R, B = "Helvetica", "Helvetica-Bold"
PW, PH = A4
M = 16 * mm  # page margin
CW = PW - 2 * M  # content width

STRENGTH = {
    "strong": ("Strong foundation", "Strong", EV, EV_BG),
    "moderate": ("Moderate alignment", "Moderate", ACCENT, ACCENT_WASH),
    "weak": ("Exploratory match", "Exploratory", NF, NF_BG),
    "unknown": ("Target career", "Target", NF, NF_BG),
}
STAGE = {"fresher": "Student or fresher", "early": "Early career", "experienced": "Experienced", "career_change": "Changing careers"}
_REPL = {"↔": "<->", "→": "->", "–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"', "≤": "<=", "≥": ">=", "₹": "INR ", "…": "..."}


def _c(s) -> str:
    """Plain text safe for the built-in Helvetica (cp1252) fonts."""
    s = "" if s is None else str(s)
    for a, b in _REPL.items():
        s = s.replace(a, b)
    return s.encode("cp1252", errors="replace").decode("cp1252")


def _short(t: str) -> str:
    import re
    t = re.sub(r",\s*(Except|Including)\b.*$", "", t or "", flags=re.I)
    return re.sub(r",\s*All Other$", "", t, flags=re.I).strip()


def _fit(cv, text: str, font: str, size: float, width: float) -> str:
    """Truncate one line with an ellipsis so it fits the width."""
    text = _c(text)
    if cv.stringWidth(text, font, size) <= width:
        return text
    while text and cv.stringWidth(text + "...", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "..."


def _para(cv, text, x, y, width, font=R, size=9, leading=None, color=INK2, max_lines=None) -> float:
    """Draw wrapped text from baseline y downwards; returns the y below the last line."""
    leading = leading or size * 1.38
    lines = simpleSplit(_c(text), font, size, width)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = _fit(cv, lines[-1] + " ...", font, size, width)
    cv.setFont(font, size)
    cv.setFillColor(color)
    for ln in lines:
        cv.drawString(x, y, ln)
        y -= leading
    return y


def _pill(cv, x, y, text, fg, bg, line=None, size=7.6, pad=5.5, h=14, dot=False) -> float:
    """Rounded chip with baseline-centred text; returns its width."""
    text = _c(text)
    tw = cv.stringWidth(text, B if not dot else R, size)
    w = tw + 2 * pad + (8 if dot else 0)
    cv.setFillColor(bg)
    cv.setStrokeColor(line or bg)
    cv.setLineWidth(0.6)
    cv.roundRect(x, y, w, h, h / 2, stroke=1, fill=1)
    tx = x + pad
    if dot:
        cv.setFillColor(fg)
        cv.circle(tx + 2.4, y + h / 2, 2.2, stroke=0, fill=1)
        tx += 8
    cv.setFillColor(fg)
    cv.setFont(B if not dot else R, size)
    cv.drawString(tx, y + (h - size) / 2 + 1.4, text)
    return w


def _bar(cv, x, y, w, value, maxv, fg, bg=RULE, h=5):
    cv.setFillColor(bg)
    cv.roundRect(x, y, w, h, h / 2, stroke=0, fill=1)
    frac = 0 if not maxv else max(0.0, min(1.0, value / maxv))
    if frac > 0:
        cv.setFillColor(fg)
        cv.roundRect(x, y, max(h, w * frac), h, h / 2, stroke=0, fill=1)


def _card(cv, x, y, w, h, fill=WHITE, stroke=RULE, r=8):
    cv.setFillColor(fill)
    cv.setStrokeColor(stroke)
    cv.setLineWidth(0.7)
    cv.roundRect(x, y, w, h, r, stroke=1, fill=1)


def _section(cv, x, y, title, sub=None) -> float:
    cv.setFillColor(ACCENT)
    cv.roundRect(x, y - 1, 3, 11, 1.5, stroke=0, fill=1)
    cv.setFillColor(INK)
    cv.setFont(B, 11.5)
    cv.drawString(x + 9, y, _c(title))
    if sub:
        cv.setFillColor(MUTED)
        cv.setFont(R, 8)
        cv.drawRightString(x + CW, y + 0.5, _c(sub))
    return y - 16


def _icon(cv, kind, cx, cy, color):
    """Small vector glyphs for the KPI tiles (no icon fonts needed)."""
    cv.setStrokeColor(color)
    cv.setFillColor(color)
    cv.setLineWidth(1.3)
    cv.setLineCap(1)
    if kind == "gauge":
        cv.arc(cx - 5.5, cy - 5.5, cx + 5.5, cy + 5.5, 0, 180)
        cv.line(cx, cy - 1, cx + 3.6, cy + 3.2)
        cv.circle(cx, cy - 1, 1.1, stroke=0, fill=1)
    elif kind == "check":
        cv.circle(cx, cy, 5.6, stroke=1, fill=0)
        p = cv.beginPath(); p.moveTo(cx - 2.6, cy); p.lineTo(cx - 0.6, cy - 2.1); p.lineTo(cx + 2.9, cy + 2.2)
        cv.drawPath(p, stroke=1, fill=0)
    elif kind == "doc":
        cv.roundRect(cx - 4.2, cy - 5.6, 8.4, 11.2, 1.4, stroke=1, fill=0)
        for dy in (2.2, -0.4, -3):
            cv.line(cx - 2.2, cy + dy, cx + 2.2, cy + dy)
    elif kind == "cap":
        p = cv.beginPath(); p.moveTo(cx - 6, cy + 1); p.lineTo(cx, cy + 4); p.lineTo(cx + 6, cy + 1); p.lineTo(cx, cy - 2); p.close()
        cv.drawPath(p, stroke=1, fill=0)
        cv.line(cx - 3.4, cy - 0.4, cx - 3.4, cy - 3.6)
        cv.arc(cx - 3.4, cy - 5.6, cx + 3.4, cy - 1.6, 180, 180)
    cv.setLineCap(0)


def _gaps(career: dict, limit: int):
    """Skills to build: not found first, then not confirmed; hot / in-demand and higher importance first."""
    items = [i for i in career["requirements"]["items"] if i["status"] != "evidenced"]
    items.sort(key=lambda i: (i["status"] != "not_found", not (i.get("hot") or i.get("in_demand")), -(i.get("importance") or 0)))
    return items[:limit]


def _shown(career: dict, limit: int):
    items = [i for i in career["requirements"]["items"] if i["status"] == "evidenced"]
    items.sort(key=lambda i: (not (i.get("hot") or i.get("in_demand")), -(i.get("importance") or 0)))
    return items[:limit]


def _chip_flow(cv, x, y, width, names, fg, bg, line, max_rows) -> float:
    """Lay chips out left to right, wrapping; returns the y below the last row."""
    cx, row, h, gap = x, 0, 15, 4
    more_w = cv.stringWidth("+00 more", B, 7.6) + 11
    for k, n in enumerate(names):
        label = _fit(cv, n, B, 7.6, width - 12)
        w = cv.stringWidth(label, B, 7.6) + 11
        last_row = row == max_rows - 1
        need = w + (more_w + gap if last_row and k < len(names) - 1 else 0)
        if cx + need > x + width and cx > x:
            if last_row:
                _pill(cv, cx, y - row * (h + gap), f"+{len(names) - k} more", MUTED, WHITE, RULE, h=h)
                break
            row += 1
            cx = x
        _pill(cv, cx, y - row * (h + gap), label, fg, bg, line, h=h)
        cx += w + gap
    return y - (row + 1) * (h + gap)


def build_summary_pdf(analysis: dict, selected_code: str | None = None, *, target_careers: dict | None = None,
                      source: dict | None = None) -> bytes:
    buf = io.BytesIO()
    cv = rl_canvas.Canvas(buf, pagesize=A4)
    cv.setTitle("CareerAI career snapshot")
    cv.setAuthor("CareerAI")
    cv.setSubject("One-page summary of a resume-based career analysis")

    careers = analysis["careers"]
    top = careers[0]
    pool = {c["code"]: c for c in careers}
    pool.update(target_careers or {})
    focus = pool.get(selected_code or "") or top
    prefs = analysis.get("preferences") or {}
    quality = analysis.get("quality") or {}
    n_occ = analysis["catalog"].get("occupations") or (analysis["catalog"].get("counts") or {}).get("occupations") or 0

    cv.setFillColor(PAPER)
    cv.rect(0, 0, PW, PH, stroke=0, fill=1)

    # ---------------------------------------------------------------- hero band (navy -> sapphire gradient)
    hero_h = 66 * mm
    cv.saveState()
    p = cv.beginPath()
    p.rect(0, PH - hero_h, PW, hero_h)
    cv.clipPath(p, stroke=0, fill=0)
    cv.linearGradient(0, PH, PW, PH - hero_h, (HERO_A, HERO_B), extend=False)
    cv.setFillColor(colors.Color(1, 1, 1, alpha=0.05))
    cv.circle(PW - 18 * mm, PH - 8 * mm, 46 * mm, stroke=0, fill=1)
    cv.circle(PW - 52 * mm, PH - hero_h - 6 * mm, 30 * mm, stroke=0, fill=1)
    cv.restoreState()

    y = PH - 14 * mm
    # brand mark
    cv.setFillColor(WHITE)
    cv.roundRect(M, y - 3, 15, 15, 4, stroke=0, fill=1)
    cv.setFillColor(ACCENT)
    cv.setFont(B, 9)
    cv.drawCentredString(M + 7.5, y + 1.6, "C")
    cv.setFillColor(WHITE)
    cv.setFont(B, 12)
    cv.drawString(M + 21, y + 1, "CareerAI")
    cv.setFont(R, 8.5)
    cv.setFillColor(colors.HexColor("#C7D6FE"))
    cv.drawRightString(PW - M, y + 5, "Career snapshot")
    cv.drawRightString(PW - M, y - 5, _c(time.strftime("%d %B %Y")))

    y -= 22
    cv.setFont(B, 8)
    cv.setFillColor(colors.HexColor("#93B4FD"))
    cv.drawString(M, y, "YOUR STRONGEST MATCH")
    y -= 24
    cv.setFillColor(WHITE)
    cv.setFont(B, 23)
    cv.drawString(M, y, _fit(cv, _short(top["title"]), B, 23, CW - 40 * mm))
    st = STRENGTH.get(top.get("strength"), STRENGTH["unknown"])
    title_w = cv.stringWidth(_fit(cv, _short(top["title"]), B, 23, CW - 40 * mm), B, 23)
    _pill(cv, M + title_w + 10, y - 1, st[0], WHITE, colors.Color(1, 1, 1, alpha=0.14), colors.Color(1, 1, 1, alpha=0.3), h=16)
    y -= 17
    meaning = (f"Your resume's wording is closest to this occupation out of {n_occ:,} O*NET occupations. "
               f"It shows {top['requirements']['evidenced']} of {top['requirements']['listed']} requirements O*NET lists for it.")
    y = _para(cv, meaning, M, y, CW - 25 * mm, size=9.2, color=colors.HexColor("#DBE5FF"), max_lines=2)

    # profile line
    bits = [STAGE.get(prefs.get("experience_stage") or ""), prefs.get("location") or None]
    if source and source.get("filename"):
        bits.append(source["filename"])
    words = ((analysis.get("validation") or {}).get("stats") or {}).get("words")
    if words:
        bits.append(f"{words:,} words")
    profile = "  |  ".join(b for b in bits if b)
    if profile:
        cv.setFont(R, 7.8)
        cv.setFillColor(colors.HexColor("#A9BCF5"))
        cv.drawString(M, y - 3, _fit(cv, "Profile: " + profile, R, 7.8, CW))

    # ---------------------------------------------------------------- KPI tiles (overlap the hero edge)
    tiles_h = 27 * mm
    ty = PH - hero_h - tiles_h + 10 * mm
    gap = 4 * mm
    tw = (CW - 3 * gap) / 4
    fst = STRENGTH.get(focus.get("strength"), STRENGTH["unknown"])
    req = focus["requirements"]
    jz = focus.get("job_zone") or {}
    tiles = [
        ("gauge", fst[2], fst[3], "Match strength", fst[1], "",
         f"Text similarity {focus['semantic_similarity']:.2f} (0 to 1)" if focus.get("semantic_similarity") is not None else "Similarity of wording", None),
        ("check", EV, EV_BG, "Requirements shown", str(req["evidenced"]), f"/ {req['listed']}", "Named or described in resume",
         (req["evidenced"], req["listed"])),
        ("doc", VIOLET, VIOLET_BG, "Resume quality", str(quality.get("score", "-")), f"/ {quality.get('max', 100)}",
         quality.get("label") or "Internal heuristic", (quality.get("score") or 0, quality.get("max") or 100)),
        ("cap", SKY, SKY_BG, "Preparation", str(jz.get("zone", "-")), "/ 5" if jz else "",
         _short_zone(jz.get("name")).replace(" needed", "") if jz else "No Job Zone in O*NET", None),
    ]
    for i, (ic, fg, bg, label, value, unit, sub, meter) in enumerate(tiles):
        x = M + i * (tw + gap)
        cv.setFillColor(colors.Color(0.06, 0.09, 0.16, alpha=0.06))
        cv.roundRect(x, ty - 1.6, tw, tiles_h, 9, stroke=0, fill=1)
        _card(cv, x, ty, tw, tiles_h, r=9)
        cv.setFillColor(bg)
        cv.roundRect(x + 9, ty + tiles_h - 27, 19, 19, 5, stroke=0, fill=1)
        _icon(cv, ic, x + 18.5, ty + tiles_h - 17.5, fg)
        cv.setFont(R, 7.6)
        cv.setFillColor(MUTED)
        cv.drawString(x + 33, ty + tiles_h - 20, _fit(cv, label, R, 7.6, tw - 40))
        cv.setFillColor(INK if value != "-" else MUTED)
        vsize = 17 if not unit and not value.isdigit() else 21
        cv.setFont(B, vsize)
        cv.drawString(x + 10, ty + 24, value)
        if unit:
            cv.setFont(R, 9)
            cv.setFillColor(MUTED)
            cv.drawString(x + 12 + cv.stringWidth(value, B, vsize), ty + 24, unit)
        if meter:
            _bar(cv, x + 10, ty + 17, tw - 20, meter[0], meter[1], fg, h=4)
        cv.setFont(R, 7)
        cv.setFillColor(MUTED)
        cv.drawString(x + 10, ty + 7, _fit(cv, sub, R, 7, tw - 20))

    focus_note = f"Key numbers for {_short(focus['title'])}" + (" (target career)" if focus.get("target_career") or focus.get("rank") == 0 else "")
    cv.setFont(R, 7.4)
    cv.setFillColor(MUTED)
    cv.drawString(M, ty - 11, _fit(cv, focus_note, R, 7.4, CW))

    # ---------------------------------------------------------------- top careers
    y = ty - 28
    y = _section(cv, M, y, "Top career matches", f"Ranked across {n_occ:,} O*NET occupations")
    row_h = 16.5 * mm
    rows = careers[:3]
    _card(cv, M, y - row_h * len(rows) + 4, CW, row_h * len(rows), r=9)
    for i, c in enumerate(rows):
        ry = y - (i + 1) * row_h + 4
        if c["code"] == focus["code"]:
            cv.setFillColor(ACCENT_WASH)
            if i == 0:
                cv.roundRect(M + 0.7, ry + 0.4, CW - 1.4, row_h - 1, 8, stroke=0, fill=1)
            else:
                cv.rect(M + 0.7, ry + 0.4, CW - 1.4, row_h - 1, stroke=0, fill=1)
        if i:
            cv.setStrokeColor(RULE)
            cv.setLineWidth(0.6)
            cv.line(M + 10, ry + row_h, M + CW - 10, ry + row_h)
        mid = ry + row_h / 2
        cv.setFillColor(ACCENT if i == 0 else ACCENT_WASH)
        cv.circle(M + 18, mid, 9, stroke=0, fill=1)
        cv.setFillColor(WHITE if i == 0 else ACCENT)
        cv.setFont(B, 10)
        cv.drawCentredString(M + 18, mid - 3.5, str(c["rank"]))
        tx = M + 34
        title_w = CW * 0.44
        cv.setFillColor(INK)
        cv.setFont(B, 10.5)
        cv.drawString(tx, mid + 2, _fit(cv, c["title"], B, 10.5, title_w))
        cv.setFont(R, 7.6)
        cv.setFillColor(MUTED)
        also = ", ".join(c.get("sample_job_titles", [])[:2])
        cv.drawString(tx, mid - 9, _fit(cv, f"O*NET {c['code']}" + (f"  |  Also: {also}" if also else ""), R, 7.6, title_w))
        s = STRENGTH.get(c.get("strength"), STRENGTH["unknown"])
        sx = M + 34 + title_w + 10
        _pill(cv, sx, mid - 2, s[1], s[2], s[3], h=14, dot=True)
        sc = c.get("primary_score")
        if sc is not None:
            cv.setFont(R, 7.2)
            cv.setFillColor(MUTED)
            cv.drawString(sx, mid - 11, f"{'+' if sc >= 0 else '-'}{abs(sc):.2f} SD vs. average")
        cx = M + CW - 46 * mm
        r_ = c["requirements"]
        cv.setFont(B, 10)
        cv.setFillColor(INK)
        cv.drawString(cx, mid + 2, str(r_["evidenced"]))
        cv.setFont(R, 7.6)
        cv.setFillColor(MUTED)
        cv.drawString(cx + cv.stringWidth(str(r_["evidenced"]), B, 10) + 3, mid + 2, f"of {r_['listed']} requirements shown")
        _bar(cv, cx, mid - 8, 40 * mm, r_["evidenced"], r_["listed"], EV, h=4.5)
    y = y - row_h * len(rows) - 12

    # ---------------------------------------------------------------- skill gaps for the focus career
    y = _section(cv, M, y, f"Skills for {_short(focus['title'])}", "Based on O*NET requirements for this occupation")
    col_gap = 5 * mm
    colw = (CW - col_gap) / 2
    box_h = 60 * mm
    for j, (head, sub, items, fg, bg, line, hint) in enumerate([
        ("Already shown in your resume", f"{req['evidenced']} of {req['listed']}", [i["name"] for i in _shown(focus, 60)], EV, EV_BG, EV_LINE,
         "Keep these visible near the top of your resume."),
        ("Skills to build or show", f"{req['listed'] - req['evidenced']} gaps", [i["name"] for i in _gaps(focus, 60)], NC, NC_BG, NC_LINE,
         "Amber items may already be true for you: add evidence if so."),
    ]):
        x = M + j * (colw + col_gap)
        _card(cv, x, y - box_h + 4, colw, box_h, r=9)
        cv.setFillColor(fg)
        cv.circle(x + 13, y - 9, 3, stroke=0, fill=1)
        cv.setFont(B, 9.5)
        cv.setFillColor(INK)
        cv.drawString(x + 21, y - 12, head)
        cv.setFont(R, 7.6)
        cv.setFillColor(MUTED)
        cv.drawRightString(x + colw - 10, y - 12, sub)
        if items:
            _chip_flow(cv, x + 10, y - 34, colw - 20, items, fg, bg, line, max_rows=7)
        else:
            _para(cv, req.get("data_note") or "Nothing to list for this occupation.", x + 10, y - 30, colw - 20, size=8, color=MUTED)
        cv.setFont(R, 7)
        cv.setFillColor(MUTED)
        cv.drawString(x + 10, y - box_h + 10, _fit(cv, hint, R, 7, colw - 20))
    y = y - box_h - 12

    # ---------------------------------------------------------------- next steps
    y = _section(cv, M, y, "Next steps")
    steps = []
    rm = focus.get("roadmap") or {}
    if rm.get("phases"):
        steps.append(f"Follow the {rm.get('phase_count', len(rm['phases']))}-phase roadmap for {_short(focus['title'])}: "
                     f"{rm.get('estimated_duration', '')}, {rm.get('weekly_effort', '')}. Start with \"{rm['phases'][0]['title']}\".")
    gaps = [g["name"] for g in _gaps(focus, 3)]
    if gaps:
        steps.append("Add proof of " + ", ".join(gaps) + " to your resume: a project, a course or a line in your work history.")
    for imp in (analysis.get("improvements") or [])[:2]:
        steps.append(imp["text"])
    steps = steps[:4]
    sy = y
    for i, s in enumerate(steps):
        cv.setFillColor(ACCENT_WASH)
        cv.setStrokeColor(ACCENT_LINE)
        cv.setLineWidth(0.6)
        cv.circle(M + 7, sy - 3.5, 6.5, stroke=1, fill=1)
        cv.setFillColor(ACCENT)
        cv.setFont(B, 7.8)
        cv.drawCentredString(M + 7, sy - 6.2, str(i + 1))
        sy = _para(cv, s, M + 20, sy - 6, CW - 20, size=9.2, color=INK2, max_lines=2, leading=12) - 3

    # ---------------------------------------------------------------- footer
    cv.setStrokeColor(RULE)
    cv.setLineWidth(0.6)
    cv.line(M, 15 * mm, PW - M, 15 * mm)
    cat = analysis["catalog"]
    src = "TEST FIXTURE data (not O*NET)" if cat.get("kind") == "test_fixture" else f"O*NET {cat.get('onet_version', '')}"
    _para(cv, f"Scores measure how similar your resume's wording is to O*NET occupation data ({src}). They are not hiring chances or "
              "probabilities. Job links in CareerAI are searches, not verified vacancies. Download the full report for evidence and the roadmap.",
          M, 11 * mm, CW, size=6.8, leading=8.6, color=MUTED, max_lines=2)

    cv.showPage()
    cv.save()
    return buf.getvalue()


def _short_zone(n: str | None) -> str:
    import re
    if not n:
        return ""
    t = re.sub(r"^Job Zone \w+:\s*", "", n, flags=re.I)
    return t[:1] + t[1:].lower()
