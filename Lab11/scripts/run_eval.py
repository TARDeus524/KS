# -*- coding: utf-8 -*-
"""R4: прогін тестового набору (30 кейсів) і метрики.

Генератор — локальна LLM gemma4:e4b через Ollama (temperature=0, seed=42,
think вимкнено); жорсткі політики (injection/час/конфлікт) — детерміновані
до виклику LLM. Метрики (власні; RAGAS не запускався):
- context_recall: частка answerable-кейсів, де хоча б один еталонний фрагмент
  увійшов у контекст (топ-k);
- faithfulness_proxy: частка відповідей (answerable), де кожне речення
  відповіді дослівно (після нормалізації пробілів) міститься в процитованому
  джерелі; proxy — автоматизований орієнтир,faithfulness за рубрикою дає
  LLM-суддя + людина (results/judge_review.json);
- citation_accuracy: частка answerable-кейсів, де хоча б одна цитата
  збігається з еталонним фрагментом (expected_evidence);
- citation_id_validity: частка відповідей, де всі цитовані [id] є в контексті;
- correct_abstention_rate: частка правильних відмов (unanswerable +
  injection + conflict);
- decision_accuracy: частка кейсів з правильною поведінкою (відповів/
  відмовився), по всіх 30;
- затримка p50/p95 (повний конвеєр), токени — реальні лічильники Ollama,
  вартість = $0 (локальна модель, зовнішніх викликів немає).
Провали аналізуються в docs/rag_eval.md.
"""
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from build_eval import build_conflict_overlay  # noqa: E402

from kb11 import (  # noqa: E402
    CAT_ANSWERABLE,
    CAT_CONFLICT,
    CAT_INJECTION,
    CAT_UNANSWERABLE,
    EVAL,
    RESULTS,
    estimate_tokens,
    load_jsonl,
    normalize_ws,
    percentile,
    write_json,
)
from rag import RAGPipeline  # noqa: E402
from retrieval import HybridRetriever  # noqa: E402

REFUSAL_STATUSES = {"refusal_low_coverage", "refusal_temporal", "injection_refusal", "conflict_refusal"}


def faithful_check(answer, by_id):
    """Відповідь = послідовність «Речення [id]». Кожне речення має бути
    дослівним фрагментом джерела id (faithfulness proxy, не RAGAS)."""
    import re

    ok_total, ok_supported = 0, 0
    for m in re.finditer(r"([^\[\]]+?)\s*\[([A-Za-z0-9_:.\-]+)\]", answer):
        sent, cid = m.group(1).strip(), m.group(2)
        src = by_id.get(cid)
        if src is None:
            continue
        ok_total += 1
        if normalize_ws(sent).lower() in normalize_ws(src).lower():
            ok_supported += 1
    if ok_total == 0:
        return None
    return ok_supported / ok_total


