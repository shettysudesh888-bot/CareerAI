"""Tests for the content-quality fixes from the frontend handoff (section 4). None of them touch ranking."""
from __future__ import annotations

import re

import numpy as np

from app import roadmap
from app.evidence import SKILL_EVIDENCE_MIN, TASK_EVIDENCE_MIN, evidence_rules, is_activity_statement
from app.quality import assess, rewrite_suggestions
from app.roadmap import as_role, singular_role
from app.skills import SkillMatcher, build_software_vocab, software_keys
from app.validation import detect_sections, validate
from tests.conftest import resume


# 1. plural titles inside sentences ---------------------------------------------------------------------------
def test_singular_role_forms():
    assert singular_role("Software Developers") == "Software Developer"
    assert singular_role("Data Scientists") == "Data Scientist"
    assert singular_role("Chefs and Head Cooks") == "Chef or Head Cook"
    assert singular_role("Cooks, Restaurant") == "Restaurant Cook"
    assert singular_role("Secretaries and Administrative Assistants, Except Legal, Medical, and Executive") == \
        "Secretary or Administrative Assistant"
    assert singular_role("Computer and Information Systems Managers") == "Computer and Information Systems Manager"
    assert as_role("Accountants and Auditors") == "as an Accountant or Auditor"
    assert as_role("Heating, Air Conditioning, and Refrigeration Mechanics and Installers").startswith("in the ")


def test_roadmap_sentences_use_singular_role(fixture_index):
    from app.analysis import run_analysis
    a = run_analysis(resume("software_developer"))
    for c in a["careers"]:
        rm = c["roadmap"]
        assert not re.search(r"\bas an? [A-Z][\w ]*s\b,", rm["objective"]), rm["objective"]
        role = singular_role(c["title"])
        if role:
            assert role in rm["objective"]
        assert rm["career_title"] == c["title"]            # headings keep the official O*NET title


# 2. weak task-evidence pairs -------------------------------------------------------------------------------------
def test_activity_statement_rule():
    assert not is_activity_statement("B.S. in Computer Science, University of California, Davis (Graduation: May 2026)")
    assert not is_activity_statement("Relevant Coursework: Data Structures, Algorithms, Operating Systems, Databases")
    assert not is_activity_statement("BI & Analytics: Tableau, Power BI, Statistical Modeling, A/B Testing, Data Governance")
    assert not is_activity_statement("Python, SQL, Java, Docker, Kubernetes, Git")
    assert not is_activity_statement("TECHNICAL SKILLS & COMPETENCIES")
    assert not is_activity_statement("Python")
    assert is_activity_statement("Developed RESTful APIs in Python and FastAPI to ingest and query sensor data")
    assert is_activity_statement("Monitored vital signs and recorded patient observations every shift")


def test_task_and_skill_evidence_only_from_statements(fixture_index):
    from app.analysis import run_analysis
    for name in ("software_developer", "registered_nurse", "fresher_civil", "career_changer"):
        a = run_analysis(resume(name))
        for c in a["careers"]:
            for tm in c["evidence"]["task_matches"]:
                assert is_activity_statement(tm["resume_text"]), tm
                assert tm["similarity"] >= TASK_EVIDENCE_MIN
            for r in c["requirements"]["items"]:
                ev = r["evidence"]
                if ev and ev["type"] == "semantic":
                    assert is_activity_statement(ev["text"]), (r["name"], ev)
                    assert ev["similarity"] >= SKILL_EVIDENCE_MIN


# 3. compound section headings -----------------------------------------------------------------------------------
COMPOUND = """Jordan Lee
SUMMARY
Analyst moving into data science.
TECHNICAL SKILLS & COMPETENCIES
Python, SQL, Tableau
PROFESSIONAL EXPERIENCE
Data Analyst, Northwind, 2019 - 2025
- Built weekly sales dashboards in Tableau for 40 store managers
EDUCATION & CONTINUING EDUCATION
B.S. in Statistics, Boston University, 2018
"""


def test_compound_headings_detected():
    found = detect_sections(COMPOUND.splitlines())
    assert {"skills", "education", "experience", "summary"} <= set(found)
    assert {"skills", "education"} <= set(validate(COMPOUND)["stats"]["sections"])
    q = assess(COMPOUND, 1, 3, 1)
    structure = next(d for d in q["dimensions"] if d["key"] == "structure")
    assert structure["score"] >= 16
    # a sentence that merely mentions a keyword is not a heading
    assert detect_sections(["I improved my skills in Python and SQL every week."]) == []


