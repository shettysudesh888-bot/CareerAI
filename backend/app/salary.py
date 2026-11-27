"""India salary ranges from real job ads, via the Adzuna API (https://developer.adzuna.com).

GET /api/salary?title=Data+Analyst&city=Pune

Only ads where the employer posted a salary are used. Adzuna's own salary *estimates*
(salary_is_predicted = 1) are skipped, so every number comes from a real ad. If too few
ads have a posted salary, the answer is "no_data" and the app shows no number.

Keys come from the environment or the project .env file (never from the frontend):
    ADZUNA_APP_ID=...
    ADZUNA_APP_KEY=...
Free keys: https://developer.adzuna.com/signup. Adzuna's terms ask non-commercial users to
credit "The Adzuna API" with a link, which the job cards do. Commercial use needs a licence.
"""
from __future__ import annotations

import logging
import os
import statistics
import threading
import time
from typing import Any

import httpx
from fastapi import APIRouter, Query

from . import config  # noqa: F401  (loads the project .env before the keys are read)

log = logging.getLogger("careerai.salary")

API_URL = "https://api.adzuna.com/v1/api/jobs/in/search/{page}"
SOURCE = {"name": "Adzuna", "label": "Salary data from the Adzuna API", "url": "https://www.adzuna.in"}
PAGES = 2                 # up to 100 ads per title and city
PER_PAGE = 50             # Adzuna's maximum page size
MIN_ADS = 5               # fewer ads with a posted salary than this -> "no_data"
CACHE_SECONDS = 24 * 3600
TIMEOUT_SECONDS = 10.0
# Plausible annual pay in rupees. Ads outside this band are typos or monthly figures, so they are dropped.
MIN_ANNUAL, MAX_ANNUAL = 60_000, 50_000_000

# CareerAI's city chips -> the place name Adzuna India uses. "Remote" searches all of India.
CITY_ALIASES = {"bengaluru": "Bangalore", "delhi ncr": "Delhi", "gurugram": "Gurgaon", "remote": ""}

router = APIRouter(prefix="/api")
_cache: dict[tuple[str, str], tuple[float, dict]] = {}
_lock = threading.Lock()
_transport: httpx.BaseTransport | None = None   # tests swap in an httpx.MockTransport


def _keys() -> tuple[str, str]:
    return os.environ.get("ADZUNA_APP_ID", "").strip(), os.environ.get("ADZUNA_APP_KEY", "").strip()


def configured() -> bool:
    return all(_keys())


def _where(city: str) -> str:
    c = city.strip()
    return CITY_ALIASES.get(c.lower(), c)


def _percentile(sorted_vals: list[float], p: float) -> float:
    """Linear-interpolated percentile of an already sorted list."""
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * p
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def _ad_salary(ad: dict) -> float | None:
    """The midpoint of an ad's posted salary in rupees per year, or None if it has no usable posted salary."""
    if str(ad.get("salary_is_predicted", "0")) == "1":
        return None
    vals = [v for v in (ad.get("salary_min"), ad.get("salary_max")) if isinstance(v, (int, float)) and v > 0]
    if not vals:
        return None
    mid = sum(vals) / len(vals)
    return mid if MIN_ANNUAL <= mid <= MAX_ANNUAL else None


def summarise(ads: list[dict]) -> dict | None:
    """Middle-half range (25th to 75th percentile) and median of posted salaries. None if there are too few ads.
    Duplicate ads (same id) are counted once."""
    seen: set[str] = set()
    vals: list[float] = []
    for ad in ads:
        key = str(ad.get("id") or id(ad))
        if key in seen:
            continue
        seen.add(key)
        v = _ad_salary(ad)
        if v is not None:
            vals.append(v)
    if len(vals) < MIN_ADS:
        return None
    vals.sort()
    return {
        "low": round(_percentile(vals, 0.25), -3),
        "median": round(statistics.median(vals), -3),
        "high": round(_percentile(vals, 0.75), -3),
        "sample_size": len(vals),
    }


def _fetch(title: str, where: str) -> list[dict]:
    app_id, app_key = _keys()
    ads: list[dict] = []
    with httpx.Client(timeout=TIMEOUT_SECONDS, transport=_transport) as client:
        for page in range(1, PAGES + 1):
            params: dict[str, Any] = {"app_id": app_id, "app_key": app_key, "what": title, "results_per_page": PER_PAGE,
                                      "salary_include_unknown": 0, "content-type": "application/json"}
            if where:
                params["where"] = where
            r = client.get(API_URL.format(page=page), params=params)
            r.raise_for_status()
            batch = r.json().get("results") or []
            ads.extend(batch)
            if len(batch) < PER_PAGE:
                break
    return ads


def salary_range(title: str, city: str = "") -> dict:
    title = " ".join(title.split())[:120]
    city = " ".join(city.split())[:120]
    where = _where(city)
    base = {"title": title, "location": f"{city}, India" if where else "India", "currency": "INR", "period": "year", "source": SOURCE}
    if not title:
        return {**base, "status": "no_data"}
    if not configured():
        return {**base, "status": "not_configured"}

    key = (title.lower(), where.lower())
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < CACHE_SECONDS:
            return hit[1]
    try:
        ads = _fetch(title, where)
    except (httpx.HTTPError, ValueError) as e:
        # Never log the request URL: it carries the API key.
        log.warning("Adzuna salary lookup failed for %r in %r: %s", title, where or "India", type(e).__name__)
        return {**base, "status": "error"}   # errors are not cached, so the next view retries
    stats = summarise(ads)
    out = {**base, "status": "ok", **stats, "fetched_at": int(now)} if stats else {**base, "status": "no_data", "fetched_at": int(now)}
    with _lock:
        _cache[key] = (now, out)
    return out


def reset_for_tests() -> None:
    with _lock:
        _cache.clear()


@router.get("/salary")
def salary(title: str = Query("", max_length=200), city: str = Query("", max_length=200)):
    return salary_range(title, city)
