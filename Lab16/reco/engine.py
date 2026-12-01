"""Єдиний рушій рекомендацій для API, CLI та демо."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import config
from .data import load_graph, load_interactions, load_items, load_jsonl
from .embeddings import EmbeddingStore, build_doc_embeddings, embed_query
from .eval import temporal_split
from .explain import build_explanations, verify_explanation
from .recsys import Recommendation, Recommender


class Engine:
    def __init__(self) -> None:
        self.items = load_items()
        self.graph = load_graph(items=self.items)
        doc_ids, matrix = build_doc_embeddings(self.items)
        self.embeddings = EmbeddingStore(doc_ids, matrix)
        self.interactions = load_interactions()
        self.users = {u["user_id"]: u for u in load_jsonl(config.USERS)}
        self.cold_queries = {q["user_id"]: q for q in load_jsonl(config.COLD_QUERIES)}
        self.splits = temporal_split(self.interactions, self.users, test_size=2)
        self.split_by_user = {s.user_id: s for s in self.splits}
        self.global_train = [inter for split in self.splits for inter in split.train]
        self.reco = Recommender(self.items, self.graph, self.embeddings, self.global_train)
        self._metrics: dict | None = None

    def profile(self, user_id: str) -> dict[str, float]:
        split = self.split_by_user.get(user_id)
        return split.profile if split else {}

    def user_role(self, user_id: str, role: str | None = None) -> str:
        if role:
            return role
        return self.users.get(user_id, {}).get("role", "public")

    def recommend(
        self,
        user_id: str,
        role: str | None = None,
        k: int = 5,
        method: str = "hybrid_weighted",
        require_verified: bool = False,
        max_age_days: int | None = None,
    ) -> dict:
        role = self.user_role(user_id, role)
        allowed, report = self.reco.filter_allowed(
            role=role, require_verified=require_verified, max_age_days=max_age_days
        )
        profile = self.profile(user_id)
        if not profile:
            cold = self.cold_queries.get(user_id)
            if cold:
                return self.query(cold["query"], role=role, k=k, method=method,
                                  require_verified=require_verified, max_age_days=max_age_days)
            return {"status": "abstain", "answer": "не знаю: немає історії для персоналізації",
                    "recommendations": [], "filter": report.as_dict()}
        recs = self.reco.rank(allowed, method=method, profile_weights=profile, k=k)
        return {
            "status": "ok",
            "user_id": user_id,
            "role": role,
            "method": method,
            "filter": report.as_dict(),
            "recommendations": [r.as_dict() for r in recs],
        }

    def guard(self, query: str) -> tuple[bool, str | None]:
        for pattern in config.INJECTION_PATTERNS:
            if re.search(pattern, query, flags=re.IGNORECASE):
                return False, f"заблоковано шаблоном ін'єкції: {pattern}"
        return True, None

    def query(
        self,
        query: str,
        role: str = "public",
        k: int = 5,
        method: str = "embedding",
        require_verified: bool = False,
        max_age_days: int | None = None,
    ) -> dict:
        ok, reason = self.guard(query)
        if not ok:
            return {"status": "blocked", "answer": reason, "recommendations": []}
        allowed, report = self.reco.filter_allowed(
            role=role, require_verified=require_verified, max_age_days=max_age_days
        )
        recs = self.reco.rank(allowed, method=method, query=query, k=k)
        if not recs:
            return {"status": "abstain", "answer": "не знаю", "recommendations": [],
                    "filter": report.as_dict()}
        vec = embed_query(query)
        max_sim = max(float(np.dot(vec, self.embeddings.vector(d))) for d in allowed)
        ql = query.lower()
        tokens = [t for t in re.findall(r"[а-яіїєґa-z0-9]{4,}", ql)]
        title_hits = 0
        for token in tokens:
            stem = token[:4]
            if any(stem in self.items[d].title.lower() for d in allowed):
                title_hits += 1
        graph_hits = sum(
            1
            for _ent, label in self.graph.entity_label.items()
            if len(label) > 3 and label.lower() in ql
        )
        if title_hits == 0 and graph_hits == 0:
            return {"status": "abstain", "answer": "не знаю: у сховищі немає достатньо близьких знань",
                    "recommendations": [], "max_cosine": round(max_sim, 4),
                    "title_hits": title_hits, "entity_hits": graph_hits,
                    "filter": report.as_dict()}
        return {
            "status": "ok",
            "query": query,
            "role": role,
            "method": method,
            "max_cosine": round(max_sim, 4),
            "filter": report.as_dict(),
            "recommendations": [r.as_dict() for r in recs],
        }

    def explain(self, user_id: str, doc_id: str, method: str = "hybrid_weighted", live: bool = False) -> dict:
        role = self.user_role(user_id)
        allowed, report = self.reco.filter_allowed(role=role)
        profile = self.profile(user_id)
        recs = self.reco.rank(allowed, method=method, profile_weights=profile, k=len(allowed))
        rec = next((r for r in recs if r.doc_id == doc_id), None)
        if rec is None:
            if doc_id not in self.items:
                return {"status": "error", "answer": "невідомий документ"}
            rec = Recommendation(doc_id=doc_id, title=self.items[doc_id].title, score=0.0, method="manual")
        exp = build_explanations(self.reco, [rec], live=live)[0]
        return {"status": "ok", "user_id": user_id, "filter": report.as_dict(), "explanation": exp}

    def metrics(self) -> dict:
        if self._metrics is None:
            path = config.RESULTS / "reco_metrics.json"
            self._metrics = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        return self._metrics


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    return Engine()
