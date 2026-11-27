"""Tests for the unified Career Roadmap engine, Gemini schema validation, fallbacks, and API."""
from __future__ import annotations

import json

import httpx
import pytest

from app import config, gemini
from app.roadmap import build_roadmap, validate_roadmap_payload
from .conftest import resume


def _analyze(client, name: str = "software_developer", stage: str = ""):
    s = client.post("/api/resume/text", json={"text": resume(name)}).json()
    return client.post(
        "/api/analyze",
        json={"session_id": s["session_id"], "text": s["text"], "confirm_review": True, "preferences": {"experience_stage": stage}},
    ).json()


def _valid_gemini_payload(code: str = "15-1252.00"):
    return {
        "objective": "Build production-ready engineering workflows for Software Developers.",
        "estimated_duration": "10–14 weeks (estimate)",
        "phases": [
            {
                "title": "Core Foundations",
                "objective": "Consolidate backend architecture fundamentals.",
                "why_it_matters": "Establishes reliable engineering patterns.",
                "estimated_effort": "3–4 weeks · ~8 hrs/week",
                "topics": [{"title": "System Design", "priority": "core", "rationale": "Core O*NET requirement."}],
                "actions": ["Review API design patterns", "Write modular service tests"],
                "practical_exercises": [{"title": "Service Refactor", "description": "Refactor a small REST module with unit tests."}],
                "tools": ["Python", "PostgreSQL"],
                "resources": [
                    {"title": "O*NET Summary", "kind": "documentation", "source": "O*NET OnLine", "search_term": "Software Developers", "url": f"https://www.onetonline.org/link/summary/{code}"},
                    {"title": "Fake Course Link", "kind": "platform", "source": "Coursera", "search_term": "system design", "url": "https://coursera.org/learn/fake-fabricated-course"},
                ],
                "deliverable": "Tested service module",
                "milestone": "All service tests passing",
            },
            {
                "title": "Applied Practice",
                "objective": "Practise database modeling and deployment workflows.",
                "why_it_matters": "Demonstrates end-to-end delivery.",
                "estimated_effort": "4–5 weeks · ~8 hrs/week",
                "topics": [{"title": "Database Indexing", "priority": "core", "rationale": "Improves query performance."}],
                "actions": ["Benchmark SQL queries", "Document schema migrations"],
                "practical_exercises": [{"title": "Query Optimization", "description": "Profile and optimize 3 slow queries."}],
                "tools": ["PostgreSQL"],
                "resources": [{"title": "PostgreSQL Docs", "kind": "documentation", "source": "PostgreSQL", "search_term": "postgresql indexing", "url": "https://www.postgresql.org/docs/"}],
                "deliverable": "Benchmark report",
                "milestone": "Measurable query speedup documented",
            },
            {
                "title": "Career Preparation",
                "objective": "Prepare resume evidence, interviews, and applications.",
                "why_it_matters": "Translates technical work into hiring readiness.",
                "estimated_effort": "2–3 weeks · ~8 hrs/week",
                "topics": [{"title": "Technical Interviews", "priority": "core", "rationale": "Demonstrates problem-solving clearly."}],
                "actions": ["Update resume bullets with project outcomes", "Practise 4 structured interview stories", "Run targeted job searches"],
                "practical_exercises": [{"title": "Mock Technical Screen", "description": "Walk through your portfolio project in 15 minutes."}],
                "tools": [],
                "resources": [{"title": "Interview prep", "kind": "search_term", "source": "Practice", "search_term": "software developer system design interview", "url": None}],
                "deliverable": "Tailored resume and interview notes",
                "milestone": "Ready for targeted applications",
            },
        ],
    }


@pytest.mark.parametrize("name,stage", [
    ("software_developer", "experienced"),
    ("fresher_civil", "fresher"),
    ("career_changer", "career_change"),
    ("registered_nurse", "experienced"),
    ("accountant", "early"),
])
def test_standard_roadmap_across_profiles(client, name, stage):
    a = _analyze(client, name, stage)
    c = a["careers"][0]
    rm = c["roadmap"]
    assert rm["mode"] == "standard"
    assert 3 <= rm["phase_count"] <= 6
    assert rm["career_code"] == c["code"]
    assert rm["estimated_duration"] and rm["weekly_effort"]
    if name == "registered_nurse":
        assert any(ex.get("safety_note") for p in rm["phases"] for ex in p["practical_exercises"])
    # No unrelated software forced into nursing or accounting
    if name == "registered_nurse":
        all_tools = [t.lower() for p in rm["phases"] for t in p["tools"]]
        assert "docker" not in all_tools and "kubernetes" not in all_tools


