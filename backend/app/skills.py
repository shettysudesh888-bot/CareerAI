"""Resume skill extraction and evidence-backed matching against O*NET requirements.

Statuses are deliberately limited to what the resume can show:
  * "evidenced"  - the resume names the item (exact or documented alias) or contains a passage that is
                   semantically close to the O*NET element description (similarity shown).
  * "not_found"  - a named item (software/tool) does not appear in the resume. This does NOT mean the
                   candidate lacks it.
  * "not_confirmed" - an abstract skill or knowledge area (e.g. Critical Thinking) that CareerAI could not
                   confirm from the wording. Sentence similarity is not reliable enough below the threshold
                   to call it either present or absent.
Requirements come only from the occupation's O*NET rows; occupations without rows get none.
"""
from __future__ import annotations

import re

import numpy as np

from .onet.source import IMPORTANCE_THRESHOLD
from .textutil import lines, strip_bullet

# Semantic evidence for abstract skills, knowledge and transferable skills uses the same statement rule as O*NET
# task evidence (app/evidence.py, docs/METHODOLOGY.md). A bare list item ("Python") or a degree line is evidence
# only for a requirement it names exactly, never for an abstract skill ("Programming").
from .evidence import SKILL_EVIDENCE_MIN, SKILL_RELATED_MIN  # noqa: E402

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#]*(?:\.[a-z0-9+#]+)*")
VENDORS = ("microsoft", "oracle", "adobe", "ibm", "google", "apple", "amazon", "sap", "autodesk", "atlassian",
           "salesforce", "intuit", "the mathworks", "mathworks", "dassault systemes", "red hat", "vmware", "cisco",
           "esri", "sas", "tableau", "meta", "facebook", "jetbrains", "siemens", "bentley systems", "ptc", "epic systems")
# derived short keys that are ordinary English words or too ambiguous are never used on their own
AMBIGUOUS = set("""word access project teams office publisher outlook paint store forms lists sites pages numbers keynote photos
mail maps sheets docs slides drive analytics go r c d j k s v x it in on or as an at be by do if is me my no of so to up we us
data base basic cloud email edge chrome safari notes calendar contacts dynamics visual studio windows system systems
software server database design spark hive pig storm flask express swift rust julia ruby dart elm lisp logo ada
bls clinical invoice pos inventory radar menu planning menu planning software point of sale
chef puppet google amazon apple oracle team expert engineer validate fast arts
""".split())
# documented normalisation aliases: resume spelling -> spelling that appears in O*NET software example names
ALIASES = {
    "js": "javascript", "nodejs": "node.js", "node js": "node.js", "reactjs": "react", "react.js": "react",
    "vuejs": "vue.js", "vue": "vue.js", "angularjs": "angularjs", "ts": "typescript", "postgres": "postgresql",
    "k8s": "kubernetes", "golang": "go", "ms excel": "excel", "ms word": "microsoft word", "ms office": "microsoft office",
    "powerbi": "power bi", "power-bi": "power bi", "gcp": "google cloud", "aws": "aws", "amazon web services": "aws",
    "sklearn": "scikit-learn", "scikit learn": "scikit-learn", "tf": "tensorflow", "py": "python", "mssql": "microsoft sql server",
    "ms sql": "microsoft sql server", "sql server": "microsoft sql server", "ms project": "microsoft project",
    "autocad": "autocad", "solid works": "solidworks", "photoshop": "adobe photoshop", "illustrator": "adobe illustrator",
    "indesign": "adobe indesign", "quickbooks": "intuit quickbooks", "salesforce crm": "salesforce", "git hub": "github",
    "c plus plus": "c++", "c sharp": "c#", "dotnet": ".net", "asp.net core": "asp.net", "ehr": "electronic health record", "epic ehr": "epic systems", "epic emr": "epic systems",
}


def tokens(text: str) -> list[str]:
    return [t.rstrip(".") for t in TOKEN_RE.findall(text.lower())]


def key_of(phrase: str) -> str:
    return " ".join(tokens(phrase))


def safe_software_key(phrase: str) -> bool:
    """Whether a derived software key contains a product-specific token."""
    parts = tokens(phrase)
    return bool(parts) and not all(p in AMBIGUOUS or p in {"software", "programming", "language"} for p in parts)


def software_keys(name: str) -> list[str]:
    """Match keys for an O*NET software example name, e.g. 'Amazon Web Services AWS software'."""
    return sorted(software_key_kinds(name))


