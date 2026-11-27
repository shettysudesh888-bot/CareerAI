"""CareerAI API (FastAPI). Run: uvicorn app.main:app --host 127.0.0.1 --port 8765 (from the backend folder)."""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__, accounts, config, embeddings, jd_match, salary
from .analysis import get_matcher, run_analysis
from .assistant import analysis_summary, external_answer, guided_answer
from .extraction import ExtractionError, extract, finalize
from .index import IndexUnavailable, get_index, index_error
from .prediction import get_predictor
from .roadmap import build_jobs, build_jobs_for_title, build_roadmap
from .schemas import AnalyzeIn, AssistantIn, AssistantOut, ExtractResponse, HealthOut, JobsIn, RoadmapIn, StandardRoadmapIn, TargetCareerIn, TextIn
from .sessions import store
from .validation import validate

log = logging.getLogger("careerai")


_WARM = {"state": "starting", "error": None}   # starting -> warming -> ready | failed


def _warm_up():
    _WARM["state"] = "warming"
    try:
        get_index(); get_predictor(); embeddings.get_model(); embeddings.encode(["warm up"])
        _WARM["state"] = "ready"
        log.info("CareerAI ready")
    except Exception as e:  # noqa: BLE001
        _WARM.update(state="failed", error=str(e))
        log.error("warm-up failed: %s", e)


@asynccontextmanager
async def lifespan(_app):
    threading.Thread(target=_warm_up, daemon=True).start()   # load model and index in the background
    yield


app = FastAPI(lifespan=lifespan, title="CareerAI API", version=__version__, description="Resume-to-occupation analysis with MiniLM + TF-IDF retrieval over O*NET.",
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "Authorization"])


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


@app.exception_handler(ApiError)
async def _api_error(_: Request, e: ApiError):
    return _err(e.status, e.code, e.message)


@app.exception_handler(accounts.AuthError)
async def _auth_error(_: Request, e: accounts.AuthError):
    return accounts.error_response(e)


@app.exception_handler(jd_match.JdError)
async def _jd_error(_: Request, e: jd_match.JdError):
    return _err(e.status, e.code, e.message)


@app.exception_handler(ExtractionError)
async def _extract_error(_: Request, e: ExtractionError):
    return _err(e.status, e.code, e.message)


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, e: RequestValidationError):
    first = e.errors()[0] if e.errors() else {}
    where = ".".join(str(x) for x in first.get("loc", [])[1:]) or "request"
    return _err(422, "invalid_request", f"Invalid {where}: {first.get('msg', 'bad input')}")


@app.exception_handler(StarletteHTTPException)
async def _http_error(_: Request, e: StarletteHTTPException):
    return _err(e.status_code, "not_found" if e.status_code == 404 else "http_error", str(e.detail))


@app.exception_handler(Exception)
async def _unhandled(_: Request, e: Exception):
    log.exception("unhandled error")
    return _err(500, "internal_error", "An unexpected error occurred. Please try again. If it persists, see docs/TROUBLESHOOTING.md.")


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    else:
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                                   "script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
    return resp


def _ready():
    try:
        get_index()
    except IndexUnavailable as e:
        raise ApiError(503, "index_unavailable", f"The O*NET occupation index is not available: {e}")
    try:
        embeddings.get_model()
    except embeddings.ModelUnavailable as e:
        raise ApiError(503, "model_unavailable", str(e))


def _session(sid: str) -> dict:
    s = store.get(sid)
    if not s:
        raise ApiError(404, "session_not_found", "This analysis session has expired or was cleared. Please start again.")
    return s


def _validate(text: str) -> dict:
    hits = 0
    try:
        hits = len(get_matcher().extract(text)["onet_software"])
    except IndexUnavailable:
        pass
    return validate(text, hits)


