"""Default predictor: MiniLM semantic retrieval + TF-IDF lexical retrieval over O*NET occupation text.

Scoring (documented in docs/METHODOLOGY.md):
  semantic_i = cosine(MiniLM(resume), occupation_vector_i)       occupation_vector = weighted mean of
                                                                  description and task-group passage embeddings
  lexical_i  = cosine(TF-IDF(resume), TF-IDF(occupation_doc_i))  vectorizer fitted on the occupation corpus only
  combined_i = 0.80 * z(semantic)_i + 0.20 * z(lexical)_i         z = standardised over all rankable occupations
  optional:  + 0.15 * z(interest)_i when the user opts in to interest-based re-ranking
These are similarity scores. They are not probabilities and not accuracy estimates.
"""
from __future__ import annotations

import numpy as np

from .. import embeddings, config
from ..index import get_index
from ..textutil import redact_contact
from .base import RankedCareer

W_SEM, W_LEX, W_INTEREST = 0.80, 0.20, 0.15

def domain_weight(idx):
    if idx.kind == 'test_fixture' or config.MODEL_VARIANT != 'pretrained' or not config._bool('CAREERAI_ENABLE_DOMAIN', True):
        return 0.0
    import os
    w = float(os.environ.get('CAREERAI_DOMAIN_WEIGHT', '0.10'))
    if not 0 <= w <= .10:
        raise ValueError('CAREERAI_DOMAIN_WEIGHT must be between 0 and 0.10')
    return w



def zscore(x: np.ndarray, mask: np.ndarray) -> np.ndarray:
    v = x[mask]
    sd = float(v.std()) or 1.0
    return (x - float(v.mean())) / sd


class HybridRetrievalPredictor:
    name = "hybrid-minilm-tfidf"
    version = "1.2"
    score_semantics = ("Combined similarity: 80% pretrained MiniLM semantic and 20% TF-IDF lexical similarity, each standardised across all "
                       "O*NET occupations. A 10% ResumeAtlas domain prior and an optional 8% qualification-aware signal may be added; "
                       "interest re-ranking remains opt-in. Higher means the resume text is more similar to that occupation's O*NET description, "
                       "tasks and listed skills. It is not a probability, a confidence level or an accuracy estimate.")

    def describe(self) -> dict:
        idx = get_index()
        return {"name": self.name, "version": self.version, "type": "retrieval (pretrained MiniLM + TF-IDF with ResumeAtlas domain prior)",
                "model": embeddings.config.MINILM["model_id"], "model_revision": embeddings.config.MINILM["revision"],
                "weights": {"semantic": W_SEM, "lexical": W_LEX, "interest_optional": W_INTEREST, "domain_optional": domain_weight(idx), "qualification_aware": 0.08},
                "catalog": idx.describe(), "score_semantics": self.score_semantics}

    def raw_scores(self, text: str, interests: str | None = None) -> dict[str, np.ndarray]:
        idx = get_index()
        clean = redact_contact(text)
        r = embeddings.encode_document(clean)
        sem = idx.occ_emb @ r
        q = idx.vectorizer.transform([clean])
        lex = np.asarray((idx.tfidf_matrix @ q.T).todense()).ravel()
        out = {"semantic": sem.astype(np.float64), "lexical": lex.astype(np.float64), "_query": q}
        if interests and interests.strip():
            out["interest"] = (idx.occ_emb @ embeddings.encode_document(interests)).astype(np.float64)
        return out

    def rank(self, text: str, k: int = 3, preferences: dict | None = None) -> list[RankedCareer]:
        idx = get_index()
        prefs = preferences or {}
        use_int = bool(prefs.get("use_interests_for_ranking")) and bool((prefs.get("interests") or "").strip())
        s = self.raw_scores(text, prefs.get("interests") if use_int else None)
        mask = idx.rankable
        combined = W_SEM * zscore(s["semantic"], mask) + W_LEX * zscore(s["lexical"], mask)
        if use_int:
            combined = combined + W_INTEREST * zscore(s["interest"], mask)
        weight = domain_weight(idx)
        domain = None
        if weight:
            try:
                from ..domain import ranking_signal
                domain = ranking_signal(text, idx)
                if not np.isfinite(domain).all():
                    raise ValueError('Non-finite domain signal')
                combined = combined + weight * domain
            except Exception:
                import logging
                logging.getLogger(__name__).exception('Domain ranking unavailable; using baseline')
                domain = None
        qualification = None
        qualification_details = {"used": False}
        try:
            from ..qualification import ranking_signal as qualification_signal
            qualification, qualification_details = qualification_signal(text, idx)
            if qualification is not None:
                combined = combined + qualification_details["weight"] * qualification
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Qualification signal unavailable; using baseline")
            qualification = None
        combined = np.where(mask, combined, -np.inf)
        order = np.argsort(-combined, kind="stable")[:k]
        q = s["_query"]
        out = []
        for r, i in enumerate(order, 1):
            o = idx.occupations[int(i)]
            contrib = q.multiply(idx.tfidf_matrix[int(i)])
            terms = []
            if contrib.nnz:
                cols, vals = contrib.indices, contrib.data
                for j in np.argsort(-vals)[:8]:
                    terms.append(str(idx.feature_names[cols[j]]))
            scores = {"combined": float(combined[i]), "semantic": float(s["semantic"][i]), "lexical": float(s["lexical"][i])}
            if domain is not None:
                scores['domain_signal'] = float(domain[i])
                scores['domain_contribution'] = float(weight * domain[i])
            if use_int:
                scores["interest"] = float(s["interest"][i])
            if qualification is not None:
                scores["qualification_signal"] = float(qualification[i])
                scores["qualification_contribution"] = float(qualification_details["weight"] * qualification[i])
            out.append(RankedCareer(code=o["code"], rank=r, primary_score=float(combined[i]), scores=scores,
                                    details={"shared_terms": terms, "interest_reranking": use_int, "domain_reranking": domain is not None,
                                             "qualification_reranking": qualification_details,
                                             "semantic_percentile": float((s["semantic"][mask] < s["semantic"][i]).mean()),
                                             "lexical_percentile": float((s["lexical"][mask] < s["lexical"][i]).mean())}))
        return out
