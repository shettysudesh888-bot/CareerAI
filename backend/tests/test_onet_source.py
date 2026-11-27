import csv
import shutil

import pytest

from app.onet.source import CODE_RE, OnetFormatError, load_catalog


def test_fixture_catalog_parses(fixture_index):
    occs, cm, rep = load_catalog(fixture_index["raw"])
    assert len(occs) == 13
    assert all(CODE_RE.match(o["code"]) for o in occs)
    by = {o["code"]: o for o in occs}
    assert by["15-1252.00"]["title"] == "Software Developers"
    assert rep["essential_skills_scales"]["importance"] == "IM"
    assert by["15-1252.00"]["essential_skills"][0]["importance"] >= by["15-1252.00"]["essential_skills"][-1]["importance"]
    assert by["15-1252.00"]["tasks"][0]["type"] == "Core"


def test_missing_data_is_flagged_not_invented(fixture_index):
    occs, _, _ = load_catalog(fixture_index["raw"])
    o = {x["code"]: x for x in occs}["15-1299.00"]
    assert o["tasks"] == [] and o["software"] == [] and o["essential_skills"] == []
    assert o["data_availability"] == {"description": True, "tasks": False, "software": False, "essential_skills": False,
                                      "transferable_skills": False, "knowledge": False, "job_zone": False}


def test_row_count_mismatch_is_reported(fixture_index):
    _, _, rep = load_catalog(fixture_index["raw"], {"occupation_data.csv": 1016})
    assert any("official dictionary states 1016" in w for w in rep["warnings"])


def test_missing_column_raises(fixture_index, tmp_path):
    d = tmp_path / "bad"
    shutil.copytree(fixture_index["raw"], d)
    with open(d / "occupation_data.csv", "w", newline="") as f:
        csv.writer(f).writerows([["O*NET-SOC Code", "Title"], ["15-1252.00", "Software Developers"]])
    with pytest.raises(OnetFormatError, match="missing columns"):
        load_catalog(d)


def test_invalid_code_raises(fixture_index, tmp_path):
    d = tmp_path / "bad2"
    shutil.copytree(fixture_index["raw"], d)
    with open(d / "occupation_data.csv", "a", newline="") as f:
        csv.writer(f).writerow(["15-125X.00", "Bad", "Bad"])
    with pytest.raises(OnetFormatError, match="invalid O\\*NET-SOC codes"):
        load_catalog(d)


def test_database_style_headers_accepted(fixture_index, tmp_path):
    d = tmp_path / "db"
    shutil.copytree(fixture_index["raw"], d)
    rows = list(csv.reader(open(d / "occupation_data.csv")))
    rows[0] = ["onetsoc_code", "title", "description"]
    csv.writer(open(d / "occupation_data.csv", "w", newline="")).writerows(rows)
    occs, _, _ = load_catalog(d)
    assert len(occs) == 13
