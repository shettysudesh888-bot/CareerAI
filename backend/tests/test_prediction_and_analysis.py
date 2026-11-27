import re

import numpy as np
import pytest

from app.analysis import run_analysis
from app.index import get_index
from app.prediction import get_predictor
from app.quality import assess
from app.roadmap import INDEED_DOMAINS, build_jobs, job_links
from app.skills import SkillMatcher, build_software_vocab, software_keys
from tests.conftest import resume

EXPECTED = {"software_developer": "15-1252.00", "registered_nurse": "29-1141.00", "accountant": "13-2011.00",
            "fresher_civil": "17-2051.00", "career_changer": "25-2021.00"}


@pytest.mark.parametrize("name,code", EXPECTED.items())
def test_top1_on_fixture_catalog(fixture_index, name, code):
    r = get_predictor().rank(resume(name), 3)
    assert r[0].code == code
    assert len({x.code for x in r}) == 3, "top-3 must be distinct"
    assert [x.rank for x in r] == [1, 2, 3] and r[0].primary_score >= r[1].primary_score >= r[2].primary_score


def test_codes_map_to_official_titles(fixture_index):
    idx = get_index()
    a = run_analysis(resume("software_developer"))
    for c in a["careers"]:
        assert idx.by_code[c["code"]]["title"] == c["title"]
        assert re.fullmatch(r"\d{2}-\d{4}\.\d{2}", c["code"])
        assert c["onet_url"].endswith(c["code"])


def test_scores_are_documented_similarities(fixture_index):
    a = run_analysis(resume("accountant"))
    top = a["careers"][0]
    assert set(top["scores"]) >= {"combined", "semantic", "lexical"}
    assert -1 <= top["scores"]["semantic"] <= 1 and 0 <= top["scores"]["lexical"] <= 1
    assert "not a probability" in a["predictor"]["score_semantics"]
    assert "not probabilities" in a["notices"]["similarity"]


def test_semantic_score_is_genuine_minilm_cosine(fixture_index):
    from app import embeddings
    text = resume("registered_nurse")
    from app.textutil import redact_contact
    r = embeddings.encode_document(redact_contact(text))
    idx = get_index()
    top = get_predictor().rank(text, 1)[0]
    assert abs(float(idx.occ_emb[idx.pos[top.code]] @ r) - top.scores["semantic"]) < 1e-5


def test_evidence_links_resume_to_onet_tasks(fixture_index):
    a = run_analysis(resume("software_developer"))
    tm = a["careers"][0]["evidence"]["task_matches"]
    assert tm and all(e["similarity"] >= 0.35 for e in tm)
    tasks = {t["text"] for t in get_index().by_code["15-1252.00"]["tasks"]}
    assert all(e["onet_task"] in tasks and e["resume_text"] in resume("software_developer") for e in tm)


def test_interest_reranking_is_opt_in_and_labelled(fixture_index):
    base = get_predictor().rank(resume("career_changer"), 3, {"interests": "graphic design, logos and branding"})
    assert "interest" not in base[0].scores
    rr = get_predictor().rank(resume("career_changer"), 3, {"interests": "graphic design, logos and branding", "use_interests_for_ranking": True})
    assert "interest" in rr[0].scores and rr[0].details["interest_reranking"] is True


def test_weak_match_is_reported_honestly(fixture_index):
    t = ("EXPERIENCE\nVolunteer at a local animal shelter, 2023 - 2025. Walked dogs, cleaned kennels and fed cats every weekend.\n"
         "EDUCATION\nHigh school diploma, 2022\nSKILLS\nAnimal care, patience, punctuality")
    a = run_analysis(t)
    assert a["careers"][0]["strength"] in {"weak", "moderate"}
    if a["careers"][0]["strength"] == "weak":
        assert "exploratory" in a["match_quality"]["message"]


def test_skill_statuses_and_evidence(fixture_index):
    a = run_analysis(resume("software_developer"))
    items = a["careers"][0]["requirements"]["items"]
    py = next(i for i in items if i["name"] == "Python")
    assert py["status"] == "evidenced" and "Python" in py["evidence"]["text"] and not py["evidence"]["text"].startswith("-")
    k8 = next(i for i in items if i["name"] == "Kubernetes")
    assert k8["status"] == "evidenced"
    statuses = {i["status"] for i in items}
    assert statuses <= {"evidenced", "not_found", "not_confirmed"}
    for i in items:
        if i["category"] == "software":
            assert i["status"] in {"evidenced", "not_found"}
        else:
            assert i["status"] in {"evidenced", "not_confirmed"} and i["importance"] >= 3.0
    assert "does not mean" in a["notices"]["skills"].lower() or "neither means" in a["notices"]["skills"].lower()


def test_no_requirements_invented_for_sparse_occupation(fixture_index):
    from app.analysis import get_matcher
    occ = get_index().by_code["15-1299.00"]
    r = get_matcher().requirements(occ, get_matcher().extract("Python developer"), [], np.zeros((0, 384), np.float32))
    assert r["listed"] == 0 and r["items"] == [] and "no software, skill or knowledge" in r["data_note"]
    from app.roadmap import build_roadmap
    rm = build_roadmap(occ, r, None, None)
    assert rm["data_note"] and rm["mode"] == "standard"
    assert 3 <= len(rm["phases"]) <= 6