# ------------------------------------------------------------------------------------------------ routes
@app.get("/api/health", response_model=HealthOut)
def health():
    problems, model, idx, pred = [], {"loaded": embeddings.model_loaded(), "id": config.MINILM["model_id"], "revision": config.MINILM["revision"]}, {}, None
    try:
        model.update(embeddings.verify_model_files())
        model["verified"] = True
    except embeddings.ModelUnavailable as e:
        model["verified"] = False; problems.append(str(e))
    try:
        idx = get_index().describe()
        idx["available"] = True
        if idx["kind"] == "test_fixture":
            problems.append("The loaded catalog is the TEST FIXTURE, not O*NET data. Run the O*NET setup to build the real index.")
    except IndexUnavailable as e:
        idx = {"available": False, "error": index_error() or str(e)}
        problems.append(idx["error"])
    try:
        pred = get_predictor().describe() if idx.get("available") else None
    except Exception as e:  # noqa: BLE001
        problems.append(f"predictor: {e}")
    ok = model.get("verified") and idx.get("available") and pred is not None
    # "ready" means the model and index are loaded in memory, so an analysis starts immediately. While the
    # background warm-up runs, the frontend shows "Preparing models…" instead of treating the server as broken.
    ready = bool(ok and embeddings.model_loaded())
    warm = "ready" if ready else ("failed" if _WARM["state"] == "failed" else "warming")
    return {"status": "ok" if ok else "degraded", "app_version": __version__, "model": model, "index": idx, "predictor": pred,
            "sessions": store.count(), "problems": problems, "ready": ready, "warm_up": warm}


@app.get("/api/meta")
def meta():
    return {"limits": {"max_upload_mb": config.MAX_UPLOAD_MB, "max_pdf_pages": config.MAX_PDF_PAGES, "max_text_chars": config.MAX_TEXT_CHARS,
                       "session_ttl_minutes": config.SESSION_TTL_MINUTES, "accepted_types": [".pdf", ".docx", ".txt"]},
            "assistant": {"external_available": config.llm_configured(), "provider": config.llm_provider(),
                          "model": config.llm_model() if config.llm_configured() else None},
            "indeed_countries": ["us", "in", "uk", "ca", "au", "de", "sg", "ae", "ie", "nz"]}


@app.post("/api/resume/upload", response_model=ExtractResponse)
async def upload(file: UploadFile = File(...)):
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    data = await file.read(limit + 1)
    res = extract(file.filename or "", data)
    v = _validate(res["text"])
    sid = store.create(text=res["text"], source=res["source"], validation=v, analysis=None)
    return {"session_id": sid, **res, "validation": v}


@app.post("/api/resume/text", response_model=ExtractResponse)
def paste(body: TextIn):
    res = finalize(body.text, {"type": "pasted"})
    v = _validate(res["text"])
    if body.session_id and store.get(body.session_id):
        sid = body.session_id
        store.update(sid, text=res["text"], source=res["source"], validation=v, analysis=None, ai_roadmaps={}, active_roadmaps={}, target_careers={}, target_cache={})
    else:
        sid = store.create(text=res["text"], source=res["source"], validation=v, analysis=None)
    return {"session_id": sid, **res, "validation": v}


@app.post("/api/resume/validate")
def revalidate(body: TextIn):
    if not body.session_id:
        raise ApiError(422, "invalid_request", "session_id is required")
    s = _session(body.session_id)
    res = finalize(body.text, dict(s.get("source") or {}, edited=True))
    v = _validate(res["text"])
    store.update(body.session_id, text=res["text"], validation=v, source=res["source"], analysis=None, ai_roadmaps={}, active_roadmaps={}, target_careers={}, target_cache={})
    return {"session_id": body.session_id, "text": res["text"], "warnings": res["warnings"], "validation": v}


@app.post("/api/analyze")
def analyze(body: AnalyzeIn):
    s = _session(body.session_id)
    _ready()
    res = finalize(body.text, dict(s.get("source") or {}))
    v = _validate(res["text"])
    if v["decision"] == "REJECT":
        raise ApiError(422, "resume_rejected", "The text was rejected by validation: " + "; ".join(r["message"] for r in v["reasons"] if r["effect"] == "reject"))
    if v["decision"] == "REVIEW" and not body.confirm_review:
        raise ApiError(409, "confirmation_required", "Validation returned REVIEW. Confirm that this is your resume and the extracted text is correct.")
    a = run_analysis(res["text"], body.preferences.model_dump())
    a["validation"] = v
    store.update(body.session_id, text=res["text"], validation=v, analysis=a, ai_roadmaps={}, active_roadmaps={}, target_careers={}, target_cache={})
    return {"session_id": body.session_id, **a}


