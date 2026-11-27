"""Job-description match: parsing, education and years checks, the comparison with and without the sentence model, and the
API endpoint with the real MiniLM model and the fixture index. Never a score, probability or percentage."""
from __future__ import annotations

import json
import re

import numpy as np
import pytest

from app import jd_match
from tests.conftest import resume

JD = """Junior Data Analyst - Bengaluru, India (Hybrid)

About us
We are a fast-growing fintech company that serves small shops across India and loves clean data.

Responsibilities
- Write SQL queries to pull and clean transaction data from our warehouse every week
- Build dashboards in Tableau that the sales team uses to track monthly targets
- Present findings to managers and explain trends in plain language

Requirements
- Bachelor's or Master's degree in Computer Science, Statistics or a related field
- 1-3 years of experience in data analysis or a similar role
- Strong Python skills for data cleaning and automation of reports
- Excellent communication skills and the ability to work in a team

Nice to have
- Experience with Apache Spark for large datasets
"""

RESUME = """Ravi Kumar
B.Tech in Computer Science, 2023

Experience
Data Intern, Acme Retail (Jan 2023 - Dec 2023)
- Wrote Python scripts to clean sales data and automate weekly reports for the regional team
- Wrote SQL queries to pull customer data and fix duplicate records in the warehouse
- Presented weekly findings to the store managers and explained the trends in simple terms

Projects
- Built a web scraper in Python that collects prices from three shopping sites
Skills: Python, SQL, Excel
"""


class FakeMatcher:
    """Stands in for the O*NET SkillMatcher: finds a few known tool names."""
    NAMES = {"python": "Python", "sql": "Structured query language SQL", "tableau": "Tableau", "excel": "Microsoft Excel", "spark": "Apache Spark"}

    def extract(self, text):
        out = []
        for key, name in self.NAMES.items():
            for line in text.splitlines():
                if re.search(rf"\b{key}\b", line, re.I):
                    out.append({"name": name, "matched_text": key, "line": line.strip()})
                    break
        return {"onet_software": out}


def bag_encoder(texts):
    """A toy sentence encoder: normalised bag of words, so similar wording gives a high cosine."""
    vocab = {}
    rows = []
    for t in texts:
        words = re.findall(r"[a-z]+", t.lower())
        rows.append(words)
        for w in words:
            vocab.setdefault(w, len(vocab))
    m = np.zeros((len(texts), 4096), dtype=np.float32)
    for i, words in enumerate(rows):
        for w in words:
            m[i, hash(w) % 4096] += 1
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1
    return m / n


def test_parse_jd_sections_and_skips_title_and_company_lines():
    p = jd_match.parse_jd(JD)
    texts = [s["text"] for s in p["statements"]]
    assert not any("Junior Data Analyst" in t for t in texts)
    assert not any("fast-growing fintech" in t for t in texts)
    pri = {s["text"][:20]: s["priority"] for s in p["statements"]}
    assert pri["Write SQL queries to"] == "responsibility"
    assert pri["Strong Python skills"] == "required"
    assert pri["Experience with Apac"] == "preferred"
    assert any("Bachelor" in e for e in p["education"])
    assert p["years"][0]["min"] == 1 and p["years"][0]["max"] == 3


def test_education_takes_the_lowest_level_the_ad_accepts():
    edu = jd_match.compare_education(["Bachelor's or Master's degree in Computer Science"], RESUME)
    assert edu["required_level"].startswith("Bachelor") and edu["status"] == "met"
    edu = jd_match.compare_education(["Master's degree required"], RESUME)
    assert edu["status"] == "below" and edu["required_level"] == "Master's degree"
    assert jd_match.lowest_degree_level("Any degree")[0] == 3
    # a US state abbreviation is not a master's degree
    assert jd_match.degree_level("Office in Boston, MA") is None


