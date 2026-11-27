"""MiniLM encoder: loads only the pinned, checksum-verified all-MiniLM-L6-v2 from the local model folder.

There is no fallback model. If the folder is missing or the weights do not match the pinned SHA-256,
loading fails with a clear error and the API reports the model as unavailable.
"""
from __future__ import annotations

import threading

import numpy as np

from . import config
from .onet.source import sha256_file

_lock = threading.Lock()
_model = None
_verified = None


class ModelUnavailable(RuntimeError):
    pass


_hash_cache: dict = {}


def verify_model_files() -> dict:
    d = config.MODEL_DIR
    weights = d / config.MINILM["weights_file"]
    if not weights.is_file():
        raise ModelUnavailable(f"MiniLM weights not found at {weights}. Run SETUP_WINDOWS.bat (or backend/scripts/download_model.py).")
    st = weights.stat()
    key = (str(weights), st.st_size, st.st_mtime_ns)
    got = _hash_cache.get(key) or sha256_file(weights)     # hash once per file version, not on every health check
    _hash_cache[key] = got
    if got != config.MINILM["weights_sha256"]:
        raise ModelUnavailable(f"MiniLM weights checksum mismatch: expected {config.MINILM['weights_sha256']}, got {got}. "
                               "Restore the correct model files; do not overwrite the other variant.")
    required = ("config.json", "tokenizer.json", "modules.json", "tokenizer_config.json", "1_Pooling/config.json")
    if config.MODEL_VARIANT == "pretrained":
        required += ("vocab.txt",)
    for f in required:
        if not (d / f).is_file():
            raise ModelUnavailable(f"MiniLM file missing: {d / f}")
    return {"path": str(d), "weights_sha256": got}


def get_model():
    global _model, _verified
    if _model is not None:
        return _model
    with _lock:
        if _model is None:
            _verified = verify_model_files()
            import torch
            from sentence_transformers import SentenceTransformer
            torch.set_num_threads(max(1, config.THREADS))
            m = SentenceTransformer(str(config.MODEL_DIR), device="cpu", local_files_only=True)
            m.max_seq_length = config.MINILM["max_seq_length"]
            if m.get_sentence_embedding_dimension() != config.MINILM["embedding_dim"]:
                raise ModelUnavailable("Unexpected embedding dimension")
            _model = m
    return _model


def model_loaded() -> bool:
    return _model is not None


def encode(texts: list[str], batch_size: int = 32) -> np.ndarray:
    """L2-normalised float32 embeddings, shape (n, 384)."""
    if not texts:
        return np.zeros((0, config.MINILM["embedding_dim"]), dtype=np.float32)
    m = get_model()
    return m.encode(list(texts), batch_size=batch_size, normalize_embeddings=True,
                    show_progress_bar=False, convert_to_numpy=True).astype(np.float32)


def chunk_words(text: str, size: int = 120) -> list[str]:
    words = text.split()
    return [" ".join(words[i:i + size]) for i in range(0, len(words), size)] or [""]


def encode_document(text: str) -> np.ndarray:
    """Encode a long document as the re-normalised mean of 120-word chunk embeddings (avoids truncation)."""
    e = encode(chunk_words(text))
    v = e.mean(axis=0)
    return (v / max(float(np.linalg.norm(v)), 1e-12)).astype(np.float32)