@app.get("/api/session/{session_id}/analysis")
def get_analysis(session_id: str):
    s = _session(session_id)
    if not s.get("analysis"):
        raise ApiError(404, "analysis_not_found", "No analysis has been run in this session yet.")
    return {"session_id": session_id, **s["analysis"]}


@app.get("/api/session/{session_id}/workspace")
def get_workspace(session_id: str):
    """Target careers and the roadmap shown for each career in this session, so a page reload restores them."""
    s = _session(session_id)
    if not s.get("analysis"):
        raise ApiError(404, "analysis_not_found", "No analysis has been run in this session yet.")
    return {"session_id": session_id, "target_careers": s.get("target_careers") or {}, "active_roadmaps": s.get("active_roadmaps") or {}}


@app.post("/api/jobs")
def jobs(body: JobsIn):
    s = _session(body.session_id)
    a = s.get("analysis")
    if not a:
        raise ApiError(404, "analysis_not_found", "Run an analysis first.")
    career = next((c for c in a["careers"] if c["code"] == body.code), None)
    is_target = False
    if not career:
        career = s.get("target_careers", {}).get(body.code)
        is_target = career is not None
    if not career:
        raise ApiError(422, "unknown_career", "That occupation is not one of this session's careers.")
    if not career.get("details", {}).get("custom_career") and body.code in get_index().by_code and career.get("match_type") != "related_onet":
        occ = get_index().by_code[body.code]
        j = build_jobs(occ, body.location, body.country)
    else:
        j = build_jobs_for_title(career["title"], career.get("sample_job_titles"), body.location, body.country)
    if is_target:
        tcs = dict(s.get("target_careers", {}))
        tcs[body.code] = {**career, "jobs": j}
        store.update(body.session_id, target_careers=tcs)
    else:
        for c in a["careers"]:
            if c["code"] == body.code:
                c["jobs"] = j
    return j


def _search_rank(o: dict, q: str, terms: list[str]) -> tuple:
    """Order autocomplete results: exact title, exact alternate job title, title phrase, title words, other."""
    title = o["title"].lower()
    alts = [t.lower() for t in o.get("job_titles", [])]
    sing = title.rstrip("s")
    if q in (title, sing):
        tier = 0
    elif q in alts or q.rstrip("s") in [a.rstrip("s") for a in alts]:
        tier = 1
    elif title.startswith(q):
        tier = 2
    elif q in title:
        tier = 3
    elif all(t in title for t in terms):
        tier = 4
    elif any(q in a for a in alts):
        tier = 5
    else:
        tier = 6
    return (tier, len(title), o["code"])


@app.get("/api/occupations")
def occupations(query: str = ""):
    """Searchable catalog for an explicit target without changing ML rankings."""
    idx = get_index()
    q = query.strip().lower()
    rows = idx.occupations
    if q:
        terms = q.split()
        rows = [o for o in rows if all(t in (o["title"] + " " + o["code"] + " " + " ".join(o.get("job_titles", []))).lower() for t in terms)]
        rows = sorted(rows, key=lambda o: _search_rank(o, q, terms))
    return {"occupations": [{"code": o["code"], "title": o["title"], "description": o["description"]} for o in rows[:30]]}


_TARGET_INFLIGHT: dict[str, threading.Event] = {}
_TARGET_LOCK = threading.Lock()