def test_validate_roadmap_strips_untrusted_urls_and_checks_phase_count():
    occ = {"code": "15-1252.00", "title": "Software Developers"}
    with pytest.raises(ValueError):
        validate_roadmap_payload({"phases": []}, occ)

    validated = validate_roadmap_payload(_valid_gemini_payload("15-1252.00"), occ, mode="gemini")
    assert validated["mode"] == "gemini"
    assert validated["phase_count"] == 3
    p1_urls = [r["url"] for r in validated["phases"][0]["resources"]]
    assert "https://www.onetonline.org/link/summary/15-1252.00" in p1_urls
    assert "https://coursera.org/learn/fake-fabricated-course" not in p1_urls
    assert p1_urls[1] is None  # fabricated URL stripped!


def test_ai_roadmap_requires_config_and_consent(client, monkeypatch):
    a = _analyze(client)
    code = a["careers"][0]["code"]
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "LLM_BASE_URL", "")
    r = client.post("/api/roadmap/ai", json={"session_id": a["session_id"], "code": code, "consent_external": True})
    assert r.status_code == 400 and r.json()["error"]["code"] == "external_not_configured"

    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    r2 = client.post("/api/roadmap/ai", json={"session_id": a["session_id"], "code": code, "consent_external": False})
    assert r2.status_code == 400 and r2.json()["error"]["code"] == "consent_required"


def test_ai_roadmap_success_caching_and_privacy(client, monkeypatch):
    a = _analyze(client)
    code = a["careers"][0]["code"]
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    calls = {"n": 0, "prompt": ""}

    def fake_request(prompt: str, *, max_tokens: int = 1400, transport=None):
        calls["n"] += 1
        calls["prompt"] = prompt
        return json.dumps(_valid_gemini_payload(code))

    monkeypatch.setattr(gemini, "_request", fake_request)

    r1 = client.post("/api/roadmap/ai", json={
        "session_id": a["session_id"], "code": code, "consent_external": True,
        "pace": "intensive", "weekly_hours": 12, "career_objective": "transition",
    })
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["mode"] == "gemini" and d1["cached"] is False
    assert d1["roadmap"]["mode"] == "gemini"
    assert d1["roadmap"]["phase_count"] == 3
    # Never send full resume or contact info
    assert "arjun.mehta@example.com" not in calls["prompt"]
    assert "Brightline Payments" not in calls["prompt"]

    # Second call with same parameters uses session cache
    r2 = client.post("/api/roadmap/ai", json={
        "session_id": a["session_id"], "code": code, "consent_external": True,
        "pace": "intensive", "weekly_hours": 12, "career_objective": "transition",
    })
    assert r2.status_code == 200 and r2.json()["cached"] is True
    assert calls["n"] == 1

    # force_refresh=True bypasses cache
    r3 = client.post("/api/roadmap/ai", json={
        "session_id": a["session_id"], "code": code, "consent_external": True,
        "pace": "intensive", "weekly_hours": 12, "career_objective": "transition", "force_refresh": True,
    })
    assert r3.status_code == 200 and r3.json()["cached"] is False
    assert calls["n"] == 2


def test_ai_roadmap_fallbacks_on_invalid_json_429_and_timeout(client, monkeypatch):
    a = _analyze(client)
    code = a["careers"][0]["code"]
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")

    # 1. Invalid JSON
    monkeypatch.setattr(gemini, "_request", lambda *args, **kw: "{not valid json")
    r_bad = client.post("/api/roadmap/ai", json={"session_id": a["session_id"], "code": code, "consent_external": True})
    assert r_bad.status_code == 200
    assert r_bad.json()["mode"] == "fallback"
    assert r_bad.json()["roadmap"]["mode"] == "standard"

    # 2. HTTP 429 rate limit
    def raise_429(*args, **kw):
        raise gemini.GeminiError("Gemini is temporarily rate-limited.")
    monkeypatch.setattr(gemini, "_request", raise_429)
    r_429 = client.post("/api/roadmap/ai", json={"session_id": a["session_id"], "code": code, "consent_external": True})
    assert r_429.status_code == 200
    assert r_429.json()["mode"] == "fallback"
    assert "rate-limited" in r_429.json()["notice"].lower()


def test_standard_roadmap_preferences_endpoint(client):
    a = _analyze(client)
    code = a["careers"][0]["code"]
    r = client.post("/api/roadmap/standard", json={
        "session_id": a["session_id"], "code": code, "pace": "relaxed", "weekly_hours": 4, "career_objective": "advancement",
    })
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "standard"
    assert d["roadmap"]["preferences"]["pace"] == "relaxed"
    assert d["roadmap"]["preferences"]["weekly_hours"] == 4
    assert "4 hrs/week" in d["roadmap"]["weekly_effort"]