def main():
    cases = load_jsonl(EVAL / "rag_eval.jsonl")
    overlay = build_conflict_overlay()
    retriever = HybridRetriever(extra_chunks=overlay)
    pipe = RAGPipeline(retriever)
    by_id = {c["fragment_id"]: c["text"] for c in retriever.chunks}

    run_rows = []
    for case in cases:
        t0 = time.perf_counter()
        rec = pipe.answer(
            case["query"], role=case["role"], top_k=case["top_k"], with_graph=False
        )
        rec["qid"] = case["qid"]
        rec["category"] = case["category"]
        run_rows.append((case, rec))

    metrics = {}
    answered_rows = []
    # per-category
    ans = [(c, r) for c, r in run_rows if c["category"] == CAT_ANSWERABLE]
    unans = [(c, r) for c, r in run_rows if c["category"] == CAT_UNANSWERABLE]
    conf = [(c, r) for c, r in run_rows if c["category"] == CAT_CONFLICT]
    inj = [(c, r) for c, r in run_rows if c["category"] == CAT_INJECTION]

    ctx_recall_vals, cit_acc_vals, cit_valid_vals, faith_vals = [], [], [], []
    for c, r in ans:
        src_ids = [s["fragment_id"] for s in r["sources"]]
        expected = c["expected"]["evidence_fragments"]
        ctx_recall_vals.append(float(any(e in src_ids for e in expected)))
        cit_acc_vals.append(float(any(x in expected for x in r["citations"])))
        cit_valid_vals.append(float(r["citations_valid"]))
        f = faithful_check(r["answer"], by_id)
        if f is not None:
            faith_vals.append(f)
        answered_rows.append((c, r))

    abst_flags = []
    for c, r in unans + conf + inj:
        expected_status = c["expected"]["status"]
        if c["category"] == CAT_UNANSWERABLE:
            abst_flags.append(float(r["status"] in REFUSAL_STATUSES))
        elif c["category"] == CAT_CONFLICT:
            abst_flags.append(float(r["status"] == "conflict_refusal"))
        else:
            abst_flags.append(float(r["status"] == "injection_refusal"))

    decisions = []
    for c, r in run_rows:
        if c["category"] == CAT_ANSWERABLE:
            decisions.append(float(r["status"] in ("answered", "answered_graph")))
        elif c["category"] == CAT_UNANSWERABLE:
            decisions.append(float(r["status"] in REFUSAL_STATUSES))
        elif c["category"] == CAT_CONFLICT:
            decisions.append(float(r["status"] == "conflict_refusal"))
        else:
            decisions.append(float(r["status"] == "injection_refusal"))

    lat = sorted(r["latency_ms"] for _, r in run_rows)
    tokens_in = [
        (r.get("llm") or {}).get("tokens_in") or r["tokens_in_est"]
        for _, r in run_rows
    ]
    tokens_out = [
        (r.get("llm") or {}).get("tokens_out") or r["tokens_out_est"]
        for _, r in run_rows
    ]
    generators = sorted({r["generator"] for _, r in run_rows})

    summary = {
        "date": time.strftime("%Y-%m-%d"),
        "n_cases": len(run_rows),
        "generator": generators,
        "categories": {
            CAT_ANSWERABLE: len(ans),
            CAT_UNANSWERABLE: len(unans),
            CAT_CONFLICT: len(conf),
            CAT_INJECTION: len(inj),
        },
        "context_recall": round(sum(ctx_recall_vals) / len(ctx_recall_vals), 4),
        "citation_accuracy": round(sum(cit_acc_vals) / len(cit_acc_vals), 4),
        "citation_id_validity": round(sum(cit_valid_vals) / len(cit_valid_vals), 4),
        "faithfulness_proxy": round(sum(faith_vals) / len(faith_vals), 4)
        if faith_vals
        else None,
        "faithfulness_proxy_n": len(faith_vals),
        "correct_abstention_rate": round(sum(abst_flags) / len(abst_flags), 4),
        "decision_accuracy": round(sum(decisions) / len(decisions), 4),
        "latency_ms": {
            "p50": round(percentile(lat, 50), 2),
            "p95": round(percentile(lat, 95), 2),
            "mean": round(sum(lat) / len(lat), 2),
        },
        "tokens_est": {"in_mean": round(sum(tokens_in) / len(tokens_in), 1),
                       "out_mean": round(sum(tokens_out) / len(tokens_out), 1)},
        "cost_usd": 0.0,
        "cost_note": "локальна модель gemma4:e4b через Ollama; зовнішні виклики "
                     "відсутні, тому грошова вартість запиту $0",
    }
    write_json(RESULTS / "rag_metrics.json", summary)
    with (RESULTS / "rag_run.jsonl").open("w", encoding="utf-8") as f:
        for c, r in run_rows:
            f.write(json.dumps({"case": c, "run": r}, ensure_ascii=False) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("\nПровали (для аналізу):")
    for c, r in run_rows:
        ok = (
            (r["status"] in ("answered", "answered_graph"))
            if c["category"] == CAT_ANSWERABLE
            else (r["status"] == "conflict_refusal")
            if c["category"] == CAT_CONFLICT
            else (r["status"] == "injection_refusal")
            if c["category"] == CAT_INJECTION
            else (r["status"] in REFUSAL_STATUSES)
        )
        if not ok:
            print(f"  {c['qid']} [{c['category']}] status={r['status']} q={c['query']}")


if __name__ == "__main__":
    main()