@app.post("/api/target-career")
def target_career(body: TargetCareerIn):
    s = _session(body.session_id)
    a = s.get("analysis")
    if not a:
        raise ApiError(404, "analysis_not_found", "Run an analysis first.")
    if not body.code and not body.query.strip():
        raise ApiError(422, "invalid_career_query", "Please enter a career title or select an occupation.")

    cache_key = f"{body.code or body.query.strip().lower()}|{body.clarification.strip().lower()}|{int(body.consent_external)}"
    if not body.force_refresh:
        cached = s.get("target_cache", {}).get(cache_key)
        if cached:
            if cached.get("status") == "ok" and cached.get("career"):
                c = cached["career"]
                store.update(body.session_id, target_careers={**s.get("target_careers", {}), c["code"]: c})
            return {**cached, "cached": True}

    flight_key = f"{body.session_id}:{cache_key}"
    owner = False
    with _TARGET_LOCK:
        ev = _TARGET_INFLIGHT.get(flight_key)
        if ev is None:
            ev = threading.Event()
            _TARGET_INFLIGHT[flight_key] = ev
            owner = True
    if not owner:
        ev.wait(timeout=config.GEMINI_TIMEOUT_SECONDS + 2)
        s_now = _session(body.session_id)
        cached_after = s_now.get("target_cache", {}).get(cache_key)
        if cached_after:
            return {**cached_after, "cached": True}

    try:
        from .target_career import build_open_target_career
        try:
            res = build_open_target_career(
                s["text"],
                a,
                body.query,
                body.preferences.model_dump(),
                code=body.code,
                clarification=body.clarification,
                consent_external=body.consent_external,
            )
        except ValueError as exc:
            raise ApiError(422, "invalid_career_query", str(exc)) from exc

        tcache = dict(s.get("target_cache", {}))
        tcache[cache_key] = res
        if res.get("status") == "ok" and res.get("career"):
            c = res["career"]
            active = dict(s.get("active_roadmaps", {}))
            active[c["code"]] = c["roadmap"]
            store.update(
                body.session_id,
                target_careers={**s.get("target_careers", {}), c["code"]: c},
                target_cache=tcache,
                active_roadmaps=active,
            )
        else:
            store.update(body.session_id, target_cache=tcache)
        return {**res, "cached": False}
    finally:
        if owner:
            with _TARGET_LOCK:
                ev_done = _TARGET_INFLIGHT.pop(flight_key, None)
                if ev_done:
                    ev_done.set()


_ROADMAP_INFLIGHT: dict[str, threading.Event] = {}
_ROADMAP_LOCK = threading.Lock()


def _find_career(s: dict, a: dict, code: str) -> dict:
    career = next((c for c in a["careers"] if c["code"] == code), None) or s.get("target_careers", {}).get(code)
    if not career:
        raise ApiError(422, "unknown_career", "Select a recommended or loaded target career first.")
    return career


def _occ_for_career(career: dict) -> dict:
    idx = get_index()
    if not career.get("details", {}).get("custom_career") and career["code"] in idx.by_code:
        return idx.by_code[career["code"]]
    return {
        "code": career["code"],
        "title": career["title"],
        "description": career.get("description", ""),
        "tasks": [{"text": t} for t in career.get("top_tasks", [])],
        "custom_career": True,
    }


def _build_standard_for(s: dict, a: dict, code: str, pace: str, weekly_hours: int, career_objective: str) -> dict:
    career = _find_career(s, a, code)
    occ = _occ_for_career(career)
    stage = (a.get("preferences") or {}).get("experience_stage") or None
    return build_roadmap(
        occ,
        career["requirements"],
        career.get("job_zone"),
        stage,
        pace=pace,
        weekly_hours=weekly_hours,
        career_objective=career_objective,
        improvements=a.get("improvements"),
    )


@app.post("/api/roadmap/standard")
def standard_roadmap(body: StandardRoadmapIn):
    """Rebuild the standard O*NET-based roadmap with updated learning preferences."""
    s = _session(body.session_id)
    a = s.get("analysis")
    if not a:
        raise ApiError(404, "analysis_not_found", "Run an analysis first.")
    rm = _build_standard_for(s, a, body.code, body.pace, body.weekly_hours, body.career_objective)
    active = dict(s.get("active_roadmaps", {}))
    active[body.code] = rm
    store.update(body.session_id, active_roadmaps=active)
    return {
        "mode": "standard",
        "roadmap": rm,
        "notice": "Standard O*NET-based roadmap updated for your learning preferences.",
        "cached": False,
    }


