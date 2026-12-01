"""Офлайн-оцінка рекомендацій ЛР16: метрики, bootstrap, холодний старт."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reco import config
from reco.data import load_graph, load_interactions, load_items, load_jsonl
from reco.embeddings import EmbeddingStore, build_doc_embeddings
from reco.eval import evaluate_cold_start, evaluate_configs, temporal_split
from reco.recsys import Recommender

CONFIGS = {
    "popularity": {"method": "popularity"},
    "graph": {"method": "graph"},
    "embedding": {"method": "embedding"},
    "hybrid_rrf": {
        "method": "hybrid_rrf",
        "params": {"rrf_k": 60, "rrf_weights": [1.0, 1.0, 0.5]},
    },
    "hybrid_weighted": {
        "method": "hybrid_weighted",
        "params": {"alpha_graph": 0.45, "beta_embedding": 0.45, "gamma_popularity": 0.10},
    },
    "hybrid_embedding_heavy": {
        "method": "hybrid_weighted",
        "params": {"alpha_graph": 0.20, "beta_embedding": 0.70, "gamma_popularity": 0.10},
    },
}


def main() -> None:
    items = load_items()
    graph = load_graph(items=items)
    doc_ids, matrix = build_doc_embeddings(items)
    emb = EmbeddingStore(doc_ids, matrix)
    interactions = load_interactions()
    users_meta = {u["user_id"]: u for u in load_jsonl(config.USERS)}
    cold_queries = load_jsonl(config.COLD_QUERIES)

    splits = temporal_split(interactions, users_meta, test_size=2)
    global_train = [inter for split in splits for inter in split.train]
    reco = Recommender(items, graph, emb, global_train)

    results = evaluate_configs(reco, splits, CONFIGS, catalog_size=len(items))
    cold = evaluate_cold_start(reco, splits, cold_queries, CONFIGS)

    best_name = max(
        results,
        key=lambda n: (
            results[n]["aggregate"]["ndcg@10"],
            results[n]["aggregate"]["precision@5"],
            results[n]["aggregate"]["recall@5"],
        ),
    )
    payload = {
        "lab": "ЛР16",
        "seed": config.SEED,
        "embedding_model": config.EMBED_MODEL,
        "reference_date": config.REFERENCE_DATE.isoformat(),
        "n_items": len(items),
        "n_interactions": len(interactions),
        "n_warm_users": len(splits),
        "n_cold_users": len(cold_queries),
        "split": {
            "type": "temporal per-user leave-last-2",
            "train": "усі взаємодії, крім останніх 2 за часом",
            "test": "останні 2 взаємодії кожного користувача",
            "no_leakage": "popularity/profile лише з train; 6 документів відсутні в train",
            "test_interactions": sum(len(s.test) for s in splits),
            "train_interactions": sum(len(s.train) for s in splits),
        },
        "filters_in_eval": "лише sensitivity за роллю користувача; verified/freshness демонструються окремо",
        "configs": results,
        "cold_start": cold,
        "best_config": best_name,
        "best_reason": "максимум nDCG@10, потім precision@5 і recall@5; інтервали bootstrap враховано",
    }

    config.RESULTS.mkdir(parents=True, exist_ok=True)
    (config.RESULTS / "reco_metrics.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    with (config.RESULTS / "eval_table.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["config", "precision@5", "recall@5", "ndcg@10", "coverage", "novelty",
             "ndcg_ci95_low", "ndcg_ci95_high"]
        )
        for name in CONFIGS:
            agg = results[name]["aggregate"]
            ci = agg["bootstrap"]["ndcg@10"]
            writer.writerow(
                [name, agg["precision@5"], agg["recall@5"], agg["ndcg@10"],
                 agg["coverage"], agg["novelty"], ci["ci95_low"], ci["ci95_high"]]
            )

    (config.RESULTS / "cold_start.json").write_text(
        json.dumps(cold, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"users={len(splits)} items={len(items)} train={len(global_train)}")
    for name in CONFIGS:
        a = results[name]["aggregate"]
        ci = a["bootstrap"]["ndcg@10"]
        print(
            f"{name:24s} P@5={a['precision@5']:.4f} R@5={a['recall@5']:.4f} "
            f"nDCG@10={a['ndcg@10']:.4f} [{ci['ci95_low']:.4f},{ci['ci95_high']:.4f}] "
            f"cov={a['coverage']:.4f} nov={a['novelty']:.4f}"
        )
    print("best:", best_name)


if __name__ == "__main__":
    main()