def software_key_kinds(name: str) -> dict[str, str]:
    """Match keys for a software name -> how each key was derived ("name" or "acronym").

    Acronym keys only match when the resume writes the acronym in capitals ("FAST", not "fast"); see
    SkillMatcher.extract. Generic descriptive names written in lower case ("Recipe software", "Data analysis
    software") match only as the full phrase, so a resume that mentions "recipes" or "data analysis" is not
    credited with a product."""
    keys: dict[str, str] = {}
    full = key_of(name)
    if full and safe_software_key(full) and full not in AMBIGUOUS and (len(full) > 2 or "+" in full or "#" in full):
        keys[full] = "name"
    if not re.search(r"[A-Z]", name[1:]) and len(name.split()) > 1:
        return keys
    base = re.sub(r"\b(software|programming language|language)\b", " ", name, flags=re.I)
    base = re.sub(r"\s+", " ", base).strip()
    bk = key_of(base)
    if bk and safe_software_key(bk) and bk not in AMBIGUOUS and (len(bk) > 2 or "+" in bk or "#" in bk):
        keys.setdefault(bk, "name")
    low = base.lower()
    for v in VENDORS:
        if low.startswith(v + " "):
            rest = key_of(base[len(v) + 1:])
            if rest and rest not in AMBIGUOUS and rest not in GENERIC_ACRONYMS and len(rest) > 2:
                keys.setdefault(rest, "name")
    for acr in re.findall(r"(?<![\w-])[A-Z][A-Z0-9+#]{1,7}(?![\w-])", name):
        k = acr.lower()
        strength = acronym_names_product(acr, name) if len(k) >= 3 and k not in AMBIGUOUS and k not in VENDORS else 0
        if strength:
            keys.setdefault(k, f"acronym:{strength}")
    return keys


# Acronyms for product categories, not products. On their own they never match a vendor product
# ("ETL" must not become "Adeptia ETL Suite"; "EDA" must not become "Anadigm Designer2 EDA").
GENERIC_ACRONYMS = set("""eda etl elt erp crm cad cam cae ide api apis sdk hr hris hcm bi lms cms pos emr ehr scm plm mrp mes
vpn dbms rdbms ocr ai ml nlp llm ui ux qa seo sem saas paas iaas olap oltp rpa itsm cmms gis bim pdm dms ecm wms tms
siem ids ips mdm dlp iam sso ldap san nas ci cd cicd mlops devops orm mvc rest soap gui cli kpi roi sla""".split())


def acronym_names_product(acr: str, name: str) -> int:
    """Whether an acronym inside an O*NET software name stands for the product itself.

    Category acronyms (GENERIC_ACRONYMS: ETL, EDA, CRM, ERP, ...) are always rejected. Otherwise the acronym must
    lead the name, with or without its vendor ("IBM SPSS Statistics", "PHP: Hypertext Preprocessor"), close it
    ("Microsoft Power BI DAX"), or spell out neighbouring words ("Amazon Web Services AWS", "Hypertext markup
    language HTML"). An acronym in the middle of another product's name is not accepted on its own."""
    k = acr.lower()
    if k in GENERIC_ACRONYMS:
        return 0
    all_toks = re.findall(r"[A-Za-z0-9+#]+", name)
    toks = list(all_toks)
    low = " ".join(t.lower() for t in toks)
    for v in VENDORS:
        if low.startswith(v + " "):
            toks = toks[len(v.split()):]
            break
    core = [t for t in all_toks if t.lower() not in {"software", "suite", "platform", "system", "tool", "tools"}]
    positional = (all_toks and all_toks[0] == acr) or (toks and toks[0] == acr) or (core and core[-1] == acr)
    toks = all_toks
    words_ = [t.lower() for t in toks if t != acr]
    for start in range(len(words_)):
        w0 = words_[start]
        if k[0] not in w0[:2]:
            continue
        pos, li, wi, used = w0.index(k[0]) + 1, 1, start, {start}
        while li < len(k) and wi < len(words_):
            j = words_[wi].find(k[li], pos)
            if j >= 0:
                used.add(wi); pos = j + 1; li += 1
            else:
                wi += 1; pos = 0
        if li == len(k) and len(used) == max(used) - start + 1 and len(used) >= 2 and core and core[-1] == acr:
            return 2          # spelled out and closing the name: the name defines the acronym
    return 1 if positional else 0


def build_software_vocab(occupations: list[dict]) -> list[dict]:
    names = {}
    for o in occupations:
        for s in o["software"]:
            names.setdefault(s["name"], software_keys(s["name"]))
    return [{"name": n, "keys": k} for n, k in sorted(names.items())]