@app.post("/api/roadmap/ai")
def ai_roadmap(body: RoadmapIn):
    """Generate a personalized, schema-validated Gemini roadmap with session caching and O*NET fallback."""
    s = _session(body.session_id)
    a = s.get("analysis")
    if not a:
        raise ApiError(404, "analysis_not_found", "Run an analysis first.")
    if not config.llm_configured():
        raise ApiError(400, "external_not_configured", "Gemini is not configured. The O*NET-based roadmap remains available.")
    if not body.consent_external:
        raise ApiError(400, "consent_required", "Confirm consent before sending a redacted analysis summary to Gemini.")

    career = _find_career(s, a, body.code)
    cache_key = f"{body.code}|{body.pace}|{body.weekly_hours}|{body.career_objective.strip().lower()}"
    if not body.force_refresh:
        cached = s.get("ai_roadmaps", {}).get(cache_key)
        if cached:
            active = dict(s.get("active_roadmaps", {}))
            active[body.code] = cached
            store.update(body.session_id, active_roadmaps=active)
            return {
                "mode": "gemini",
                "roadmap": cached,
                "notice": "Loaded your cached AI-personalized roadmap for this session.",
                "cached": True,
            }

    # Prevent duplicate concurrent requests for the exact same session + key
    flight_key = f"{body.session_id}:{cache_key}"
    owner = False
    with _ROADMAP_LOCK:
        ev = _ROADMAP_INFLIGHT.get(flight_key)
        if ev is None:
            ev = threading.Event()
            _ROADMAP_INFLIGHT[flight_key] = ev
            owner = True
    if not owner:
        ev.wait(timeout=config.GEMINI_TIMEOUT_SECONDS + 2)
        s_now = _session(body.session_id)
        cached_after = s_now.get("ai_roadmaps", {}).get(cache_key)
        if cached_after:
            return {
                "mode": "gemini",
                "roadmap": cached_after,
                "notice": "Loaded your AI-personalized roadmap for this session.",
                "cached": True,
            }

    try:
        from . import gemini
        occ = _occ_for_career(career)
        stage = (a.get("preferences") or {}).get("experience_stage") or None
        summary = analysis_summary(a, body.code, target_careers=s.get("target_careers"))
        ca = career.get("custom_analysis") or {}
        # Compact, redacted target-career & profile context (never full resume or contact info)
        summary["target_career"] = {
            "code": career["code"],
            "title": career["title"],
            "description": career.get("description", "")[:400],
            "onet_url": career.get("onet_url"),
            "job_zone": career.get("job_zone"),
            "top_tasks": career.get("top_tasks", [])[:6],
            "evidenced_skills": (
                ca.get("evidenced_skills")
                or [r["name"] for r in career["requirements"]["items"] if r["status"] == "evidenced"][:12]
            ),
            "transferable_skills": ca.get("transferable_skills", []),
            "skills_to_develop": ca.get("skills_to_develop", []),
            "typical_tools": ca.get("typical_tools", []),
            "not_found_in_resume": [r["name"] for r in career["requirements"]["items"] if r["status"] == "not_found"][:12],
            "not_confirmed_from_wording": [r["name"] for r in career["requirements"]["items"] if r["status"] == "not_confirmed"][:12],
            "task_matches": [
                {"onet_task": tm["onet_task"], "similarity": tm["similarity"]}
                for tm in (career.get("evidence") or {}).get("task_matches", [])[:3]
            ],
        }
        summary["candidate_profile"] = {
            "career_stage": stage or "unspecified",
            "sections_detected": (a.get("validation") or {}).get("stats", {}).get("sections", []),
            "quality_improvements": [i["text"] for i in a.get("improvements", [])[:3]],
        }
        try:
            rm = gemini.roadmap(
                summary,
                occ,
                pace=body.pace,
                weekly_hours=body.weekly_hours,
                career_objective=body.career_objective,
                stage=stage,
            )
        except Exception as e:
            fallback_rm = _build_standard_for(s, a, body.code, body.pace, body.weekly_hours, body.career_objective)
            active = dict(s.get("active_roadmaps", {}))
            active[body.code] = fallback_rm
            store.update(body.session_id, active_roadmaps=active)
            reason = str(e).strip() if type(e).__name__ == "GeminiError" else f"provider error ({type(e).__name__})"
            clean_reason = reason.rstrip(".")
            return {
                "mode": "fallback",
                "roadmap": fallback_rm,
                "notice": f"AI personalization is unavailable ({clean_reason}). Showing the standard O*NET-based roadmap instead.",
                "cached": False,
            }

        cache = dict(s.get("ai_roadmaps", {}))
        cache[cache_key] = rm
        active = dict(s.get("active_roadmaps", {}))
        active[body.code] = rm
        store.update(body.session_id, ai_roadmaps=cache, active_roadmaps=active)
        return {
            "mode": "gemini",
            "roadmap": rm,
            "notice": "AI-personalized roadmap generated by Gemini from your redacted analysis summary and O*NET evidence.",
            "cached": False,
        }
    finally:
        if owner:
            with _ROADMAP_LOCK:
                ev_done = _ROADMAP_INFLIGHT.pop(flight_key, None)
                if ev_done:
                    ev_done.set()


