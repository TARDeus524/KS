"""Графовий, embedding- та популярнісний рекомендатори й гібридне ранжування."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from . import config
from .data import GraphIndex, Interaction, Item
from .embeddings import EmbeddingStore, embed_query

GRAPH_DECAY = 0.6
GRAPH_MAX_HOPS = 2


@dataclass
class Recommendation:
    doc_id: str
    title: str
    score: float
    method: str
    components: dict[str, float] = field(default_factory=dict)
    path: dict | None = None

    def as_dict(self) -> dict:
        return {
            "doc_id": self.doc_id,
            "title": self.title,
            "score": round(self.score, 6),
            "method": self.method,
            "components": {k: round(v, 6) for k, v in self.components.items()},
            "path": self.path,
        }


@dataclass
class FilterReport:
    role: str
    total: int
    allowed: int
    excluded_sensitivity: int
    excluded_unverified: int
    excluded_stale: int
    require_verified: bool
    max_age_days: int | None
    reference_date: str

    def as_dict(self) -> dict:
        return {
            "role": self.role,
            "total": self.total,
            "allowed": self.allowed,
            "excluded_sensitivity": self.excluded_sensitivity,
            "excluded_unverified": self.excluded_unverified,
            "excluded_stale": self.excluded_stale,
            "require_verified": self.require_verified,
            "max_age_days": self.max_age_days,
            "reference_date": self.reference_date,
        }


def _normalize(scores: dict[str, float]) -> dict[str, float]:
    if not scores:
        return {}
    lo = min(scores.values())
    hi = max(scores.values())
    if hi - lo < 1e-12:
        return {k: (1.0 if hi > 0 else 0.0) for k in scores}
    return {k: (v - lo) / (hi - lo) for k, v in scores.items()}


def _top(scores: dict[str, float], k: int) -> list[tuple[str, float]]:
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:k]


def _ranks(scores: dict[str, float]) -> dict[str, int]:
    return {doc_id: rank + 1 for rank, (doc_id, _s) in enumerate(_top(scores, len(scores)))}


class Recommender:
    def __init__(
        self,
        items: dict[str, Item],
        graph: GraphIndex,
        embeddings: EmbeddingStore,
        train_interactions: Iterable[Interaction],
    ):
        self.items = items
        self.graph = graph
        self.embeddings = embeddings
        self.pop_counts: dict[str, float] = {}
        self.pop_last: dict[str, date] = {}
        for inter in train_interactions:
            self.pop_counts[inter.doc_id] = self.pop_counts.get(inter.doc_id, 0.0) + inter.weight
            d = inter.ts.date()
            if inter.doc_id not in self.pop_last or d > self.pop_last[inter.doc_id]:
                self.pop_last[inter.doc_id] = d

    # ---------- фільтри ----------
    def filter_allowed(
        self,
        role: str = "public",
        require_verified: bool = False,
        max_age_days: int | None = None,
        reference_date: date | None = None,
    ) -> tuple[set[str], FilterReport]:
        if role not in config.ROLES:
            raise ValueError(f"невідома роль: {role}")
        permitted = config.ROLES[role]
        ref = reference_date or config.REFERENCE_DATE
        allowed: set[str] = set()
        ex_sens = ex_ver = ex_stale = 0
        for doc_id, item in self.items.items():
            if item.sensitivity not in permitted:
                ex_sens += 1
                continue
            if require_verified and doc_id not in self.graph.doc_verified:
                ex_ver += 1
                continue
            if max_age_days is not None and (ref - item.date).days > max_age_days:
                ex_stale += 1
                continue
            allowed.add(doc_id)
        report = FilterReport(
            role=role,
            total=len(self.items),
            allowed=len(allowed),
            excluded_sensitivity=ex_sens,
            excluded_unverified=ex_ver,
            excluded_stale=ex_stale,
            require_verified=require_verified,
            max_age_days=max_age_days,
            reference_date=ref.isoformat(),
        )
        return allowed, report

    # ---------- популярність ----------
    def popularity_scores(self, allowed: set[str]) -> dict[str, float]:
        out = {}
        for doc_id in allowed:
            count = self.pop_counts.get(doc_id, 0.0)
            last = self.pop_last.get(doc_id)
            recency = 0.0
            if last is not None:
                recency = max(0.0, 1.0 - (config.REFERENCE_DATE - last).days / 60.0)
            out[doc_id] = count + 0.01 * recency
        return out

    # ---------- embeddings ----------
    def embedding_scores(
        self,
        allowed: set[str],
        profile_weights: dict[str, float] | None = None,
        query: str | None = None,
    ) -> dict[str, float]:
        if query:
            vec = embed_query(query)
        elif profile_weights:
            vec = self.embeddings.profile_vector(profile_weights)
        else:
            return {d: 0.0 for d in allowed}
        return self.embeddings.scores(vec, allowed)

    # ---------- граф ----------
    def _graph_bfs(self, profile_weights: dict[str, float]) -> dict[str, dict]:
        seed_entities: dict[str, float] = {}
        for doc_id, w in profile_weights.items():
            for ent in self.graph.doc_entities.get(doc_id, set()):
                seed_entities[ent] = seed_entities.get(ent, 0.0) + float(w)

        best: dict[str, dict] = {}
        queue: deque[str] = deque()
        for ent, w in seed_entities.items():
            idf = self.graph.entity_idf.get(ent, 1.0)
            best[ent] = {
                "weight": w * idf,
                "start": ent,
                "hops": 0,
                "chain": [],
            }
            queue.append(ent)

        while queue:
            ent = queue.popleft()
            parent = best[ent]
            if parent["hops"] >= GRAPH_MAX_HOPS:
                continue
            for nbr, pred, conf, evidence, src_doc in self.graph.entity_edges.get(ent, []):
                idf = self.graph.entity_idf.get(nbr, 1.0)
                cand = {
                    "weight": parent["weight"] * GRAPH_DECAY * max(conf, 0.2) * idf,
                    "start": parent["start"],
                    "hops": parent["hops"] + 1,
                    "chain": parent["chain"]
                    + [
                        {
                            "from": ent,
                            "to": nbr,
                            "predicate": pred,
                            "confidence": round(conf, 4),
                            "evidence": evidence,
                            "source_doc": src_doc,
                        }
                    ],
                }
                if cand["weight"] > best.get(nbr, {"weight": -1.0})["weight"]:
                    best[nbr] = cand
                    queue.append(nbr)
        return best

    def graph_scores(
        self,
        allowed: set[str],
        profile_weights: dict[str, float] | None = None,
    ) -> tuple[dict[str, float], dict[str, dict]]:
        if not profile_weights:
            return {d: 0.0 for d in allowed}, {}
        best = self._graph_bfs(profile_weights)
        scores: dict[str, float] = {}
        paths: dict[str, dict] = {}
        for doc_id in allowed:
            ents = self.graph.doc_entities.get(doc_id, set())
            total = 0.0
            best_ent = None
            for ent in ents:
                if ent in best:
                    total += best[ent]["weight"]
                    if best_ent is None or best[ent]["weight"] > best[best_ent]["weight"]:
                        best_ent = ent
            scores[doc_id] = total
            if best_ent is not None:
                info = best[best_ent]
                start = info["start"]
                src_docs = self.graph.entity_docs.get(start, set()) & set(profile_weights)
                src_doc = max(src_docs, key=lambda d: profile_weights.get(d, 0.0)) if src_docs else None
                if src_doc:
                    paths[doc_id] = {
                        "source_doc": src_doc,
                        "source_title": self.items[src_doc].title if src_doc in self.items else src_doc,
                        "candidate_doc": doc_id,
                        "candidate_title": self.items[doc_id].title,
                        "start_entity": start,
                        "start_label": self.graph.entity_label.get(start, start),
                        "end_entity": best_ent,
                        "end_label": self.graph.entity_label.get(best_ent, best_ent),
                        "hops": info["hops"],
                        "chain": [
                            {
                                **edge,
                                "from_label": self.graph.entity_label.get(edge["from"], edge["from"]),
                                "to_label": self.graph.entity_label.get(edge["to"], edge["to"]),
                            }
                            for edge in info["chain"]
                        ],
                        "path_weight": round(info["weight"], 6),
                        "entities": sorted(
                            {
                                self.graph.entity_label.get(start, start),
                                self.graph.entity_label.get(best_ent, best_ent),
                                *[
                                    self.graph.entity_label.get(x, x)
                                    for edge in info["chain"]
                                    for x in (edge["from"], edge["to"])
                                ],
                            }
                        ),
                        "evidence": [edge["evidence"] for edge in info["chain"] if edge["evidence"]][:3],
                    }
        return scores, paths

    # ---------- гібрид ----------
    def _rank_components(
        self,
        allowed: set[str],
        profile_weights: dict[str, float] | None,
        query: str | None,
    ) -> tuple[dict[str, dict[str, float]], dict[str, dict]]:
        pop = self.popularity_scores(allowed)
        emb = self.embedding_scores(allowed, profile_weights=profile_weights, query=query)
        graph, paths = self.graph_scores(allowed, profile_weights=profile_weights)
        return {"popularity": pop, "embedding": emb, "graph": graph}, paths

    def rank(
        self,
        allowed: set[str],
        method: str = "hybrid_weighted",
        profile_weights: dict[str, float] | None = None,
        query: str | None = None,
        k: int = config.TOP_K,
        params: dict | None = None,
    ) -> list[Recommendation]:
        params = {**config.DEFAULT_HYBRID, **(params or {})}
        comps, paths = self._rank_components(allowed, profile_weights, query)

        if method == "popularity":
            chosen = comps["popularity"]
        elif method == "graph":
            chosen = comps["graph"]
        elif method == "embedding":
            chosen = comps["embedding"]
        elif method == "hybrid_rrf":
            ranks = {name: _ranks(scores) for name, scores in comps.items()}
            weights = dict(zip(("graph", "embedding", "popularity"), params["rrf_weights"]))
            rrf_k = float(params["rrf_k"])
            chosen = {}
            for doc_id in allowed:
                chosen[doc_id] = sum(
                    weights[name] / (rrf_k + ranks[name].get(doc_id, 10**9))
                    for name in ranks
                )
        elif method == "hybrid_weighted":
            norm = {name: _normalize(scores) for name, scores in comps.items()}
            chosen = {}
            for doc_id in allowed:
                chosen[doc_id] = (
                    params["alpha_graph"] * norm["graph"].get(doc_id, 0.0)
                    + params["beta_embedding"] * norm["embedding"].get(doc_id, 0.0)
                    + params["gamma_popularity"] * norm["popularity"].get(doc_id, 0.0)
                )
        else:
            raise ValueError(f"невідомий метод: {method}")

        out: list[Recommendation] = []
        for doc_id, score in _top(chosen, k):
            out.append(
                Recommendation(
                    doc_id=doc_id,
                    title=self.items[doc_id].title,
                    score=score,
                    method=method,
                    components={name: comps[name].get(doc_id, 0.0) for name in comps},
                    path=paths.get(doc_id),
                )
            )
        return out

    def explain(self, rec: Recommendation) -> dict:
        if rec.path:
            path = rec.path
            labels = [path["start_label"]]
            for edge in path["chain"]:
                labels.append(edge["to_label"])
            if path["hops"] == 0:
                text = (
                    f"Рекомендуємо «{rec.title}», бо вона, як і «{path['source_title']}» "
                    f"з вашої історії, згадує сутність «{path['start_label']}»."
                )
            else:
                steps = " → ".join(
                    f"«{edge['from_label']}» —{edge['predicate']}→ «{edge['to_label']}»"
                    for edge in path["chain"]
                )
                text = (
                    f"Рекомендуємо «{rec.title}»: у вашій історії є "
                    f"«{path['source_title']}», пов'язаний шляхом {steps}."
                )
            return {
                "doc_id": rec.doc_id,
                "title": rec.title,
                "text": text,
                "path": path,
                "allowed_entities": sorted(set(labels + [path["source_title"], rec.title])),
                "source": "graph_path",
            }
        return {
            "doc_id": rec.doc_id,
            "title": rec.title,
            "text": (
                f"Рекомендуємо «{rec.title}» за змістовою близькістю до вашої історії; "
                "графового шляху для цієї пари немає."
            ),
            "path": None,
            "allowed_entities": [rec.title],
            "source": "embedding_fallback",
        }
