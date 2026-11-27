"""Build the provenance-checked ResumeAtlas O*NET domain-prior cache."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    from app.domain import _resources, write_occupation_affinities
    from app.index import get_index

    idx = get_index()
    _, categories, _, _ = _resources()
    target = write_occupation_affinities(idx)
    print(f"[resumeatlas] verified {len(categories)} categories and wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
