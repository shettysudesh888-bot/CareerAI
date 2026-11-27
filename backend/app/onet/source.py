"""Read the official O*NET database CSV files into one occupation catalog.

Only information present in the source files is used. Nothing is inferred or invented: an occupation
without task, skill or knowledge rows simply gets empty lists and `data_availability` flags set to False.

Column headers are matched in a normalised form (lowercase, letters and digits only), so the reader
accepts both the CSV headers ("O*NET-SOC Code") and the database-style headers ("onetsoc_code").
"""
from __future__ import annotations

import csv
import hashlib
import re
from collections import defaultdict
from pathlib import Path

CODE_RE = re.compile(r"^\d{2}-\d{4}\.\d{2}$")
IMPORTANCE_THRESHOLD = 3.0   # O*NET importance scale runs 1-5; 3 = "important"


def norm_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


ALIASES = {
    "code": {"onetsoccode", "onetsoc"},
    "title": {"title"},
    "description": {"description"},
    "task": {"task"},
    "task_id": {"taskid"},
    "task_type": {"tasktype"},
    "example": {"workplaceexample", "example"},
    "element_id": {"elementid"},
    "element_name": {"elementname"},
    "hot": {"hottechnology"},
    "in_demand": {"indemand"},
    "scale_id": {"scaleid"},
    "scale_name": {"scalename"},
    "value": {"datavalue"},
    "suppress": {"recommendsuppress"},
    "not_relevant": {"notrelevant"},
    "job_title": {"jobtitle", "alternatetitle"},
    "short_title": {"shorttitle"},
    "job_zone": {"jobzone"},
    "name": {"name"},
    "experience": {"experience"},
    "education": {"education"},
    "job_training": {"jobtraining"},
    "examples": {"examples"},
    "svp": {"svprange"},
    "minimum": {"minimum"},
    "maximum": {"maximum"},
}