def text_ngrams(text: str, max_n: int = 6) -> dict[str, int]:
    """All 1..max_n token n-grams (as joined keys) -> index of the line where first seen."""
    out = {}
    for li, line in enumerate(text.split("\n")):
        toks = tokens(strip_bullet(line))
        for n in range(1, max_n + 1):
            for i in range(len(toks) - n + 1):
                out.setdefault(" ".join(toks[i:i + n]), li)
    for alias, target in ALIASES.items():
        if alias in out:
            out.setdefault(key_of(target), out[alias])
    return out


SECTION_HEAD = re.compile(r"^\s*(technical skills|key skills|core skills|skills( summary| & tools| and tools)?|core competencies|competencies|"
                          r"technologies|tools( and technologies| & technologies)?|areas of expertise|tech stack|expertise)\s*:?\s*(.*)$", re.I)
ANY_HEAD = re.compile(r"^\s*(experience|work experience|professional experience|employment( history)?|work history|education|academic projects?|projects?|certifications?|"
                      r"licenses?( and certifications?)?|"
                      r"achievements|awards|summary|profile|objective|languages|interests|publications|references|volunteer\w*|"
                      r"internships?|training|courses?)\s*:?\s*$", re.I)


def skills_section_items(text: str) -> list[dict]:
    """Items listed under a skills-type heading, with the line they came from."""
    items, active = [], False
    for raw in lines(text):
        # Normalise only the section marker/list decoration.  Evidence keeps the
        # original line, so users can still see precisely what was matched.
        structural = strip_bullet(raw)
        m = SECTION_HEAD.match(structural)
        if m:
            active = True
            rest = m.group(3)
            if rest:
                items += _split_items(rest, raw)
            continue
        if active and ANY_HEAD.match(structural):
            active = False
        if active:
            content = re.sub(r"^[A-Za-z /&]{2,30}:\s*", "", structural)  # drop "Languages:" style labels
            items += _split_items(content, raw)
    seen, out = set(), []
    for it in items:
        k = it["name"].lower()
        if k not in seen:
            seen.add(k); out.append(it)
    return out[:80]


def _split_items(s: str, line: str) -> list[dict]:
    parts = re.split(r"\s*(?:[,;|•·/]|\s-\s|\band\b)\s*", s)
    out = []
    for p in parts:
        # Parentheses are meaningful in a listed credential, e.g. "Basic Life
        # Support (BLS)"; do not trim only the closing side.
        p = p.strip(" .:-")
        if 1 <= len(p.split()) <= 5 and 1 < len(p) <= 40 and not p.isdigit():
            out.append({"name": p, "line": line.strip()})
    return out


def _has_capital_acronym(text: str, key: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(key.upper())}(?![A-Za-z0-9])", text))


