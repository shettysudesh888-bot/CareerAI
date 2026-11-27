"""Central configuration. Values come from environment variables or the project-level `.env` file."""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader (KEY=VALUE lines). Existing environment variables win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_dotenv(PROJECT_DIR / ".env")


def _path(name: str, default: Path) -> Path:
    v = os.environ.get(name)
    return Path(v).expanduser().resolve() if v else default


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


DATA_DIR = _path("CAREERAI_DATA_DIR", PROJECT_DIR / "data")
ONET_RAW_DIR = _path("CAREERAI_ONET_DIR", DATA_DIR / "onet" / "31.0")
INDEX_DIR = _path("CAREERAI_INDEX_DIR", DATA_DIR / "index")
MODEL_DIR = _path("CAREERAI_MODEL_DIR", PROJECT_DIR / "models" / "all-MiniLM-L6-v2")
RESUMEATLAS_MODEL_DIR = _path("CAREERAI_RESUMEATLAS_MODEL_DIR", PROJECT_DIR / "models" / "ResumeAtlas_MiniLM")
RESUMEATLAS_CACHE_DIR = _path("CAREERAI_RESUMEATLAS_CACHE_DIR", DATA_DIR / "resumeatlas")
FRONTEND_DIST = _path("CAREERAI_FRONTEND_DIST", PROJECT_DIR / "frontend" / "dist")
RUN_DIR = PROJECT_DIR / "run"
# Keep transformer, Torch and temporary runtime caches inside this project. This
# must be configured before importing torch/transformers.
RUNTIME_CACHE_DIR = _path("CAREERAI_RUNTIME_CACHE_DIR", RUN_DIR / "runtime-cache")
RUNTIME_CACHE_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("TMP", str(RUNTIME_CACHE_DIR))
os.environ.setdefault("TEMP", str(RUNTIME_CACHE_DIR))
os.environ.setdefault("TORCHINDUCTOR_CACHE_DIR", str(RUNTIME_CACHE_DIR / "torchinductor"))

HOST = os.environ.get("CAREERAI_HOST", "127.0.0.1")
PORT = _int("CAREERAI_PORT", 8765)
THREADS = _int("CAREERAI_THREADS", 4)
MAX_UPLOAD_MB = _int("CAREERAI_MAX_UPLOAD_MB", 5)
MAX_PDF_PAGES = _int("CAREERAI_MAX_PDF_PAGES", 15)
MAX_TEXT_CHARS = _int("CAREERAI_MAX_TEXT_CHARS", 60000)
SESSION_TTL_MINUTES = _int("CAREERAI_SESSION_TTL_MINUTES", 60)
MAX_SESSIONS = _int("CAREERAI_MAX_SESSIONS", 200)
PREDICTOR = os.environ.get("CAREERAI_PREDICTOR", "hybrid").strip().lower()
V31_DIR = os.environ.get("CAREERAI_V31_DIR", "").strip()
CORS_ORIGINS = [o.strip() for o in os.environ.get("CAREERAI_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]

# Optional external AI. Gemini is preferred when GEMINI_API_KEY is present; the
# older OpenAI-compatible integration remains available for self-hosted setups.
# Keys are deliberately server-only and are never included in API responses.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite").strip()
GEMINI_TIMEOUT_SECONDS = _int("GEMINI_TIMEOUT_SECONDS", 60)
LLM_PROVIDER_NAME = os.environ.get("CAREERAI_LLM_PROVIDER_NAME", "").strip()
LLM_BASE_URL = os.environ.get("CAREERAI_LLM_BASE_URL", "").strip().rstrip("/")
LLM_API_KEY = os.environ.get("CAREERAI_LLM_API_KEY", "").strip()
LLM_MODEL = os.environ.get("CAREERAI_LLM_MODEL", "").strip()
LLM_TIMEOUT_SECONDS = _int("CAREERAI_LLM_TIMEOUT_SECONDS", 45)


def llm_configured() -> bool:
    return bool(GEMINI_API_KEY or (LLM_BASE_URL and LLM_API_KEY and LLM_MODEL))


def llm_provider() -> str | None:
    if GEMINI_API_KEY:
        return "Gemini"
    return LLM_PROVIDER_NAME or ("External AI" if LLM_BASE_URL and LLM_API_KEY and LLM_MODEL else None)


def llm_model() -> str | None:
    if GEMINI_API_KEY:
        return GEMINI_MODEL
    return LLM_MODEL or None


# ---------------------------------------------------------------- pinned external resources
ONET_VERSION = "31.0"
ONET_BASE_URL = "https://www.onetcenter.org/dl_files/database/db_31_0_csv/"
ONET_LICENSE = ("O*NET 31.0 Database by the U.S. Department of Labor, Employment and Training Administration "
                "(USDOL/ETA), used under the CC BY 4.0 license. CareerAI has modified the information for its "
                "purposes; USDOL/ETA has not approved, endorsed, or tested these modifications.")
# expected data-row counts, from the official O*NET 31.0 data dictionary (CSV version)
ONET_FILES = {
    "occupation_data.csv": 1016,
    "task_statements.csv": 18838,
    "software_skills.csv": 31821,
    "essential_skills.csv": 18200,
    "transferable_skills.csv": 45500,
    "knowledge.csv": 60060,
    "job_titles.csv": 54269,
    "job_zones.csv": 923,
    "job_zone_reference.csv": None,
    "scales_reference.csv": None,
    "content_model_reference.csv": None,
}

MINILM = {
    "model_id": "sentence-transformers/all-MiniLM-L6-v2",
    "revision": "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
    "weights_file": "model.safetensors",
    "weights_sha256": "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
    "license": "Apache-2.0",
    "embedding_dim": 384,
    "max_seq_length": 256,
}


# O*NET retrieval always uses the pinned pretrained encoder. ResumeAtlas is
# loaded separately as the supervised domain prior in app.domain. Reject the
# legacy value instead of silently loading its 24-category model.
MODEL_VARIANT = os.environ.get("CAREERAI_MODEL_VARIANT", "pretrained").strip().lower()
if MODEL_VARIANT != "pretrained":
    raise ValueError("CAREERAI_MODEL_VARIANT must be pretrained; ResumeAtlas is configured separately as the domain prior")

RESUMEATLAS = {
    "model_id": "CareerAI/ResumeAtlas-MiniLM",
    "revision": "best-epoch-3",
    "weights_file": "model.safetensors",
    "weights_sha256": "ddf8d95b1702a880debe809bf5e3ecbfe2e4f759c6e622f45deeefce758a6ee9",
    "embedding_dim": 384,
    "max_seq_length": 256,
    "categories": 43,
    "category_descriptions_file": "category_descriptions.json",
}
