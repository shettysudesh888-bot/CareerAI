"""Download the official sentence-transformers/all-MiniLM-L6-v2 model at a pinned revision and verify it.

    python backend/scripts/download_model.py

* Revision is pinned (config.MINILM['revision']); no other model is ever substituted.
* model.safetensors is checked against the SHA-256 that Hugging Face publishes for that file (Git LFS oid).
* After loading, three reference sentences are encoded and compared with the embeddings recorded when
  CareerAI was built (backend/scripts/minilm_reference.json), confirming the tokenizer and pooling config.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config  # noqa: E402
from app.onet.source import sha256_file  # noqa: E402

FILES = ["config.json", "model.safetensors", "modules.json", "sentence_bert_config.json", "config_sentence_transformers.json",
         "tokenizer.json", "tokenizer_config.json", "vocab.txt", "special_tokens_map.json", "1_Pooling/config.json"]
REF = Path(__file__).with_name("minilm_reference.json")


def check_reference() -> int:
    if not REF.is_file():
        print("[model] reference embeddings file missing; skipping output check")
        return 0
    import numpy as np
    from app import embeddings
    ref = json.loads(REF.read_text(encoding="utf-8"))
    got = embeddings.encode(ref["sentences"])
    want = np.asarray(ref["embeddings"], dtype=np.float32)
    cos = (got * want).sum(axis=1)
    print(f"[model] reference check: cosine to recorded embeddings = {np.round(cos, 6).tolist()}")
    if float(cos.min()) < 0.9999:
        print("[model] WARNING: outputs differ from the embeddings recorded at build time. The model still loads, but "
              "results may differ slightly from the documented ones. See docs/TROUBLESHOOTING.md.")
        return 1
    print("[model] OK: embeddings match the recorded reference")
    return 0


def main() -> int:
    d = config.MODEL_DIR
    w = d / config.MINILM["weights_file"]
    if w.is_file() and sha256_file(w) == config.MINILM["weights_sha256"] and all((d / f).is_file() for f in FILES):
        print(f"[model] already present and verified at {d}")
    else:
        try:
            from huggingface_hub import hf_hub_download
        except ImportError:
            print("[model] ERROR: huggingface_hub is not installed. Run: pip install -r backend/requirements.txt")
            return 2
        staging = d.parent / (d.name + ".download")
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        print(f"[model] downloading {config.MINILM['model_id']} @ {config.MINILM['revision']} ...")
        try:
            for f in FILES:
                hf_hub_download(repo_id=config.MINILM["model_id"], filename=f, revision=config.MINILM["revision"], local_dir=str(staging))
        except Exception as e:  # noqa: BLE001
            print(f"[model] ERROR: download failed: {e}\nCheck internet access to huggingface.co (or set HTTPS_PROXY).")
            return 3
        (staging / "2_Normalize").mkdir(exist_ok=True)   # module folder from modules.json (holds no files)
        got = sha256_file(staging / config.MINILM["weights_file"])
        if got != config.MINILM["weights_sha256"]:
            print(f"[model] ERROR: checksum mismatch for model.safetensors\n  expected {config.MINILM['weights_sha256']}\n  got      {got}\n"
                  "The download was discarded. No other model will be used.")
            shutil.rmtree(staging, ignore_errors=True)
            return 4
        if d.exists():
            shutil.rmtree(d)
        shutil.move(str(staging), str(d))
        (d / "PROVENANCE.json").write_text(json.dumps({k: config.MINILM[k] for k in ("model_id", "revision", "weights_sha256", "license")}, indent=1))
        print(f"[model] verified SHA-256 {got}\n[model] saved to {d}")
    return check_reference()


if __name__ == "__main__":
    sys.exit(main())