class SkillMatcher:
    """Runtime matcher built from the index (software vocabulary and element embeddings)."""

    def __init__(self, software_vocab: list[dict], element_ids: list[str], element_emb: np.ndarray, content_model: dict,
                 element_threshold: float = SKILL_EVIDENCE_MIN):
        self.software_vocab = software_vocab
        self.key_to_names: dict[str, list[str]] = {}
        self.acronym_pairs: set[tuple[str, str]] = set()
        acr_strength: dict[str, dict[str, int]] = {}
        all_kinds = {}
        for item in software_vocab:
            # Keys are re-derived from the product name so that matching rules (e.g. acronym checks) apply to
            # indexes built by earlier releases too. The index itself, and therefore the ranking, is unchanged.
            all_kinds[item["name"]] = kinds = software_key_kinds(item["name"])
            for k, kind in kinds.items():
                if kind.startswith("acronym"):
                    self.acronym_pairs.add((k, item["name"]))
                    acr_strength.setdefault(k, {})[item["name"]] = int(kind.split(":")[1])
        # When several products share an acronym key, a resume that writes only the acronym ("SQL") names the product
        # whose name spells it out ("Structured query language SQL"), not every product that contains it
        # ("Microsoft SQL Server", "Oracle SQL Developer").
        acr_drop = set()
        for k, by_name in acr_strength.items():
            best = max(by_name.values())
            acr_drop |= {(k, n) for n, v in by_name.items() if v < best}
        for item in software_vocab:
            kinds = all_kinds[item["name"]]
            for k in [k for k in kinds if (k, item["name"]) not in acr_drop]:
                # Index artifacts are intentionally preserved between releases,
                # so apply the same ambiguity filter when loading legacy keys.
                if safe_software_key(k):
                    self.key_to_names.setdefault(k, []).append(item["name"])
        self.element_ids = element_ids
        self.element_pos = {e: i for i, e in enumerate(element_ids)}
        self.element_emb = element_emb
        self.content_model = content_model
        self.element_threshold = element_threshold

    # ---- resume-side extraction
    def extract(self, text: str) -> dict:
        grams = text_ngrams(text)
        text_lines = text.split("\n")
        found = {}
        for g, li in grams.items():
            for name in self.key_to_names.get(g, ()):
                if (g, name) in self.acronym_pairs and not _has_capital_acronym(text, g):
                    continue
                found.setdefault(name, {"name": name, "matched_text": g, "line": strip_bullet(text_lines[li])[:200]})
        listed = skills_section_items(text)
        for it in listed:
            k = key_of(it["name"])
            k = key_of(ALIASES.get(k, k))
            it["onet_names"] = sorted(self.key_to_names.get(k, []))[:3]
        return {"onet_software": sorted(found.values(), key=lambda x: x["name"].lower()), "listed": listed, "grams": grams,
                "lines": [strip_bullet(l)[:200] for l in text_lines]}

    # ---- occupation requirements and evidence
    def requirements(self, occ: dict, extracted: dict, resume_sents: list[str], sent_emb: np.ndarray, limits=None) -> dict:
        limits = limits or {"software": 12, "essential_skills": 10, "knowledge": 8, "transferable_skills": 6}
        grams = extracted["grams"]
        listed_keys = {key_of(it["name"]) for it in extracted["listed"]}
        found_sw = {s["name"]: s for s in extracted["onet_software"]}
        reqs = []
        for s in sorted(occ["software"], key=lambda x: x["name"] not in found_sw)[: limits["software"]]:
            ev = found_sw.get(s["name"])
            reqs.append({"name": s["name"], "category": "software", "importance": None, "hot": s["hot"], "in_demand": s["in_demand"],
                         "source": "O*NET Software Skills", "status": "evidenced" if ev else "not_found",
                         "evidence": ({"type": "named", "text": ev["line"], "matched": ev["matched_text"]} if ev else None)})
        sims = None
        if len(resume_sents) and self.element_emb is not None and len(self.element_ids):
            from .evidence import is_activity_statement
            eligible = np.array([is_activity_statement(s) for s in resume_sents], dtype=bool)
            if eligible.any():
                sims = sent_emb @ self.element_emb.T            # (n_sents, n_elements)
                sims[~eligible, :] = -1.0
        for cat, label in (("essential_skills", "O*NET Essential Skills"), ("knowledge", "O*NET Knowledge"),
                           ("transferable_skills", "O*NET Transferable Skills")):
            items = [x for x in occ[cat] if (x["importance"] or 0) >= IMPORTANCE_THRESHOLD and not x.get("suppressed")]
            for x in items[: limits[cat]]:
                ev = None
                k = key_of(x["name"])
                # multi-word names (e.g. "Critical Thinking") may appear anywhere; single words (e.g. "Science") only as a
                # listed skills item, so that "Computer Science" in a degree is not read as the skill "Science"
                named = (k in grams) if " " in k else (k in listed_keys)
                if named and k in grams:
                    ev = {"type": "named", "text": extracted["lines"][grams[k]], "matched": k}
                elif sims is not None and x["element_id"] in self.element_pos:
                    col = sims[:, self.element_pos[x["element_id"]]]
                    j = int(np.argmax(col))
                    if float(col[j]) >= self.element_threshold:
                        ev = {"type": "semantic", "text": resume_sents[j], "similarity": round(float(col[j]), 3)}
                    elif float(col[j]) >= SKILL_RELATED_MIN:
                        # close but below the evidence threshold: shown as related wording, item stays not confirmed
                        ev = {"type": "related", "text": resume_sents[j], "similarity": round(float(col[j]), 3)}
                confirmed = bool(ev) and ev["type"] != "related"
                reqs.append({"name": x["name"], "category": cat, "importance": x["importance"], "level": x.get("level"), "hot": False,
                             "in_demand": False, "source": label, "status": "evidenced" if confirmed else "not_confirmed", "evidence": ev,
                             "description": (self.content_model.get(x["element_id"]) or {}).get("description")})
        n = len(reqs)
        ev_n = sum(r["status"] == "evidenced" for r in reqs)
        by_cat = {}
        for r in reqs:
            c = by_cat.setdefault(r["category"], {"listed": 0, "evidenced": 0})
            c["listed"] += 1; c["evidenced"] += r["status"] == "evidenced"
        return {"items": reqs, "listed": n, "evidenced": ev_n, "coverage": (ev_n / n) if n else None, "by_category": by_cat,
                "data_note": None if n else "O*NET has no software, skill or knowledge ratings for this occupation, so no requirements are listed."}