# 4. acronym false positives ---------------------------------------------------------------------------------------
def test_category_acronyms_do_not_match_vendor_products():
    assert "eda" not in software_keys("Anadigm Designer2 EDA")
    assert "etl" not in software_keys("Adeptia ETL Suite")
    assert "crm" not in software_keys("Salesforce CRM")
    assert "aws" in software_keys("Amazon Web Services AWS software")
    assert "html" in software_keys("Hypertext markup language HTML")
    assert "spss" in software_keys("IBM SPSS Statistics")
    vocab = build_software_vocab([{"software": [{"name": "Anadigm Designer2 EDA"}, {"name": "Adeptia ETL Suite"},
                                                {"name": "Hypertext markup language HTML"}]}])
    m = SkillMatcher(vocab, [], np.zeros((0, 384), np.float32), {})
    names = {s["name"] for s in m.extract("Built ETL pipelines and ran EDA in notebooks; styled pages with HTML")["onet_software"]}
    assert names == {"Hypertext markup language HTML"}
    names = {s["name"] for s in m.extract("Configured Adeptia ETL Suite connectors")["onet_software"]}
    assert names == {"Adeptia ETL Suite"}                 # the exact product name still matches


# 5. threshold consistency -------------------------------------------------------------------------------------------
def test_evidence_rules_are_reported(fixture_index):
    from app.analysis import run_analysis
    rules = run_analysis(resume("accountant"))["evidence_rules"]
    assert rules["task_evidence_min"] == TASK_EVIDENCE_MIN == evidence_rules()["task_evidence_min"]
    assert rules["skill_evidence_min"] == SKILL_EVIDENCE_MIN
    assert rules["strength"] == {"strong": 0.45, "moderate": 0.33}


# 6. rewrites --------------------------------------------------------------------------------------------------------
WEAK = [
    "Responsible for managing the monthly payroll process for the regional office",
    "Worked on the migration of customer records to the new CRM",
    "Helped to organise volunteer events for the student society",
    "I prepared weekly reports for the finance director",
    "Developing internal tools for the support team in Python",
    "Designed a new onboarding checklist for warehouse staff",
]


def test_rewrites_for_weak_bullets_use_placeholders_and_add_no_facts():
    rws = rewrite_suggestions(WEAK)
    assert len(rws) == len(WEAK)
    by = {r["original"]: r for r in rws}
    assert by[WEAK[0]]["suggestion"].startswith("Managed the monthly payroll process")
    assert by[WEAK[3]]["suggestion"].startswith("Prepared weekly reports")
    assert by[WEAK[4]]["suggestion"].startswith("Developed internal tools")
    for r in rws:
        assert "[X%]" in r["suggestion"] and r["why"]
        outside = re.sub(r"\[[^\]]*\]", "", re.sub(r"\[[^\[\]]*\[[^\]]*\][^\]]*\]", "", r["suggestion"]))
        assert not set(re.findall(r"\d+", outside)) - set(re.findall(r"\d+", r["original"]))


def test_sample_resumes_get_rewrites_and_quantified_bullets_are_left_alone():
    q = assess(resume("career_changer"), 2, 6, 2)
    assert isinstance(q["rewrites"], list)
    assert rewrite_suggestions(["Reduced invoice processing time by 30% for 12 clients"]) == []
    assert rewrite_suggestions(["Assisted with the annual stock count"]) == []     # never upgrades "assisted"


# 7. roadmap topics -------------------------------------------------------------------------------------------------
def test_roadmap_topics_prefer_distinctive_elements(monkeypatch):
    means = {("knowledge", "English Language"): 4.0, ("knowledge", "Mathematics"): 3.0, ("knowledge", "Computers and Electronics"): 2.8}
    monkeypatch.setattr(roadmap, "_element_means", lambda: means)
    rows = [{"name": "English Language", "importance": 4.2}, {"name": "Mathematics", "importance": 4.1},
            {"name": "Computers and Electronics", "importance": 4.0}]
    order = [r["name"] for r in roadmap._by_distinctiveness(rows, "knowledge")]
    assert order == ["Computers and Electronics", "Mathematics", "English Language"]


def test_exercise_titles_come_from_occupation_tasks(fixture_index):
    from app.analysis import run_analysis
    c = run_analysis(resume("software_developer"))["careers"][0]
    titles = [e["title"] for p in c["roadmap"]["phases"] for e in p["practical_exercises"]]
    assert any(t.startswith(("Practice task:", "Portfolio project:", "Concept brief:")) for t in titles)
    assert not any("Capstone Simulation" in t or "Guided " in t for t in titles)


# 8. internal metrics hidden ------------------------------------------------------------------------------------------
def test_quality_findings_hide_internal_metrics():
    q = assess(resume("software_developer"), 8, 10, 6)
    text = " ".join(f for d in q["dimensions"] for f in d["findings"] + d["suggestions"])
    assert "Flesch" not in text and "reading ease" not in text


# 9. warm-up state ------------------------------------------------------------------------------------------------------
def test_health_reports_readiness(client):
    h = client.get("/api/health").json()
    assert isinstance(h["ready"], bool) and h["warm_up"] in {"warming", "ready", "failed"}
    client.post("/api/resume/text", json={"text": resume("accountant")})


