"""Professional PDF report (ReportLab), generated in memory from a stored analysis."""
from __future__ import annotations

import io
import time
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (CondPageBreak, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

NAVY = colors.HexColor("#0F1B2D")
BLUE = colors.HexColor("#2F6FDE")
GREY = colors.HexColor("#5B6577")
LIGHT = colors.HexColor("#EEF2F8")
LINE = colors.HexColor("#D5DCE6")
GREEN = colors.HexColor("#1E7A4F")
AMBER = colors.HexColor("#9A6B00")
_REPL = {"↔": "<->", "→": "->", "–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"',
         "≤": "<=", "≥": ">=", "₹": "INR ", "…": "..."}


def _t(s) -> str:
    s = "" if s is None else str(s)
    for a, b in _REPL.items():
        s = s.replace(a, b)
    s = s.encode("cp1252", errors="replace").decode("cp1252")
    return escape(s)


def _styles():
    ss = getSampleStyleSheet()
    base = ParagraphStyle("base", parent=ss["Normal"], fontName="Helvetica", fontSize=9.3, leading=12.6, textColor=colors.HexColor("#1D2433"))
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=10.4, textColor=GREY),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.4, leading=10.6),
        "cellb": ParagraphStyle("cellb", parent=base, fontSize=8.4, leading=10.6, fontName="Helvetica-Bold"),
        "h1": ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=NAVY, spaceAfter=4),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=13.5, leading=17, textColor=NAVY, spaceBefore=10, spaceAfter=6),
        "h3": ParagraphStyle("h3", parent=base, fontName="Helvetica-Bold", fontSize=10.5, leading=13.5, textColor=NAVY, spaceBefore=7, spaceAfter=3),
        "note": ParagraphStyle("note", parent=base, fontSize=8.4, leading=11, textColor=GREY, backColor=LIGHT, borderPadding=(5, 6, 5, 6),
                               spaceBefore=4, spaceAfter=8, alignment=TA_LEFT),
    }


class _NumberedCanvas(rl_canvas.Canvas):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        n = len(self._saved)
        for st in self._saved:
            self.__dict__.update(st)
            self._chrome(n)
            super().showPage()
        super().save()

    def _chrome(self, total):
        w, h = A4
        self.setStrokeColor(LINE); self.setLineWidth(0.6)
        self.line(18 * mm, h - 14 * mm, w - 18 * mm, h - 14 * mm)
        self.setFont("Helvetica-Bold", 8); self.setFillColor(NAVY)
        self.drawString(18 * mm, h - 12 * mm, "CareerAI")
        self.setFont("Helvetica", 8); self.setFillColor(GREY)
        self.drawRightString(w - 18 * mm, h - 12 * mm, "Career analysis report")
        self.line(18 * mm, 14 * mm, w - 18 * mm, 14 * mm)
        self.drawString(18 * mm, 9.5 * mm, "Similarity scores are not probabilities. Generated from your resume and O*NET data.")
        self.drawRightString(w - 18 * mm, 9.5 * mm, f"Page {self._pageNumber} of {total}")


def _table(rows, widths, header=True, zebra=True, styles=None):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
          ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE)]
    if header:
        st += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    if zebra:
        for i in range(1 if header else 0, len(rows)):
            if i % 2 == 0:
                st.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F7F9FC")))
    t.setStyle(TableStyle(st + (styles or [])))
    return t


def _hdr(cells, S):
    return [Paragraph(f"<font color='white'><b>{_t(c)}</b></font>", S["cell"]) for c in cells]


