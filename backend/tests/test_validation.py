import pytest

from app.validation import validate
from tests.conftest import resume


@pytest.mark.parametrize("name,hits,expected", [
    ("software_developer", 8, "ACCEPT"), ("registered_nurse", 1, "ACCEPT"), ("accountant", 3, "ACCEPT"),
    ("fresher_civil", 2, "ACCEPT"), ("career_changer", 2, "ACCEPT"),
    ("cover_letter", 0, "REJECT"), ("recipe", 0, "REJECT"), ("short_note", 2, "REJECT"),
])
def test_decisions(name, hits, expected):
    v = validate(resume(name), hits)
    assert v["decision"] == expected, v
    assert v["reasons"] and all(r["message"] for r in v["reasons"])


def test_review_for_thin_resume_like_text():
    t = ("Skills\nPython, SQL and Excel for reporting. I enjoy solving problems with data and learning new analysis tools every week, "
         "and I have built small dashboards for a student society to track membership numbers and event attendance over two terms.")
    assert validate(t, 3)["decision"] == "REVIEW"


def test_fresher_without_work_history_is_accepted():
    v = validate(resume("fresher_civil"), 1)
    assert v["decision"] == "ACCEPT" and "education" in v["stats"]["sections"] and "projects" in v["stats"]["sections"]


def test_cover_letter_reason_is_explained():
    v = validate(resume("cover_letter"), 0)
    assert any(r["code"] == "cover_letter" for r in v["reasons"])


def test_placeholder_and_code_rejected():
    assert validate("Lorem ipsum dolor sit amet " * 20)["decision"] == "REJECT"
    code = "\n".join(["import os", "def f(x):", "    return x;", "class A:", "    pass;"] * 10)
    assert validate(code)["reasons"][0]["code"] == "source_code"
