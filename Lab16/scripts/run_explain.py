"""Пояснення зі шляху графа, автоперевірка та сценарії холодного старту."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reco import config
from reco.data import load_graph, load_interactions, load_items, load_jsonl
from reco.embeddings import EmbeddingStore, build_doc_embeddings
from reco.eval import COLD_DOCS, temporal_split
from reco.explain import build_explanations, control_hallucination, verify_explanation
from reco.recsys import Recommender


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-llm", action="store_true", help="перефразувати 5 прикладів через локальну gemma4:e4b")
    args = ap.parse_args()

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

    # ---- 5 прикладів пояснень зі шляху ----
    example_user = next(s for s in splits if s.user_id == "u001")
    allowed, report = reco.filter_allowed(role=example_user.role)
    recs = reco.rank(allowed, method="graph", profile_weights=example_user.profile, k=5)
    examples = build_explanations(reco, recs, live=args.live_llm)

    # ---- масова автоперевірка: 20 користувачів × top-5 ----
    checks = []
    controls = []
    for split in splits[:20]:
        allowed, _ = reco.filter_allowed(role=split.role)
        recs = reco.rank(allowed, method="graph", profile_weights=split.profile, k=5)
        for exp in build_explanations(reco, recs, live=False):
            checks.append(exp["check"])
            controls.append(control_hallucination(exp))
    correct = sum(1 for c in checks if c["ok"])
    caught = sum(1 for c in controls if not c["ok"])
    summary = {
        "n_checked": len(checks),
        "n_correct": correct,
        "fraction_correct": round(correct / len(checks), 4) if checks else 0.0,
        "n_controls": len(controls),
        "n_controls_caught": caught,
        "control_detection_rate": round(caught / len(controls), 4) if controls else 0.0,
        "examples_with_path": sum(1 for e in examples if e["path"] is not None),
        "llm_used": bool(args.live_llm),
        "model": "gemma4:e4b" if args.live_llm else None,
    }
    payload = {
        "user_id": example_user.user_id,
        "filter_report": report.as_dict(),
        "examples": examples,
        "check_summary": summary,
    }
    (config.RESULTS / "explanations.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    if args.live_llm:
        with (config.LLM_LOG / "raw_paraphrase.jsonl").open("a", encoding="utf-8") as fh:
            for exp in examples:
                if exp.get("llm"):
                    fh.write(json.dumps({"doc_id": exp["doc_id"], **exp["llm"]}, ensure_ascii=False) + "\n")

    # ---- приклади холодного старту ----
    cold_user = cold_queries[0]
    cold_allowed, _ = reco.filter_allowed(role="public")
    cold_recs = reco.rank(cold_allowed, method="embedding", query=cold_user["query"], k=5)
    cold_doc = "wiki_154dba6ee8"
    best_user = None
    best_score = -1.0
    for split in splits:
        if cold_doc in split.profile:
            continue
        allowed, _ = reco.filter_allowed(role=split.role)
        scores = reco.embedding_scores(allowed, profile_weights=split.profile)
        if scores.get(cold_doc, 0.0) > best_score:
            best_score = scores.get(cold_doc, 0.0)
            best_user = split
    new_doc_allowed, _ = reco.filter_allowed(role=best_user.role)
    new_doc_recs = reco.rank(
        new_doc_allowed,
        method="embedding",
        profile_weights=best_user.profile,
        k=10,
    )
    cold_examples = {
        "new_user": {
            "user_id": cold_user["user_id"],
            "query": cold_user["query"],
            "ground_truth": cold_user["ground_truth"],
            "top5": [r.as_dict() for r in cold_recs],
            "hit@5": sum(1 for r in cold_recs if r.doc_id in set(cold_user["ground_truth"])),
        },
        "new_document": {
            "doc_id": cold_doc,
            "title": items[cold_doc].title,
            "best_matching_user": best_user.user_id if best_user else None,
            "similarity": round(best_score, 4),
            "rank_of_new_doc": next(
                (i + 1 for i, r in enumerate(new_doc_recs) if r.doc_id == cold_doc), None
            ),
            "top10": [r.doc_id for r in new_doc_recs],
        },
    }
    (config.RESULTS / "cold_start_examples.json").write_text(
        json.dumps(cold_examples, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("new user hit@5:", cold_examples["new_user"]["hit@5"])
    print("new doc rank:", cold_examples["new_document"]["rank_of_new_doc"])


if __name__ == "__main__":
    main()