class OnetFormatError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_rows(path: Path, required: list[str]) -> list[dict]:
    """Read a CSV (comma, or tab as a fallback) and return rows keyed by canonical field names."""
    if not path.is_file():
        raise OnetFormatError(f"missing file: {path}")
    with open(path, encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        delim = "\t" if sample.count("\t") > sample.count(",") else ","
        reader = csv.reader(f, delimiter=delim)
        header = next(reader)
        keys = [norm_key(h) for h in header]
        mapping = {}
        for canon, names in ALIASES.items():
            for i, k in enumerate(keys):
                if k in names and canon not in mapping:
                    mapping[canon] = i
        missing = [r for r in required if r not in mapping]
        if missing:
            raise OnetFormatError(f"{path.name}: missing columns {missing}; header was {header}")
        rows = []
        for rec in reader:
            if not rec or all(not c.strip() for c in rec):
                continue
            rows.append({c: (rec[i].strip() if i < len(rec) else "") for c, i in mapping.items()})
        return rows


def _float(s: str):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _pick_scale(rows: list[dict], wanted: str) -> str | None:
    """Return the scale id whose name contains `wanted` (e.g. 'importance'), falling back to IM / LV."""
    names = {}
    for r in rows:
        if r.get("scale_id"):
            names.setdefault(r["scale_id"], r.get("scale_name", ""))
    for sid, name in names.items():
        if wanted in name.lower():
            return sid
    fallback = {"importance": "IM", "level": "LV"}[wanted]
    return fallback if fallback in names else None


def _ratings(rows: list[dict], known_codes: set[str], report: dict, label: str) -> dict[str, list[dict]]:
    imp_id, lvl_id = _pick_scale(rows, "importance"), _pick_scale(rows, "level")
    report[f"{label}_scales"] = {"importance": imp_id, "level": lvl_id,
                                 "all": sorted({r.get("scale_id", "") for r in rows})}
    if imp_id is None:
        raise OnetFormatError(f"{label}: no importance scale found (scale ids {report[f'{label}_scales']['all']})")
    by = defaultdict(dict)   # code -> element_id -> record
    suppressed = not_relevant = 0
    for r in rows:
        code = r["code"]
        if code not in known_codes:
            continue
        rec = by[code].setdefault(r["element_id"], {"element_id": r["element_id"], "name": r["element_name"],
                                                    "importance": None, "level": None, "suppressed": False})
        v = _float(r.get("value"))
        if r.get("scale_id") == imp_id:
            rec["importance"] = v
            if r.get("suppress", "").upper() == "Y":
                rec["suppressed"] = True; suppressed += 1
        elif r.get("scale_id") == lvl_id:
            rec["level"] = v
            if r.get("not_relevant", "").upper() == "Y":
                rec["not_relevant"] = True; not_relevant += 1
    report[f"{label}_suppressed_importance_ratings"] = suppressed
    report[f"{label}_not_relevant_flags"] = not_relevant
    out = {}
    for code, d in by.items():
        items = [x for x in d.values() if x["importance"] is not None]
        items.sort(key=lambda x: (-(x["importance"] or 0), x["name"]))
        out[code] = items
    return out


def load_catalog(raw_dir: Path, expected_counts: dict | None = None) -> tuple[list[dict], dict, dict]:
    """Return (occupations, content_model, report). Raises OnetFormatError on structural problems."""
    raw_dir = Path(raw_dir)
    report: dict = {"files": {}, "warnings": []}
    for name in (expected_counts or {}):
        p = raw_dir / name
        if p.is_file():
            report["files"][name] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}

    occ_rows = read_rows(raw_dir / "occupation_data.csv", ["code", "title", "description"])
    bad = [r["code"] for r in occ_rows if not CODE_RE.match(r["code"])]
    if bad:
        raise OnetFormatError(f"occupation_data.csv: invalid O*NET-SOC codes {bad[:5]}")
    codes = [r["code"] for r in occ_rows]
    if len(set(codes)) != len(codes):
        raise OnetFormatError("occupation_data.csv: duplicate O*NET-SOC codes")
    known = set(codes)
    occ = {r["code"]: {"code": r["code"], "title": r["title"], "description": r["description"]} for r in occ_rows}

    def check_counts(name, rows):
        report["files"].setdefault(name, {})["rows"] = len(rows)
        exp = (expected_counts or {}).get(name)
        if exp is not None and exp != len(rows):
            report["warnings"].append(f"{name}: {len(rows)} data rows, official dictionary states {exp}")
        unknown = sorted({r["code"] for r in rows if "code" in r and r["code"] not in known})
        if unknown:
            report["warnings"].append(f"{name}: {len(unknown)} codes not in occupation_data.csv (ignored), e.g. {unknown[:3]}")
        mism = sum(1 for r in rows if r.get("code") in known and r.get("title") and r["title"] != occ[r["code"]]["title"])
        if mism:
            report["warnings"].append(f"{name}: {mism} rows whose title differs from occupation_data.csv")
    check_counts("occupation_data.csv", occ_rows)

    tasks = read_rows(raw_dir / "task_statements.csv", ["code", "task"])
    check_counts("task_statements.csv", tasks)
    t_by = defaultdict(list)
    for r in tasks:
        if r["code"] in known and r["task"]:
            t_by[r["code"]].append({"text": r["task"], "type": r.get("task_type") or None})
    for code, lst in t_by.items():   # core tasks first, original order otherwise
        lst.sort(key=lambda t: 0 if (t["type"] or "").lower() == "core" else 1)

    sw = read_rows(raw_dir / "software_skills.csv", ["code", "example"])
    check_counts("software_skills.csv", sw)
    s_by = defaultdict(dict)
    for r in sw:
        if r["code"] in known and r["example"]:
            s_by[r["code"]].setdefault(r["example"], {"name": r["example"], "category": r.get("element_name") or None,
                                                      "hot": r.get("hot", "").upper() == "Y",
                                                      "in_demand": r.get("in_demand", "").upper() == "Y"})

    rating_cols = ["code", "element_id", "element_name", "scale_id", "value"]
    ess = read_rows(raw_dir / "essential_skills.csv", rating_cols); check_counts("essential_skills.csv", ess)
    trn = read_rows(raw_dir / "transferable_skills.csv", rating_cols); check_counts("transferable_skills.csv", trn)
    kno = read_rows(raw_dir / "knowledge.csv", rating_cols); check_counts("knowledge.csv", kno)
    ess_by = _ratings(ess, known, report, "essential_skills")
    trn_by = _ratings(trn, known, report, "transferable_skills")
    kno_by = _ratings(kno, known, report, "knowledge")

    jt = read_rows(raw_dir / "job_titles.csv", ["code", "job_title"]); check_counts("job_titles.csv", jt)
    jt_by = defaultdict(list)
    for r in jt:
        if r["code"] in known and r["job_title"] and r["job_title"] not in jt_by[r["code"]]:
            jt_by[r["code"]].append(r["job_title"])

    jz = read_rows(raw_dir / "job_zones.csv", ["code", "job_zone"]); check_counts("job_zones.csv", jz)
    jz_by = {r["code"]: int(_float(r["job_zone"])) for r in jz if r["code"] in known and _float(r["job_zone"]) is not None}
    jzr = read_rows(raw_dir / "job_zone_reference.csv", ["job_zone", "name"])
    zones = {int(_float(r["job_zone"])): {"zone": int(_float(r["job_zone"])), "name": r.get("name"), "experience": r.get("experience") or None,
                                         "education": r.get("education") or None, "training": r.get("job_training") or None,
                                         "examples": r.get("examples") or None, "svp_range": r.get("svp") or None}
             for r in jzr if _float(r.get("job_zone")) is not None}
    report["job_zone_reference_rows"] = len(zones)

    cm = read_rows(raw_dir / "content_model_reference.csv", ["element_id", "element_name"])
    content_model = {r["element_id"]: {"name": r["element_name"], "description": r.get("description") or None} for r in cm}
    sc = read_rows(raw_dir / "scales_reference.csv", ["scale_id", "scale_name"])
    report["scales_reference"] = {r["scale_id"]: {"name": r["scale_name"], "min": _float(r.get("minimum")), "max": _float(r.get("maximum"))} for r in sc}

    occupations = []
    for code in codes:
        o = occ[code]
        o["tasks"] = t_by.get(code, [])
        o["job_titles"] = jt_by.get(code, [])
        o["software"] = sorted(s_by.get(code, {}).values(), key=lambda s: (not s["in_demand"], not s["hot"], s["name"].lower()))
        o["essential_skills"] = ess_by.get(code, [])
        o["transferable_skills"] = trn_by.get(code, [])
        o["knowledge"] = kno_by.get(code, [])
        z = jz_by.get(code)
        o["job_zone"] = z
        o["data_availability"] = {"description": bool(o["description"]), "tasks": bool(o["tasks"]), "software": bool(o["software"]),
                                  "essential_skills": bool(o["essential_skills"]), "transferable_skills": bool(o["transferable_skills"]),
                                  "knowledge": bool(o["knowledge"]), "job_zone": z is not None}
        occupations.append(o)
    report["occupations"] = len(occupations)
    report["occupations_with_tasks"] = sum(o["data_availability"]["tasks"] for o in occupations)
    report["occupations_with_essential_skills"] = sum(o["data_availability"]["essential_skills"] for o in occupations)
    report["occupations_with_software"] = sum(o["data_availability"]["software"] for o in occupations)
    report["job_zones"] = zones
    return occupations, content_model, report