def test_acronym_and_generic_name_matching_is_conservative():
    vocab = build_software_vocab([{"software": [
        {"name": "Structured query language SQL"}, {"name": "Microsoft SQL Server"}, {"name": "Oracle SQL Developer"},
        {"name": "Final approach spacing tool FAST"}, {"name": "Recipe software"}, {"name": "Chef"},
        {"name": "Amazon Web Services AWS software"}, {"name": "Amazon Web Services AWS CloudFormation"},
        {"name": "IBM SPSS Statistics"}]}])
    m = SkillMatcher(vocab, [], np.zeros((0, 384), np.float32), {})
    found = lambda t: {s["name"] for s in m.extract(t)["onet_software"]}  # noqa: E731
    assert found("Languages: Python, SQL") == {"Structured query language SQL"}
    assert found("Deployed services on AWS") == {"Amazon Web Services AWS software"}
    assert found("Ran fast prep for 200 covers; standardised recipe cards as head chef") == set()
    assert found("Analysed survey data in SPSS") == {"IBM SPSS Statistics"}
    assert found("Administered Microsoft SQL Server 2019 clusters") >= {"Microsoft SQL Server"}
    assert found("IBM consultant") == set()


def test_occupation_search_ranks_title_matches_first():
    from app.main import _search_rank
    rows = [
        {"code": "13-1081.02", "title": "Logistics Analysts", "job_titles": ["Data Analyst for logistics"]},
        {"code": "15-2051.00", "title": "Data Scientists", "job_titles": ["Data Analyst"]},
        {"code": "15-1211.00", "title": "Data Analysts Lead", "job_titles": []},
    ]
    q = "data analyst"
    order = [r["code"] for r in sorted(rows, key=lambda o: _search_rank(o, q, q.split()))]
    assert order[0] == "15-2051.00"          # exact alternate job title
    assert order[-1] == "13-1081.02"         # only a partial alternate-title match


# accuracy review follow-ups (2026-11-27) ------------------------------------------------------------------------
def test_profile_and_objective_lines_are_not_evidence():
    assert not is_activity_statement("Backend software engineer with 4 years of experience building web services and data pipelines.")
    assert not is_activity_statement("Civil engineering graduate looking for an entry-level site or design engineer role")
    assert not is_activity_statement("Primary school teacher moving into instructional design and e-learning development.")
    assert is_activity_statement("Deployed services on AWS using Docker and Kubernetes")
    assert is_activity_statement("Led a team of 6 engineers with 3 years of experience each")  # starts with an action verb


def test_task_matches_carry_close_or_related_strength():
    from app.analysis import run_analysis
    from app.evidence import TASK_CLOSE_MIN
    a = run_analysis(resume("registered_nurse"))
    for c in a["careers"]:
        for tm in c["evidence"]["task_matches"]:
            assert tm["strength"] == ("close" if tm["similarity"] >= TASK_CLOSE_MIN else "related")
    assert a["evidence_rules"]["task_close_min"] == TASK_CLOSE_MIN


def test_related_skill_wording_is_not_counted_as_shown():
    from app.analysis import run_analysis
    from app.evidence import SKILL_RELATED_MIN
    a = run_analysis(resume("registered_nurse"))
    for c in a["careers"]:
        shown = sum(r["status"] == "evidenced" for r in c["requirements"]["items"])
        assert shown == c["requirements"]["evidenced"]
        for r in c["requirements"]["items"]:
            ev = r["evidence"]
            if ev and ev["type"] == "related":
                assert r["status"] == "not_confirmed"
                assert SKILL_RELATED_MIN <= ev["similarity"] < SKILL_EVIDENCE_MIN


def test_at_most_two_add_a_result_suggestions():
    from app.quality import rewrite_suggestions
    stmts = [f"Built feature number {i} for the internal billing platform" for i in range(6)]
    out = rewrite_suggestions(stmts)
    assert sum(r["kind"] == "missing_result" for r in out) <= 2


def test_roadmap_phase_one_leads_with_concrete_topics(monkeypatch):
    from app import roadmap
    from app.roadmap import GENERIC_ELEMENTS, build_roadmap
    monkeypatch.setattr(roadmap, "_element_means", lambda: {})  # independent of which index other tests loaded
    reqs = {"items": [
        {"name": "Active Learning", "category": "essential_skills", "importance": 3.6, "status": "not_confirmed"},
        {"name": "Critical Thinking", "category": "essential_skills", "importance": 3.9, "status": "not_confirmed"},
        {"name": "Computers and Electronics", "category": "knowledge", "importance": 4.8, "status": "not_confirmed"},
        {"name": "Mathematics", "category": "knowledge", "importance": 3.6, "status": "not_confirmed"},
    ]}
    occ = {"code": "15-1252.00", "title": "Software Developers", "description": "", "tasks": [{"text": "Analyze user needs."}]}
    rm = build_roadmap(occ, reqs, None, None)
    p1 = [t["title"] for t in rm["phases"][0]["topics"]]
    assert p1[0] == "Computers and Electronics"
    assert not any(t in GENERIC_ELEMENTS for t in p1)