def test_years_use_only_a_total_the_resume_states():
    # no stated total: CareerAI does not guess one from dates
    y = jd_match.compare_years([{"text": "5+ years of experience", "min": 5, "max": None}], RESUME)
    assert y["status"] == "not_stated" and y["required_min"] == 5 and y["resume_years"] is None
    y = jd_match.compare_years([{"text": "2+ years", "min": 2, "max": None}], "Software engineer with 4 years of experience in Java")
    assert y["status"] == "met" and y["resume_years"] == 4
    y = jd_match.compare_years([{"text": "5+ years", "min": 5, "max": None}], "Analyst with 2 years of experience in banking")
    assert y["status"] == "below"
    assert jd_match.compare_years([], RESUME)["status"] == "not_stated"


def test_compare_with_model_and_tools():
    r = jd_match.compare(JD, RESUME, matcher=FakeMatcher(), encode=bag_encoder, analysis={"careers": []})
    assert r["method"] == "sentence_model"
    tools = {t["label"].lower(): t["status"] for t in r["tools"]}
    assert tools["python"] == "shown" and tools["sql"] == "shown" and tools["tableau"] == "not_shown"
    by = {q["text"][:20]: q for q in r["requirements"]}
    assert by["Build dashboards in "]["status"] in ("not_shown", "related", "partly")
    assert by["Write SQL queries to"]["status"] in ("shown", "partly")
    assert r["education"]["status"] == "met"
    assert r["counts"]["requirements"] == len(r["requirements"])
    assert any(i["area"] for i in r["improvements"]) and r["interview"]
    assert any(s["name"] for s in r["strengths"])


def test_compare_falls_back_to_shared_wording_without_the_model():
    r = jd_match.compare(JD, RESUME, matcher=None, encode=None, analysis=None)
    assert r["method"] == "shared_wording" and r["tools"] == []
    assert r["requirements"]


def test_no_score_probability_or_resume_rewrite():
    r = jd_match.compare(JD, RESUME, matcher=FakeMatcher(), encode=bag_encoder, analysis={"careers": []})
    keys = set(r) | set(r["counts"])
    assert not keys & {"score", "probability", "match_percent", "ats_score", "chance"}
    blob = json.dumps(r).lower()
    assert "%" not in blob.replace("not a hiring probability", "")
    # improvements suggest, they never invent experience: each one that names a missing tool is conditional
    for imp in r["improvements"]:
        if "tableau" in imp["text"].lower():
            assert re.search(r"\b(if|only if|when)\b", imp["text"].lower())


def test_endpoint_with_the_real_model(client):
    s = client.post("/api/resume/text", json={"text": resume("software_developer")}).json()
    a = client.post("/api/analyze", json={"session_id": s["session_id"], "text": s["text"], "preferences": {}})
    assert a.status_code == 200, a.text
    sid = a.json()["session_id"]
    short = client.post("/api/jd-match", json={"session_id": sid, "text": "Python developer wanted."})
    assert short.status_code == 422 and short.json()["error"]["code"] == "jd_too_short"
    assert client.post("/api/jd-match", json={"session_id": "nope", "text": JD}).json()["error"]["code"] == "session_not_found"
    r = client.post("/api/jd-match", json={"session_id": sid, "text": JD})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["method"] == "sentence_model"
    assert body["thresholds"] == {"close": pytest.approx(body["thresholds"]["close"]), "related": pytest.approx(body["thresholds"]["related"])}
    assert body["requirements"] and all(q["status"] in ("shown", "partly", "related", "not_shown") for q in body["requirements"])
    # the JD is not kept in the session
    from app.sessions import store
    assert JD[:40] not in json.dumps(store.get(sid), default=str)


def test_workspace_endpoint_returns_targets_and_roadmaps(client):
    s = client.post("/api/resume/text", json={"text": resume("software_developer")}).json()
    assert client.get(f"/api/session/{s['session_id']}/workspace").json()["error"]["code"] == "analysis_not_found"
    a = client.post("/api/analyze", json={"session_id": s["session_id"], "text": s["text"], "preferences": {}}).json()
    w = client.get(f"/api/session/{a['session_id']}/workspace").json()
    assert w["target_careers"] == {} and isinstance(w["active_roadmaps"], dict)
    assert client.get("/api/session/missing/workspace").status_code == 404
