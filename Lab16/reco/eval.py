"""Офлайн-оцінка: часове розбиття, метрики, bootstrap-інтервали, холодний старт."""
from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from . import config
from .data import Interaction
from .recsys import Recommender

COLD_DOCS = {
    "wiki_972df889aa",
    "wiki_55fe3d4a6b",
    "wiki_154dba6ee8",
    "gtfs_routes",
    "wiki_229cda165b",
    "wiki_49a07fd83d",
}


@dataclass
class UserSplit:
    user_id: str
    role: str
    train: list[Interaction]
    test: list[Interaction]

    @property
    def profile(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for inter in self.train:
            out[inter.doc_id] = out.get(inter.doc_id, 0.0) + inter.weight
        return out


def temporal_split(
    interactions: Iterable[Interaction],
    users_meta: dict[str, dict],
    test_size: int = 2,
) -> list[UserSplit]:
    by_user: dict[str, list[Interaction]] = defaultdict(list)
    for inter in interactions:
        by_user[inter.user_id].append(inter)
    splits: list[UserSplit] = []
    for user_id, rows in sorted(by_user.items()):
        rows.sort(key=lambda x: (x.ts, x.interaction_id))
        if len(rows) <= test_size:
            continue
        splits.append(
            UserSplit(
                user_id=user_id,
                role=users_meta.get(user_id, {}).get("role", "public"),
                train=rows[:-test_size],
                test=rows[-test_size:],
            )
        )
    return splits


def _dcg(rel: list[int]) -> float:
    return sum(r / math.log2(i + 2) for i, r in enumerate(rel))


def ndcg_at_k(recs: list[str], relevant: set[str], k: int) -> float:
    rel = [1 if d in relevant else 0 for d in recs[:k]]
    ideal = [1] * min(len(relevant), k)
    idcg = _dcg(ideal)
    return _dcg(rel) / idcg if idcg else 0.0


def user_metrics(recs: list[str], relevant: set[str], pop_counts: dict[str, float], n_train: int) -> dict:
    top5 = recs[:5]
    top10 = recs[:10]
    hits5 = sum(1 for d in top5 if d in relevant)
    novelty_vals = []
    for d in top10:
        freq = pop_counts.get(d, 0.0)
        p = freq / n_train if n_train and freq > 0 else 0.5 / max(n_train, 1)
        novelty_vals.append(-math.log2(max(p, 1e-9)))
    return {
        "precision@5": hits5 / 5.0,
        "recall@5": hits5 / len(relevant) if relevant else 0.0,
        "ndcg@10": ndcg_at_k(top10, relevant, 10),
        "novelty": sum(novelty_vals) / len(novelty_vals) if novelty_vals else 0.0,
        "hits@5": hits5,
        "n_test": len(relevant),
    }


def _aggregate(rows: list[dict], recommended: set[str], catalog_size: int) -> dict:
    n = len(rows)
    return {
        "n_users": n,
        "precision@5": round(sum(r["precision@5"] for r in rows) / n, 4),
        "recall@5": round(sum(r["recall@5"] for r in rows) / n, 4),
        "ndcg@10": round(sum(r["ndcg@10"] for r in rows) / n, 4),
        "coverage": round(len(recommended) / catalog_size, 4) if catalog_size else 0.0,
        "novelty": round(sum(r["novelty"] for r in rows) / n, 4),
        "n_recommended_unique": len(recommended),
        "catalog_size": catalog_size,
    }


def _bootstrap_ci(
    per_user: list[dict],
    catalog_size: int,
    n_boot: int = config.N_BOOTSTRAP,
    seed: int = config.BOOTSTRAP_SEED,
) -> dict:
    rng = random.Random(seed)
    n = len(per_user)
    stats = {k: [] for k in ("precision@5", "recall@5", "ndcg@10", "coverage", "novelty")}
    for _ in range(n_boot):
        sample = [per_user[rng.randrange(n)] for _ in range(n)]
        recommended = set()
        for row in sample:
            recommended.update(row["top10"])
        agg = _aggregate(sample, recommended, catalog_size)
        for k in stats:
            stats[k].append(agg[k])
    out = {}
    for k, vals in stats.items():
        vals.sort()
        lo = vals[int(0.025 * (len(vals) - 1))]
        hi = vals[int(0.975 * (len(vals) - 1))]
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)
        out[k] = {
            "mean": round(mean, 4),
            "ci95_low": round(lo, 4),
            "ci95_high": round(hi, 4),
            "std": round(math.sqrt(var), 4),
        }
    return out


