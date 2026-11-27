"""ResumeAtlas domain prior; never replaces the pretrained O*NET retriever."""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
import threading
from pathlib import Path

import numpy as np

from . import config
from .onet.source import sha256_file
from .textutil import redact_contact

_lock = threading.Lock()


def _descriptions() -> dict[str, str]:
    path = config.RESUMEATLAS_MODEL_DIR / config.RESUMEATLAS["category_descriptions_file"]
    if not path.is_file():
        raise RuntimeError(f"ResumeAtlas category descriptions not found at {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or len(value) != config.RESUMEATLAS["categories"]:
        raise RuntimeError("ResumeAtlas category descriptions must contain exactly 43 categories")
    if any(not isinstance(k, str) or not isinstance(v, str) or not v.strip() for k, v in value.items()):
        raise RuntimeError("ResumeAtlas category descriptions are invalid")
    return value


def _description_hash(descriptions: dict[str, str]) -> str:
    source = json.dumps(descriptions, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(source).hexdigest()


@lru_cache(maxsize=1)
def _resources():
    from sentence_transformers import SentenceTransformer

    path = config.RESUMEATLAS_MODEL_DIR
    if sha256_file(path / "model.safetensors") != config.RESUMEATLAS["weights_sha256"]:
        raise RuntimeError("ResumeAtlas model checksum mismatch")
    descriptions = _descriptions()
    categories = sorted(descriptions)
    model = SentenceTransformer(str(path), device="cpu", local_files_only=True)
    model.max_seq_length = config.RESUMEATLAS["max_seq_length"]
    if model.get_sentence_embedding_dimension() != config.RESUMEATLAS["embedding_dim"]:
        raise RuntimeError("Unexpected ResumeAtlas embedding dimension")
    # The supplied strings already include the exact category label and description.
    targets = model.encode([descriptions[c] for c in categories], normalize_embeddings=True,
                           convert_to_numpy=True, show_progress_bar=False)
    return model, categories, targets, _description_hash(descriptions)


def chunks(text: str) -> list[str]:
    words = redact_contact(text).split()
    parts = [" ".join(words[i:i + 120]) for i in range(0, len(words), 120)] or [""]
    if len(parts) > 8:
        parts = [parts[i] for i in np.linspace(0, len(parts) - 1, 8, dtype=int)]
    return parts


def domain_vector(text: str) -> tuple[list[str], np.ndarray]:
    with _lock:
        model, categories, targets, _ = _resources()
        encoded = model.encode(chunks(text), normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).mean(axis=0)
    return categories, (encoded / max(float(np.linalg.norm(encoded)), 1e-12)) @ targets.T


def predict_domains(text: str) -> dict:
    categories, scores = domain_vector(text)
    order = np.argsort(-scores, kind="stable")[:3]
    return {"model": "ResumeAtlas MiniLM (best epoch 3)",
            "score_semantics": "Cosine similarity, not probability; limited to 43 ResumeAtlas training categories.",
            "predictions": [{"category": categories[i], "similarity": float(scores[i])} for i in order]}


def softmax(scores: np.ndarray, axis: int = -1) -> np.ndarray:
    values = np.exp((scores - scores.max(axis=axis, keepdims=True)) / .05)
    return values / values.sum(axis=axis, keepdims=True)


def _affinity_cache_path() -> Path:
    return config.RESUMEATLAS_CACHE_DIR / "occupation_category_affinity.npz"


def _affinity_metadata(idx, descriptions_hash: str) -> dict:
    return {"model_sha256": config.RESUMEATLAS["weights_sha256"], "description_sha256": descriptions_hash,
            "index_model_sha256": idx.manifest["model"]["weights_sha256_verified"],
            "index_outputs": idx.manifest.get("outputs", {}), "occupations": len(idx.occupations)}


def build_occupation_affinities(idx) -> np.ndarray:
    """Build the soft 43-category O*NET affinity matrix for the selected index."""
    with _lock:
        model, _, targets, _ = _resources()
        docs = [o["title"] + ": " + o["description"] for o in idx.occupations]
        vectors = model.encode(docs, normalize_embeddings=True, convert_to_numpy=True,
                               show_progress_bar=False, batch_size=32)
    return softmax(vectors @ targets.T).astype(np.float32)


@lru_cache(maxsize=1)
def occupation_affinities(index_directory: str) -> np.ndarray:
    """Load only a provenance-matched cache; stale domain data is never reused."""
    from .index import get_index
    idx = get_index()
    _, _, _, descriptions_hash = _resources()
    expected = _affinity_metadata(idx, descriptions_hash)
    path = _affinity_cache_path()
    if not path.is_file():
        raise RuntimeError(f"ResumeAtlas affinity cache is missing at {path}. Run backend/scripts/build_resumeatlas_assets.py.")
    try:
        saved = np.load(path, allow_pickle=False)
        metadata = json.loads(str(saved["metadata"].item()))
        affinities = saved["affinities"].astype(np.float32)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"ResumeAtlas affinity cache is unreadable: {exc}") from exc
    if metadata != expected or affinities.shape != (len(idx.occupations), config.RESUMEATLAS["categories"]):
        raise RuntimeError("ResumeAtlas affinity cache is stale or incompatible; rebuild it with backend/scripts/build_resumeatlas_assets.py.")
    return affinities


def write_occupation_affinities(idx) -> Path:
    """Rebuild and atomically replace the affinity cache with full provenance."""
    _, _, _, descriptions_hash = _resources()
    affinities = build_occupation_affinities(idx)
    directory = config.RESUMEATLAS_CACHE_DIR
    directory.mkdir(parents=True, exist_ok=True)
    target = _affinity_cache_path()
    temporary = target.with_suffix(".tmp.npz")
    np.savez_compressed(temporary, affinities=affinities,
                        metadata=json.dumps(_affinity_metadata(idx, descriptions_hash), sort_keys=True))
    temporary.replace(target)
    occupation_affinities.cache_clear()
    return target


def ranking_signal(text: str, idx) -> np.ndarray:
    from .prediction.hybrid import zscore
    _, scores = domain_vector(text)
    return zscore(occupation_affinities(str(idx.dir)) @ softmax(scores), idx.rankable)
