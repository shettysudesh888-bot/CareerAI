"""Build the CareerAI occupation retrieval index from O*NET CSV files.

    python backend/scripts/build_index.py                       # official files in data/onet/31.0 -> data/index
    python backend/scripts/build_index.py --onet-dir X --out Y --kind test_fixture

Outputs (all derived only from the O*NET files and the pinned MiniLM model):
  catalog.json          occupations with title, description, tasks, job titles, software, skills, knowledge, job zone
  tfidf.joblib          TF-IDF vectorizer fitted on the occupation corpus + occupation matrix
  occ_emb.npy           one MiniLM vector per occupation (mean of description and task-group passages)
  task_emb.npy          one MiniLM vector per task statement (float16), with offsets in catalog.json
  element_emb.npy       MiniLM vectors for skill / knowledge element descriptions
  manifest.json         provenance: O*NET version, file hashes, row counts, model hash, build settings
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config  # noqa: E402
from app.onet.source import OnetFormatError, load_catalog, sha256_file  # noqa: E402

TFIDF_PARAMS = dict(lowercase=True, strip_accents="unicode", stop_words="english", ngram_range=(1, 2), min_df=1,
                    max_df=0.5, sublinear_tf=True, max_features=200000, token_pattern=r"(?u)\b[A-Za-z][A-Za-z0-9+#.]*[A-Za-z0-9+#]|\b[A-Za-z]\b")
TASKS_PER_PASSAGE = 5
MAX_TASK_PASSAGES = 4
DESCRIPTION_WEIGHT = 2.0


def occupation_document(o: dict) -> str:
    """Lexical document: title twice, description, job titles, tasks, software and important skill/knowledge names."""
    parts = [o["title"], o["title"], o["description"]]
    parts += o["job_titles"][:40]
    parts += [t["text"] for t in o["tasks"]]
    parts += [s["name"] for s in o["software"]]
    for cat in ("essential_skills", "knowledge"):
        parts += [x["name"] for x in o[cat] if (x["importance"] or 0) >= 3.0][:10]
    return "\n".join(p for p in parts if p)


def occupation_passages(o: dict) -> tuple[list[str], list[float]]:
    passages, weights = [f"{o['title']}. {o['description']}"], [DESCRIPTION_WEIGHT]
    tasks = [t["text"] for t in o["tasks"]]
    for i in range(0, min(len(tasks), TASKS_PER_PASSAGE * MAX_TASK_PASSAGES), TASKS_PER_PASSAGE):
        passages.append(f"{o['title']}: " + " ".join(tasks[i:i + TASKS_PER_PASSAGE]))
        weights.append(1.0)
    return passages, weights


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--onet-dir", default=str(config.ONET_RAW_DIR))
    ap.add_argument("--out", default=str(config.INDEX_DIR))
    ap.add_argument("--kind", default="official_onet", choices=["official_onet", "test_fixture"])
    a = ap.parse_args()
    t0 = time.time()
    onet_dir, out = Path(a.onet_dir), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    print(f"[build] reading O*NET files from {onet_dir}")
    try:
        occs, content_model, report = load_catalog(onet_dir, config.ONET_FILES if a.kind == "official_onet" else None)
    except OnetFormatError as e:
        print(f"[build] ERROR: {e}")
        return 2
    for w in report["warnings"]:
        print(f"[build] WARNING: {w}")
    print(f"[build] {report['occupations']} occupations; with tasks {report['occupations_with_tasks']}, "
          f"with essential skills {report['occupations_with_essential_skills']}, with software {report['occupations_with_software']}")

    # ---- lexical index
    from sklearn.feature_extraction.text import TfidfVectorizer
    import joblib
    docs = [occupation_document(o) for o in occs]
    vec = TfidfVectorizer(**TFIDF_PARAMS)
    X = vec.fit_transform(docs).astype(np.float32)
    joblib.dump({"vectorizer": vec, "matrix": X.tocsr(), "params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in TFIDF_PARAMS.items()}},
                out / "tfidf.joblib", compress=3)
    print(f"[build] TF-IDF: vocabulary {len(vec.vocabulary_)}, matrix {X.shape}")

    # ---- semantic index
    from app import embeddings
    embeddings.verify_model_files()
    occ_emb = np.zeros((len(occs), config.MINILM["embedding_dim"]), dtype=np.float32)
    all_passages, owners, weights = [], [], []
    for i, o in enumerate(occs):
        p, w = occupation_passages(o)
        all_passages += p; owners += [i] * len(p); weights += w
    print(f"[build] encoding {len(all_passages)} occupation passages with MiniLM ...")
    pe = embeddings.encode(all_passages, batch_size=32)
    owners, weights = np.asarray(owners), np.asarray(weights, dtype=np.float32)
    np.add.at(occ_emb, owners, pe * weights[:, None])
    occ_emb /= np.maximum(np.linalg.norm(occ_emb, axis=1, keepdims=True), 1e-12)
    np.save(out / "occ_emb.npy", occ_emb)

    task_texts, offsets = [], []
    for o in occs:
        offsets.append([len(task_texts), len(task_texts) + len(o["tasks"])])
        task_texts += [t["text"] for t in o["tasks"]]
    print(f"[build] encoding {len(task_texts)} task statements ...")
    te = embeddings.encode(task_texts, batch_size=64) if task_texts else np.zeros((0, 384), np.float32)
    np.save(out / "task_emb.npy", te.astype(np.float16))

    used = set()
    for o in occs:
        for cat in ("essential_skills", "transferable_skills", "knowledge"):
            used |= {x["element_id"] for x in o[cat]}
    element_ids = sorted(e for e in used if e in content_model)
    elem_texts = [f"{content_model[e]['name']}: {content_model[e]['description'] or ''}".strip(": ") for e in element_ids]
    ee = embeddings.encode(elem_texts) if elem_texts else np.zeros((0, 384), np.float32)
    np.save(out / "element_emb.npy", ee)
    missing_desc = sorted(e for e in used if e not in content_model)
    if missing_desc:
        report["warnings"].append(f"{len(missing_desc)} rated elements have no content_model_reference entry: {missing_desc[:5]}")
    print(f"[build] encoded {len(element_ids)} skill/knowledge element descriptions")

    from app.skills import build_software_vocab
    vocab = build_software_vocab(occs)
    for o, off in zip(occs, offsets):
        o["task_offsets"] = off
    catalog = {"kind": a.kind, "onet_version": config.ONET_VERSION if a.kind == "official_onet" else "test fixture",
               "occupations": occs, "job_zones": {str(k): v for k, v in report["job_zones"].items()},
               "content_model": {e: content_model[e] for e in element_ids}, "element_ids": element_ids, "software_vocab": vocab}
    with open(out / "catalog.json", "w", encoding="utf-8") as f:
        json.dump(catalog, f, ensure_ascii=False)
    weights_path = config.MODEL_DIR / config.MINILM["weights_file"]
    manifest = {
        "kind": a.kind,
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "onet": {"version": catalog["onet_version"], "source_dir": str(onet_dir), "base_url": config.ONET_BASE_URL if a.kind == "official_onet" else None,
                 "license": config.ONET_LICENSE if a.kind == "official_onet" else "Test fixture written for CareerAI tests. NOT O*NET data.",
                 "files": report["files"], "warnings": report["warnings"],
                 "scales": {k: report[k] for k in report if k.endswith("_scales")}, "scales_reference": report.get("scales_reference")},
        "counts": {"occupations": len(occs), "tasks": len(task_texts), "software_names": len(vocab), "elements": len(element_ids),
                   "occupations_with_tasks": report["occupations_with_tasks"], "occupations_with_essential_skills": report["occupations_with_essential_skills"],
                   "tfidf_vocabulary": len(vec.vocabulary_)},
        "model": dict(config.MINILM, weights_sha256_verified=sha256_file(weights_path)),
        "settings": {"tfidf": {k: (list(v) if isinstance(v, tuple) else v) for k, v in TFIDF_PARAMS.items()}, "tasks_per_passage": TASKS_PER_PASSAGE,
                     "max_task_passages": MAX_TASK_PASSAGES, "description_weight": DESCRIPTION_WEIGHT},
        "outputs": {p.name: sha256_file(p) for p in sorted(out.iterdir()) if p.suffix in {".json", ".npy", ".joblib"} and p.name != "manifest.json"},
        "seconds": round(time.time() - t0, 1),
    }
    with open(out / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)
    print(f"[build] index written to {out} in {manifest['seconds']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