def evaluate_configs(
    reco: Recommender,
    splits: list[UserSplit],
    configs: dict[str, dict],
    catalog_size: int,
) -> dict:
    pop_counts_raw: dict[str, float] = defaultdict(float)
    n_train = 0
    for split in splits:
        for inter in split.train:
            pop_counts_raw[inter.doc_id] += 1.0
            n_train += 1

    results: dict[str, dict] = {}
    for name, cfg in configs.items():
        per_user: list[dict] = []
        recommended: set[str] = set()
        for split in splits:
            allowed, _report = reco.filter_allowed(role=split.role)
            recs = reco.rank(
                allowed,
                method=cfg["method"],
                profile_weights=split.profile,
                k=10,
                params=cfg.get("params"),
            )
            ids = [r.doc_id for r in recs]
            recommended.update(ids)
            row = user_metrics(ids, {i.doc_id for i in split.test}, pop_counts_raw, n_train)
            row.update({"user_id": split.user_id, "top10": ids})
            per_user.append(row)
        agg = _aggregate(per_user, recommended, catalog_size)
        agg["bootstrap"] = _bootstrap_ci(per_user, catalog_size)
        agg["config"] = cfg
        results[name] = {
            "aggregate": agg,
            "per_user": [
                {
                    "user_id": r["user_id"],
                    "precision@5": round(r["precision@5"], 4),
                    "recall@5": round(r["recall@5"], 4),
                    "ndcg@10": round(r["ndcg@10"], 4),
                    "novelty": round(r["novelty"], 4),
                    "top10": r["top10"],
                }
                for r in per_user
            ],
        }
    return results


def evaluate_cold_start(
    reco: Recommender,
    splits: list[UserSplit],
    cold_queries: list[dict],
    configs: dict[str, dict],
) -> dict:
    # ---- новий користувач: є лише текстовий запит ----
    new_user: dict[str, dict] = {}
    for name, cfg in configs.items():
        rows = []
        recommended = set()
        for cq in cold_queries:
            allowed, _ = reco.filter_allowed(role="public")
            recs = reco.rank(
                allowed,
                method=cfg["method"],
                query=cq["query"],
                k=10,
                params=cfg.get("params"),
            )
            ids = [r.doc_id for r in recs]
            recommended.update(ids)
            gt = set(cq["ground_truth"])
            rows.append(
                {
                    "user_id": cq["user_id"],
                    "top5": ids[:5],
                    "precision@5": sum(1 for d in ids[:5] if d in gt) / 5.0,
                    "recall@5": sum(1 for d in ids[:5] if d in gt) / len(gt),
                    "ndcg@10": ndcg_at_k(ids, gt, 10),
                }
            )
        new_user[name] = {
            "n_users": len(rows),
            "precision@5": round(sum(r["precision@5"] for r in rows) / len(rows), 4),
            "recall@5": round(sum(r["recall@5"] for r in rows) / len(rows), 4),
            "ndcg@10": round(sum(r["ndcg@10"] for r in rows) / len(rows), 4),
            "coverage": round(len(recommended) / len(reco.items), 4),
            "per_user": rows,
        }

    # ---- новий документ: 6 документів відсутні в тренуванні ----
    new_doc: dict[str, dict] = {}
    for name, cfg in configs.items():
        cold_hits = cold_total = warm_hits = warm_total = 0
        exposure: set[str] = set()
        for split in splits:
            allowed, _ = reco.filter_allowed(role=split.role)
            recs = reco.rank(
                allowed,
                method=cfg["method"],
                profile_weights=split.profile,
                k=10,
                params=cfg.get("params"),
            )
            ids = [r.doc_id for r in recs]
            exposure.update(d for d in ids if d in COLD_DOCS)
            for inter in split.test:
                hit = inter.doc_id in ids
                if inter.doc_id in COLD_DOCS:
                    cold_total += 1
                    cold_hits += int(hit)
                else:
                    warm_total += 1
                    warm_hits += int(hit)
        new_doc[name] = {
            "cold_docs": len(COLD_DOCS),
            "cold_test_interactions": cold_total,
            "cold_hit_rate@10": round(cold_hits / cold_total, 4) if cold_total else 0.0,
            "warm_test_interactions": warm_total,
            "warm_hit_rate@10": round(warm_hits / warm_total, 4) if warm_total else 0.0,
            "cold_doc_exposure": len(exposure),
            "cold_doc_exposure_rate": round(len(exposure) / len(COLD_DOCS), 4),
        }
    return {"new_user": new_user, "new_document": new_doc}