def build_pdf(analysis: dict, selected_code: str | None = None, *, active_roadmaps: dict | None = None, target_careers: dict | None = None) -> bytes:
    S = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
                            title="CareerAI career analysis report", author="CareerAI", subject="Career recommendations from resume analysis")
    W = A4[0] - 36 * mm
    E = []
    careers = analysis["careers"]
    cat = analysis["catalog"]
    E.append(Paragraph("Career analysis report", S["h1"]))
    catname = "Test fixture (not O*NET data)" if cat["kind"] == "test_fixture" else f"O*NET {cat['onet_version']}"
    E.append(Paragraph(_t(f"Generated {time.strftime('%d %B %Y, %H:%M')} | {catname} ({cat['occupations']} occupations) | "
                          f"Predictor: {analysis['predictor']['name']}"), S["small"]))
    if analysis["notices"].get("fixture"):
        E.append(Paragraph("<b>TEST CATALOG:</b> this report was produced with the CareerAI test fixture, not real O*NET data.", S["note"]))
    E.append(Spacer(1, 6))
    E.append(Paragraph(_t(analysis["notices"]["similarity"]), S["note"]))

    # ---- 1 top 3
    E.append(Paragraph("1. Top career recommendations", S["h2"]))
    rows = [_hdr(["#", "Occupation", "O*NET code", "Combined", "Semantic", "Lexical", "Match"], S)]
    for c in careers:
        sc = c["scores"]
        rows.append([Paragraph(str(c["rank"]), S["cellb"]), Paragraph(_t(c["title"]), S["cellb"]), Paragraph(_t(c["code"]), S["cell"]),
                     Paragraph(f"{c['primary_score']:.2f}", S["cell"]), Paragraph(f"{sc['semantic']:.3f}" if "semantic" in sc else "-", S["cell"]),
                     Paragraph(f"{sc['lexical']:.3f}" if "lexical" in sc else "-", S["cell"]), Paragraph(_t(c["strength"].title()), S["cell"])])
    E.append(_table(rows, [8 * mm, 56 * mm, 22 * mm, 21 * mm, 19 * mm, 17 * mm, W - 143 * mm]))
    E.append(Paragraph(_t(analysis["match_quality"]["message"]), S["note"]))
    E.append(Paragraph(_t(analysis["predictor"]["score_semantics"]), S["small"]))

    # ---- 2 evidence per career
    E.append(Paragraph("2. Supporting evidence", S["h2"]))
    for c in careers:
        block = [Paragraph(_t(f"#{c['rank']} {c['title']} ({c['code']})"), S["h3"]), Paragraph(_t(c["description"]), S["base"]), Spacer(1, 4)]
        tm = c["evidence"]["task_matches"]
        if tm:
            rows = [_hdr(["Your resume", "Most similar O*NET task", "Similarity"], S)]
            for e in tm:
                rows.append([Paragraph(_t(e["resume_text"]), S["cell"]), Paragraph(_t(e["onet_task"]), S["cell"]), Paragraph(f"{e['similarity']:.2f}", S["cell"])])
            block.append(_table(rows, [W * 0.45, W * 0.43, W * 0.12]))
        else:
            block.append(Paragraph("No resume statement was closely similar to this occupation's O*NET task statements.", S["small"]))
        if c["evidence"]["shared_terms"]:
            block.append(Paragraph(_t("Shared terms: " + ", ".join(c["evidence"]["shared_terms"])), S["small"]))
        E.append(CondPageBreak(60 * mm))
        E += block

    # ---- 3 skills
    E.append(PageBreak())
    E.append(Paragraph("3. Skill analysis", S["h2"]))
    E.append(Paragraph(_t(analysis["notices"]["skills"]), S["note"]))
    rs = analysis["resume_skills"]
    if rs:
        E.append(Paragraph("Skills found in your resume", S["h3"]))
        E.append(Paragraph(_t(", ".join(s["name"] for s in rs[:40])), S["base"]))
    for c in careers:
        r = c["requirements"]
        E.append(CondPageBreak(50 * mm))
        E.append(Paragraph(_t(f"{c['title']}: O*NET items shown in resume {r['evidenced']} of {r['listed']}"), S["h3"]))
        if not r["listed"]:
            E.append(Paragraph(_t(r["data_note"]), S["small"]))
            continue
        rows = [_hdr(["O*NET item", "Type", "Importance / flag", "Status", "Resume evidence"], S)]
        for it in r["items"]:
            imp = f"{it['importance']:.1f} / 5" if it.get("importance") else ", ".join(f for f, on in (("in demand", it.get("in_demand")), ("hot", it.get("hot"))) if on) or "listed"
            ev = it.get("evidence") or {}
            evt = ev.get("text") or ""
            if ev.get("type") == "semantic":
                evt = f"(similar, {ev['similarity']:.2f}) {evt}"
            elif ev.get("type") == "related":
                evt = f"(related wording only, {ev['similarity']:.2f}) {evt}"
            status = {"evidenced": "Shown", "not_found": "Not found in resume", "not_confirmed": "Not confirmed"}[it["status"]]
            rows.append([Paragraph(_t(it["name"]), S["cellb"]), Paragraph(_t(it["category"].replace("_", " ")), S["cell"]), Paragraph(_t(imp), S["cell"]),
                         Paragraph(f"<font color='{'#1E7A4F' if it['status'] == 'evidenced' else '#9A6B00'}'>{status}</font>", S["cell"]),
                         Paragraph(_t(evt[:180]), S["cell"])])
        E.append(_table(rows, [W * 0.25, W * 0.14, W * 0.13, W * 0.14, W * 0.34]))

    # ---- 4 quality
    E.append(PageBreak())
    q = analysis["quality"]
    E.append(Paragraph("4. Resume quality assessment", S["h2"]))
    E.append(Paragraph(_t(f"Internal heuristic score: {q['score']} / 100 ({q['label']})"), S["h3"]))
    E.append(Paragraph(_t(q["disclaimer"]), S["note"]))
    rows = [_hdr(["Dimension", "Score", "Findings", "Suggestions"], S)]
    for d in q["dimensions"]:
        rows.append([Paragraph(_t(d["name"]), S["cellb"]), Paragraph(f"{d['score']} / {d['max']}", S["cell"]),
                     Paragraph(_t(" ".join(d["findings"])), S["cell"]), Paragraph(_t(" ".join(d["suggestions"]) or "No change needed."), S["cell"])])
    E.append(_table(rows, [W * 0.18, W * 0.1, W * 0.36, W * 0.36]))
    if q["rewrites"]:
        E.append(Paragraph("Wording suggestions for your existing statements", S["h3"]))
        E.append(Paragraph("Placeholders in [brackets] are for facts only you know. Do not add figures you cannot support.", S["small"]))
        rows = [_hdr(["Your text", "Suggested wording"], S)]
        for w in q["rewrites"]:
            rows.append([Paragraph(_t(w["original"]), S["cell"]), Paragraph(_t(w["suggestion"]), S["cell"])])
        E.append(_table(rows, [W * 0.5, W * 0.5]))
    if analysis["improvements"]:
        E.append(KeepTogether([Paragraph("Key improvement recommendations", S["h3"])] +
                              [Paragraph(_t(f"• {i['text']} ({i['area']})"), S["base"]) for i in analysis["improvements"]]))

    # ---- 5 roadmap
    E.append(PageBreak())
    E.append(Paragraph("5. Career development roadmap", S["h2"]))
    E.append(Paragraph(
        "Each roadmap outlines sequential learning phases, practical exercises, deliverables, and career preparation steps. "
        "Timelines are estimates, and plan progress does not represent formal qualification or licensure.",
        S["note"],
    ))
    all_careers = list(careers)
    if target_careers and selected_code and selected_code in target_careers and all(c["code"] != selected_code for c in all_careers):
        all_careers.insert(0, target_careers[selected_code])
    order = sorted(all_careers, key=lambda c: (c["code"] != selected_code, c["rank"]))
    for c in order:
        rm = (active_roadmaps or {}).get(c["code"]) or c["roadmap"]
        E.append(CondPageBreak(70 * mm))
        E.append(Paragraph(_t(f"{c['title']} ({c['code']}) - {rm.get('mode_label', 'Standard O*NET-based roadmap')}"), S["h3"]))
        ca = c.get("custom_analysis") or {}
        if ca.get("overview"):
            E.append(Paragraph(_t(f"Target career overview (AI-guided): {ca['overview']}"), S["base"]))
        if ca.get("skills_to_develop"):
            E.append(Paragraph(_t("Skills to develop or demonstrate: " + ", ".join(ca["skills_to_develop"][:8])), S["small"]))
        if rm.get("objective"):
            E.append(Paragraph(_t(f"Objective: {rm['objective']}"), S["base"]))
        if rm.get("estimated_duration") or rm.get("weekly_effort"):
            E.append(Paragraph(_t(f"Estimated effort: {rm.get('estimated_duration', '')} | {rm.get('weekly_effort', '')} | {rm.get('phase_count', len(rm.get('phases', [])))} phases"), S["small"]))
        rows = [_hdr(["Phase", "Learning objective & key topics", "Actions & practical exercise", "Deliverable & effort"], S)]
        for p in rm.get("phases", []):
            topics_txt = ", ".join(t["title"] for t in p.get("topics", [])[:3])
            actions_txt = "; ".join(a["text"] for a in p.get("actions", [])[:2])
            ex_txt = p["practical_exercises"][0]["title"] if p.get("practical_exercises") else ""
            col2 = f"{p['objective']}" + (f" Topics: {topics_txt}." if topics_txt else "")
            col3 = actions_txt + (f" Exercise: {ex_txt}." if ex_txt else "")
            col4 = f"{p.get('deliverable', '')} ({p.get('estimated_effort', '')})"
            rows.append([
                Paragraph(_t(f"Phase {p['phase_number']}: {p['title']}"), S["cellb"]),
                Paragraph(_t(col2), S["cell"]),
                Paragraph(_t(col3), S["cell"]),
                Paragraph(_t(col4), S["cell"]),
            ])
        if len(rows) > 1:
            E.append(_table(rows, [W * 0.20, W * 0.28, W * 0.30, W * 0.22]))
        if rm.get("milestones"):
            ms_text = " | ".join(f"P{m['phase_number']}: {m['description']}" for m in rm["milestones"][:4])
            E.append(Paragraph(_t(f"Milestones: {ms_text}"), S["small"]))
        if rm.get("data_note"):
            E.append(Paragraph(_t(rm["data_note"]), S["small"]))

    # ---- 6 comparison
    E.append(CondPageBreak(80 * mm))
    E.append(Paragraph("6. Career comparison", S["h2"]))
    cmp_ = analysis["comparison"]
    head = ["", *[f"#{r['rank']} {r['title']}" for r in cmp_]]
    cw = [W * 0.22] + [W * 0.78 / len(cmp_)] * len(cmp_)
    def row(label, vals):
        return [Paragraph(_t(label), S["cellb"]), *[Paragraph(_t(v), S["cell"]) for v in vals]]
    rows = [_hdr(head, S),
            row("O*NET code", [r["code"] for r in cmp_]),
            row("Combined similarity (rank score)", [f"{r['primary_score']:.2f}" for r in cmp_]),
            row("Semantic similarity (MiniLM)", [f"{r['semantic_similarity']:.3f}" if r["semantic_similarity"] is not None else "-" for r in cmp_]),
            row("Match strength (heuristic)", [r["strength"].title() for r in cmp_]),
            row("O*NET items shown in resume", [f"{r['requirements_evidenced']} of {r['requirements_listed']}" if r["requirements_listed"] else "No O*NET data" for r in cmp_]),
            row("Resume statements matching O*NET tasks", [str(r["task_evidence_count"]) for r in cmp_]),
            row("Shown in resume", [", ".join(r["evidenced"][:6]) or "-" for r in cmp_]),
            row("Tools not found in resume", [", ".join(r["not_found"][:6]) or "-" for r in cmp_]),
            row("Skills not confirmed", [", ".join(r.get("not_confirmed", [])[:6]) or "-" for r in cmp_]),
            row("Preparation (O*NET Job Zone)", [f"Zone {r['job_zone']}: {r['job_zone_name'] or ''}" if r["job_zone"] else "Not rated in O*NET" for r in cmp_])]
    E.append(_table(rows, cw))

    # ---- 7 sources
    E.append(CondPageBreak(50 * mm))
    E.append(Paragraph("7. Data sources and limitations", S["h2"]))
    for line in [analysis["notices"]["data"],
                 f"Semantic model: {analysis['predictor'].get('model', 'see predictor')} (pretrained, not fine-tuned).",
                 "CareerAI compares resume text with occupation information. It does not know your full background, and it has not been "
                 "validated against hiring outcomes. Use the results as a starting point for exploration.",
                 "Job-search links open LinkedIn and Indeed searches; they are not verified vacancies."]:
        E.append(Paragraph(_t(line), S["base"]))
        E.append(Spacer(1, 3))
    doc.build(E, canvasmaker=_NumberedCanvas)
    return buf.getvalue()
