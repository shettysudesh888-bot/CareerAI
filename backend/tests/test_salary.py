"""India salary ranges (app/salary.py). Adzuna is mocked, so these tests need no key and no network."""
from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import salary


def _ad(i: int, lo: float | None, hi: float | None, predicted: str = "0") -> dict:
    return {"id": str(i), "salary_min": lo, "salary_max": hi, "salary_is_predicted": predicted}


@pytest.fixture()
def api(monkeypatch):
    """A tiny app with only the salary router, plus a recorder of the requests sent to Adzuna."""
    monkeypatch.setenv("ADZUNA_APP_ID", "test-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-key")
    salary.reset_for_tests()
    calls: list[httpx.Request] = []
    state = {"ads": [], "status": 200}

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(state["status"], json={"results": state["ads"]})

    monkeypatch.setattr(salary, "_transport", httpx.MockTransport(handler))
    app = FastAPI()
    app.include_router(salary.router)
    yield TestClient(app), calls, state
    salary.reset_for_tests()


def test_not_configured_without_keys(monkeypatch):
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    monkeypatch.delenv("ADZUNA_APP_KEY", raising=False)
    salary.reset_for_tests()
    out = salary.salary_range("Data Analyst", "Pune")
    assert out["status"] == "not_configured"
    assert "low" not in out


def test_range_from_posted_salaries_only(api):
    client, calls, state = api
    # Six real ads (midpoints 4, 5, 6, 7, 8, 9 lakh), one Adzuna estimate and one with no salary.
    state["ads"] = [_ad(i, (3 + i) * 100_000, (5 + i) * 100_000) for i in range(6)]
    state["ads"] += [_ad(98, 9_000_000, 9_000_000, predicted="1"), _ad(99, None, None)]
    r = client.get("/api/salary", params={"title": "Data Analyst", "city": "Bengaluru"})
    assert r.status_code == 200
    out = r.json()
    assert out["status"] == "ok"
    assert out["sample_size"] == 6
    assert out["median"] == 650_000
    assert out["low"] == 525_000 and out["high"] == 775_000
    assert out["currency"] == "INR" and out["period"] == "year"
    assert out["location"] == "Bengaluru, India"
    assert out["source"]["name"] == "Adzuna"
    # India endpoint, Adzuna's city spelling, and keys sent only to Adzuna.
    q = calls[0].url.params
    assert "/jobs/in/search/1" in calls[0].url.path
    assert q["where"] == "Bangalore" and q["what"] == "Data Analyst"
    assert "test-key" not in r.text


def test_too_few_ads_is_no_data(api):
    client, _, state = api
    state["ads"] = [_ad(i, 500_000, 700_000) for i in range(salary.MIN_ADS - 1)]
    out = client.get("/api/salary", params={"title": "Astronomer"}).json()
    assert out["status"] == "no_data"
    assert "median" not in out
    assert out["location"] == "India"


def test_implausible_and_duplicate_ads_dropped(api):
    client, _, state = api
    good = [_ad(i, 600_000, 800_000) for i in range(5)]
    state["ads"] = good + good + [_ad(50, 25_000, 30_000), _ad(51, 90_000_000, 99_000_000)]
    out = client.get("/api/salary", params={"title": "Nurse"}).json()
    assert out["status"] == "ok" and out["sample_size"] == 5
    assert out["median"] == 700_000


def test_remote_searches_all_india(api):
    client, calls, state = api
    state["ads"] = []
    client.get("/api/salary", params={"title": "Developer", "city": "Remote"})
    assert "where" not in calls[0].url.params


def test_results_are_cached(api):
    client, calls, state = api
    state["ads"] = [_ad(i, 500_000, 700_000) for i in range(6)]
    client.get("/api/salary", params={"title": "Data Analyst", "city": "Pune"})
    n = len(calls)
    client.get("/api/salary", params={"title": "data analyst", "city": "Pune"})
    assert len(calls) == n


def test_upstream_error_is_reported_and_not_cached(api):
    client, calls, state = api
    state["status"] = 500
    assert client.get("/api/salary", params={"title": "Chef"}).json()["status"] == "error"
    state["status"], state["ads"] = 200, [_ad(i, 300_000, 400_000) for i in range(6)]
    assert client.get("/api/salary", params={"title": "Chef"}).json()["status"] == "ok"