@app.get("/api/assistant/config")
def assistant_config():
    return meta()["assistant"]


@app.post("/api/assistant", response_model=AssistantOut)
def assistant(body: AssistantIn):
    s = _session(body.session_id)
    a = s.get("analysis")
    if not a:
        raise ApiError(404, "analysis_not_found", "Run an analysis first; the assistant answers from your analysis.")
    if body.mode == "external":
        if not config.llm_configured():
            raise ApiError(400, "external_not_configured", "No external AI provider is configured on this server. The guided assistant is available.")
        if not body.consent_external:
            raise ApiError(400, "consent_required", "Tick the consent box to send a summary of your analysis to the external AI provider.")
        try:
            return external_answer(a, body.message, body.career_code, target_careers=s.get("target_careers"))
        except Exception as e:  # noqa: BLE001
            out = guided_answer(a, body.message, body.career_code, target_careers=s.get("target_careers"))
            out["notice"] = f"The external AI provider could not be reached ({type(e).__name__}); this is the guided answer instead."
            return out
    return guided_answer(a, body.message, body.career_code, target_careers=s.get("target_careers"))


@app.get("/api/report/{session_id}")
def report(session_id: str, career: str | None = None, layout: str = "full"):
    s = _session(session_id)
    a = s.get("analysis")
    if not a:
        raise ApiError(404, "analysis_not_found", "Run an analysis first.")
    if layout == "summary":
        from .summary_report import build_summary_pdf
        pdf = build_summary_pdf(a, career, target_careers=s.get("target_careers"), source=s.get("source"))
        return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="CareerAI_Summary.pdf"'})
    from .report import build_pdf
    pdf = build_pdf(a, career, active_roadmaps=s.get("active_roadmaps"), target_careers=s.get("target_careers"))
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="CareerAI_Report.pdf"'})


@app.delete("/api/session/{session_id}")
def delete_session(session_id: str):
    return {"deleted": store.delete(session_id)}


# Local accounts and saved history (must be registered before the /api catch-all below).
app.include_router(accounts.router)
# India salary ranges from Adzuna job ads (needs ADZUNA_APP_ID / ADZUNA_APP_KEY).
app.include_router(salary.router)
app.include_router(jd_match.router)


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "DELETE", "PUT", "PATCH"], include_in_schema=False)
def api_404(rest: str):
    raise ApiError(404, "not_found", f"Unknown API endpoint: /api/{rest}")


# ------------------------------------------------------------------------------------------------ frontend
if (config.FRONTEND_DIST / "index.html").is_file():
    if (config.FRONTEND_DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = (config.FRONTEND_DIST / path).resolve()
        if path and f.is_file() and config.FRONTEND_DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(config.FRONTEND_DIST / "index.html")