def test_roadmap_items_are_labelled(fixture_index):
    a = run_analysis(resume("fresher_civil"), {"experience_stage": "fresher"})
    rm = a["careers"][0]["roadmap"]
    assert rm["mode"] == "standard"
    assert 3 <= rm["phase_count"] <= 6 and len(rm["phases"]) == rm["phase_count"]
    assert rm["preferences"]["career_objective"] == "first_role"
    seen_ids = set()
    for idx, p in enumerate(rm["phases"], start=1):
        assert p["phase_number"] == idx
        assert p["id"] not in seen_ids
        seen_ids.add(p["id"])
        assert p["objective"] and p["topics"] and p["actions"] and p["deliverable"] and p["milestone"]
        for act in p["actions"]:
            assert act["id"] not in seen_ids
            seen_ids.add(act["id"])
    assert "preparation" in rm["phases"][-1]["title"].lower() or "readiness" in rm["phases"][-1]["title"].lower()


def test_comparison_covers_all_three(fixture_index):
    a = run_analysis(resume("registered_nurse"))
    assert [r["rank"] for r in a["comparison"]] == [1, 2, 3]
    for r in a["comparison"]:
        assert {"primary_score", "semantic_similarity", "requirements_listed", "requirements_evidenced", "job_zone", "not_found", "not_confirmed"} <= set(r)


def test_job_links_exact():
    j = job_links("Software Developers", "Pune, India", "in")
    assert j["linkedin"] == "https://www.linkedin.com/jobs/search/?keywords=Software+Developers&location=Pune%2C+India"
    assert j["indeed"] == "https://in.indeed.com/jobs?q=Software+Developers&l=Pune%2C+India"
    j = job_links("C++ Developer", "", "zz")
    assert j["indeed"] == "https://www.indeed.com/jobs?q=C%2B%2B+Developer" and "location" not in j["linkedin"]
    assert set(INDEED_DOMAINS) >= {"us", "in", "uk"}


def test_job_keywords_from_onet_titles(fixture_index):
    occ = get_index().by_code["25-2021.00"]
    j = build_jobs(occ, "Boston", "us")
    assert j["keywords"][0] == "Elementary School Teachers" and set(j["keywords"][1:]) <= set(occ["job_titles"])
    assert "not verified job vacancies" in j["notice"]


def test_quality_score_is_labelled_heuristic():
    q = assess(resume("software_developer"), 8, 10, 6)
    assert 0 <= q["score"] <= 100 and len(q["dimensions"]) == 5
    assert "not an ATS" in q["disclaimer"] and "hiring probability" in q["disclaimer"]


def test_rewrites_never_invent_facts():
    q = assess(resume("software_developer"), 8, 10, 6)
    rw = {r["original"]: r["suggestion"] for r in q["rewrites"]}
    s = rw["Responsible for developing REST APIs in Python and Java for the payments platform"]
    assert s.startswith("Developed REST APIs in Python and Java for the payments platform")
    assert "[add a measurable result" in s and "[X%]" in s
    assert rw["Worked on bug fixes for the customer portal written in JavaScript"].startswith("Contributed to bug fixes")
    assert rw["I wrote scripts to automate nightly data exports"].startswith("Wrote scripts")
    for orig, sug in rw.items():
        digits_new = set(re.findall(r"\d+", sug)) - set(re.findall(r"\d+", orig))
        assert not digits_new, f"rewrite introduced numbers: {sug}"


def test_software_keys():
    assert "aws" in software_keys("Amazon Web Services AWS software")
    assert "excel" in software_keys("Microsoft Excel")
    assert "word" not in software_keys("Microsoft Word")
    assert software_keys("R") == []
    assert "c++" in software_keys("C++")


def test_single_word_element_not_matched_inside_degree(fixture_index):
    a = run_analysis(resume("software_developer"))
    ds = next(c for c in a["careers"] if c["code"] == "15-2051.00")
    sci = [i for i in ds["requirements"]["items"] if i["name"] == "Science"]
    assert sci and sci[0]["status"] == "not_confirmed"


def test_markdown_skill_heading_and_ambiguous_clinical_terms_are_safe():
    vocab = build_software_vocab([{"software": [{"name": "BLS Software Invoice!"}, {"name": "Oracle Clinical"}]}])
    matcher = SkillMatcher(vocab, [], np.zeros((0, 384), np.float32), {})
    extracted = matcher.extract("## Technical Skills\n- Basic Life Support (BLS)\n- Clinical documentation\n- Python\nLICENSES\nRegistered Nurse License; Basic Life Support (BLS)\n")
    assert [item["name"] for item in extracted["listed"]] == ["Basic Life Support (BLS)", "Clinical documentation", "Python"]
    assert extracted["onet_software"] == []


def test_nursing_task_language_produces_cautious_skill_evidence(fixture_index):
    a = run_analysis(resume("registered_nurse"))
    nurse = next(c for c in a["careers"] if c["code"] == "29-1141.00")
    abstract = [r for r in nurse["requirements"]["items"] if r["category"] != "software"]
    # Since 2026-11-27 sentence similarity between 0.33 and 0.40 is shown as related wording (not confirmed);
    # nursing statements must still surface either confirmed or related sentence evidence.
    assert any(r["evidence"] and r["evidence"]["type"] in ("semantic", "related") for r in abstract)
    assert all(r["status"] == "not_confirmed" for r in abstract if r["evidence"] and r["evidence"]["type"] == "related")
