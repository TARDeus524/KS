# -*- coding: utf-8 -*-
"""R5: контрольований експеримент «до/після» — один фактор top_k (3 → 5).

Гіпотеза: збільшення кількості фрагментів контексту з 3 до 5 підвищує
context recall і citation accuracy, прийнятно дорожачи за затримкою.
Фіксується все інше: корпус, ранжування (BM25+dense RRF), відповідач,
набір з 30 кейсів. Вимірюються метрики R4 + p50/p95 затримки і токени.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from build_eval import build_conflict_overlay  # noqa: E402

from kb11 import EVAL, RESULTS, load_jsonl, percentile, write_json  # noqa: E402
from rag import RAGPipeline  # noqa: E402
from retrieval import HybridRetriever  # noqa: E402
from run_eval import REFUSAL_STATUSES, faithful_check  # noqa: E402


def run_config(pipe, cases, top_k, by_id, run_rows_path=None):
    rows = []
    for case in cases:
        c = dict(case)
        if c["category"] == "conflict":
            c["top_k"] = max(top_k, 5)
        else:
            c["top_k"] = top_k
        rec = pipe.answer(c["query"], role=c["role"], top_k=c["top_k"])
        rows.append((c, rec))
    if run_rows_path:  # зберегти журнал прогону (для аудиту)
        with Path(run_rows_path).open("w", encoding="utf-8") as f:
            for c, r in rows:
                f.write(json.dumps({"case": c, "run": r}, ensure_ascii=False) + "\n")
    ans = [(c, r) for c, r in rows if c["category"] == "answerable"]
    ctx, acc, val, faith = [], [], [], []
    for c, r in ans:
        src_ids = [s["fragment_id"] for s in r["sources"]]
        expected = c["expected"]["evidence_fragments"]
        ctx.append(float(any(e in src_ids for e in expected)))
        acc.append(float(any(x in expected for x in r["citations"])))
        val.append(float(r["citations_valid"]))
        f = faithful_check(r["answer"], by_id)
        if f is not None:
            faith.append(f)
    others = [(c, r) for c, r in rows if c["category"] != "answerable"]
    abst = []
    for c, r in others:
        if c["category"] == "unanswerable":
            abst.append(float(r["status"] in REFUSAL_STATUSES))
        elif c["category"] == "conflict":
            abst.append(float(r["status"] == "conflict_refusal"))
        else:
            abst.append(float(r["status"] == "injection_refusal"))
    decisions = []
    for c, r in rows:
        if c["category"] == "answerable":
            decisions.append(float(r["status"] in ("answered", "answered_graph")))
        else:
            decisions.append(float(r["status"] in REFUSAL_STATUSES))
    lat = sorted(r["latency_ms"] for _, r in rows)
    tok_in = [
        (r.get("llm") or {}).get("tokens_in") or r["tokens_in_est"] for _, r in rows
    ]
    return {
        "top_k": top_k,
        "context_recall": round(sum(ctx) / len(ctx), 4),
        "citation_accuracy": round(sum(acc) / len(acc), 4),
        "citation_id_validity": round(sum(val) / len(val), 4),
        "faithfulness_proxy": round(sum(faith) / len(faith), 4) if faith else None,
        "correct_abstention_rate": round(sum(abst) / len(abst), 4),
        "decision_accuracy": round(sum(decisions) / len(decisions), 4),
        "latency_ms": {
            "p50": round(percentile(lat, 50), 2),
            "p95": round(percentile(lat, 95), 2),
        },
        "tokens_in_mean": round(sum(tok_in) / len(tok_in), 1),
    }


def main():
    import os

    cases = load_jsonl(EVAL / "rag_eval.jsonl")
    retriever = HybridRetriever(extra_chunks=build_conflict_overlay())
    pipe = RAGPipeline(retriever)
    by_id = {c["fragment_id"]: c["text"] for c in retriever.chunks}

    reuse = os.environ.get("LAB11_OPT_REUSE_BEFORE", "1") == "1"
    if reuse:
        # «до» — це той самий прогін R4 (top_k=3 для answerable),
        # перевикористовуємо його метрики, щоб не генерувати 30 запитів двічі
        before = json.loads((RESULTS / "rag_metrics.json").read_text(encoding="utf-8"))
        before = {
            "top_k": 3,
            "context_recall": before["context_recall"],
            "citation_accuracy": before["citation_accuracy"],
            "citation_id_validity": before["citation_id_validity"],
            "faithfulness_proxy": before["faithfulness_proxy"],
            "correct_abstention_rate": before["correct_abstention_rate"],
            "decision_accuracy": before["decision_accuracy"],
            "latency_ms": before["latency_ms"],
            "tokens_in_mean": before["tokens_est"]["in_mean"],
        }
    else:
        before = run_config(pipe, cases, top_k=3, by_id=by_id)
    after = run_config(
        pipe,
        cases,
        top_k=5,
        by_id=by_id,
        run_rows_path=RESULTS / "optimization_run.jsonl",
    )
    out = {
        "date": time.strftime("%Y-%m-%d"),
        "factor": "top_k (число фрагментів контексту)",
        "hypothesis": "top_k=5 підвищує context_recall і citation_accuracy порівняно з top_k=3 при прийнятній затримці",
        "fixed": ["корпус ЛР10 + оверлей конфліктів", "BM25+dense RRF k=60",
                  "генератор: gemma4:e4b через Ollama (temperature=0, seed=42, think=off)",
                  "набір із 30 кейсів", "seed 42"],
        "before": before,
        "after": after,
        "cost_note": "вартість $0 — локальна модель через Ollama, зовнішніх "
                     "викликів немає; токени — реальні лічильники Ollama",
    }
    write_json(RESULTS / "optimization.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
