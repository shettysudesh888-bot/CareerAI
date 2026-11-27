"""Loads the occupation index built by scripts/build_index.py (read-only, once per process)."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import numpy as np

from . import config


class IndexUnavailable(RuntimeError):
    pass


class OccupationIndex:
    def __init__(self, directory: Path):
        d = Path(directory)
        need = ["catalog.json", "manifest.json", "tfidf.joblib", "occ_emb.npy", "task_emb.npy", "element_emb.npy"]
        missing = [n for n in need if not (d / n).is_file()]
        if missing:
            raise IndexUnavailable(f"occupation index incomplete in {d} (missing {missing}). Run SETUP_WINDOWS.bat or backend/scripts/build_index.py.")
        import joblib
        self.dir = d
        self.manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        if self.manifest.get("model", {}).get("weights_sha256_verified") != config.MINILM["weights_sha256"]:
            raise IndexUnavailable("Index/model checksum mismatch; rebuild the index for the selected variant")
        cat = json.loads((d / "catalog.json").read_text(encoding="utf-8"))
        self.kind = cat["kind"]
        self.onet_version = cat["onet_version"]
        self.occupations: list[dict] = cat["occupations"]
        self.by_code = {o["code"]: o for o in self.occupations}
        self.pos = {o["code"]: i for i, o in enumerate(self.occupations)}
        self.job_zones = {int(k): v for k, v in cat["job_zones"].items()}
        self.content_model = cat["content_model"]
        self.element_ids = cat["element_ids"]
        self.software_vocab = cat["software_vocab"]
        t = joblib.load(d / "tfidf.joblib")
        self.vectorizer, self.tfidf_matrix = t["vectorizer"], t["matrix"]
        self.feature_names = self.vectorizer.get_feature_names_out()
        self.occ_emb = np.load(d / "occ_emb.npy")
        self.task_emb = np.load(d / "task_emb.npy").astype(np.float32)
        self.element_emb = np.load(d / "element_emb.npy")
        # occupations with a description take part in ranking; codes are never altered
        self.rankable = np.array([bool(o["description"]) for o in self.occupations])
        if self.occ_emb.shape[0] != len(self.occupations) or self.tfidf_matrix.shape[0] != len(self.occupations):
            raise IndexUnavailable("index files are inconsistent (row counts differ); rebuild the index")

    def describe(self) -> dict:
        return {"kind": self.kind, "onet_version": self.onet_version, "occupations": len(self.occupations),
                "built_at": self.manifest.get("built_at"), "license": self.manifest["onet"]["license"],
                "source": self.manifest["onet"].get("base_url"), "counts": self.manifest.get("counts")}


_lock = threading.Lock()
_index: OccupationIndex | None = None
_error: str | None = None


def get_index() -> OccupationIndex:
    global _index, _error
    if _index is None:
        with _lock:
            if _index is None:
                try:
                    _index = OccupationIndex(config.INDEX_DIR)
                    _error = None
                except Exception as e:  # noqa: BLE001
                    _error = str(e)
                    raise IndexUnavailable(_error) from e
    return _index


def index_error() -> str | None:
    return _error


def reset_for_tests(directory: Path | None = None) -> None:
    global _index, _error
    _index, _error = None, None
    if directory is not None:
        config.INDEX_DIR = Path(directory)
