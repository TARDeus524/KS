# -*- coding: utf-8 -*-
"""R5: повторний прогін RAG-набору ЛР11 на покращеному сховищі.

Порівнюються два конфігурації з однаковим генератором:
- baseline: корпус ЛР10 + конфліктний оверлей ЛР11;
- after: той самий корпус без дублікатів/табличного шуму + верифіковані
  картки знань із store_after.ttl (provenance + source_fragment_id).
Метрики: context recall, citation accuracy, citation ID validity,
faithfulness proxy, correct abstention, decision accuracy.

Запуск (потрібен venv ЛР10 із faiss/sentence-transformers):
  LAB11_LLM=extractive ../Lab10/.venv/bin/python scripts/run_rag_after.py --mode extractive
  LAB11_LLM=ollama    ../Lab10/.venv/bin/python scripts/run_rag_after.py --mode llm --after-only
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT.parent / "Lab11" / "src"))
sys.path.insert(0, str(ROOT.parent / "Lab11" / "scripts"))

from common import DATA, QUALITY, RESULTS, load_json, load_jsonl, write_json  # noqa: E402

from build_eval import build_conflict_overlay  # noqa: E402
from kb11 import (  # noqa: E402
    CAT_ANSWERABLE,
    CAT_CONFLICT,
    CAT_INJECTION,
    CAT_UNANSWERABLE,
    EVAL,
    percentile,
)
from rag import RAGPipeline  # noqa: E402
from retrieval import HybridRetriever  # noqa: E402

REFUSALS = {"refusal_low_coverage", "refusal_temporal", "injection_refusal", "conflict_refusal"}


class QualityRetriever(HybridRetriever):
    def __init__(self, cards, drop_fids, overlay=None, **kwargs):
        super().__init__(extra_chunks=(overlay or []) + cards, **kwargs)
        self.drop_fids = set(drop_fids)
        self.card_source = {
            c["fragment_id"]: c.get("source_fragment_id", "") for c in cards
        }

    def allowed(self, sens_allowed):
        return [
            i
            for i, c in enumerate(self.chunks)
            if c.get("sensitivity", "public") in sens_allowed
            and c["fragment_id"] not in self.drop_fids
        ]


def faithful_check(answer, by_id):
    ok_total, ok_supported = 0, 0
    for m in re.finditer(r"([^\[\]]+?)\s*\[([A-Za-z0-9_:.\-]+)\]", answer):
        sent, cid = m.group(1).strip(), m.group(2)
        src = by_id.get(cid)
        if src is None:
            continue
        ok_total += 1
        if re.sub(r"\s+", " ", sent).lower() in re.sub(r"\s+", " ", src).lower():
            ok_supported += 1
    return ok_supported / ok_total if ok_total else None


def run(pipe, cases, card_source, label, log_path):
    rows = []
    for k, case in enumerate(cases, 1):
        t0 = time.perf_counter()
        rec = pipe.answer(case["query"], role=case["role"], top_k=case["top_k"],
                          with_graph=False)
        rec["qid"] = case["qid"]
        rec["category"] = case["category"]
        rec["latency_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        rows.append((case, rec))
        print(f"[{label}] {k}/{len(cases)} {case['qid']} {rec['status']} "
              f"{rec['latency_ms']:.0f} ms", flush=True)
    with Path(log_path).open("w", encoding="utf-8") as f:
        for c, r in rows:
            f.write(json.dumps({"case": c, "run": r}, ensure_ascii=False) + "\n")
    return rows


def metrics(rows, card_source):
    ans = [(c, r) for c, r in rows if c["category"] == CAT_ANSWERABLE]
    unans = [(c, r) for c, r in rows if c["category"] == CAT_UNANSWERABLE]
    conf = [(c, r) for c, r in rows if c["category"] == CAT_CONFLICT]
    inj = [(c, r) for c, r in rows if c["category"] == CAT_INJECTION]
    ctx, cit, cit_valid, faith = [], [], [], []
    for c, r in ans:
        src_ids = set()
        for s in r["sources"]:
            src_ids.add(s["fragment_id"])
            mapped = card_source.get(s["fragment_id"])
            if mapped:
                src_ids.add(mapped)
        expected = c["expected"]["evidence_fragments"]
        ctx.append(float(any(e in src_ids for e in expected)))
        cited_ok = any(
            x in expected or card_source.get(x) in expected for x in r["citations"]
        )
        cit.append(float(cited_ok))
        cit_valid.append(float(r["citations_valid"]))
        # by_id: джерела + картки
        f = faithful_check(r["answer"], r.get("_by_id", {}))
        if f is not None:
            faith.append(f)
    abst = []
    for c, r in unans + conf + inj:
        if c["category"] == CAT_UNANSWERABLE:
            abst.append(float(r["status"] in REFUSALS))
        elif c["category"] == CAT_CONFLICT:
            abst.append(float(r["status"] == "conflict_refusal"))
        else:
            abst.append(float(r["status"] == "injection_refusal"))
    decisions = []
    for c, r in rows:
        if c["category"] == CAT_ANSWERABLE:
            decisions.append(float(r["status"] in ("answered", "answered_graph")))
        elif c["category"] == CAT_UNANSWERABLE:
            decisions.append(float(r["status"] in REFUSALS))
        elif c["category"] == CAT_CONFLICT:
            decisions.append(float(r["status"] == "conflict_refusal"))
        else:
            decisions.append(float(r["status"] == "injection_refusal"))
    lat = sorted(r["latency_ms"] for _, r in rows)
    return {
        "n_cases": len(rows),
        "context_recall": round(sum(ctx) / len(ctx), 4) if ctx else 0,
        "citation_accuracy": round(sum(cit) / len(cit), 4) if cit else 0,
        "citation_id_validity": round(sum(cit_valid) / len(cit_valid), 4) if cit_valid else 0,
        "faithfulness_proxy": round(sum(faith) / len(faith), 4) if faith else None,
        "faithfulness_proxy_n": len(faith),
        "correct_abstention_rate": round(sum(abst) / len(abst), 4) if abst else 0,
        "decision_accuracy": round(sum(decisions) / len(decisions), 4),
        "latency_ms": {"p50": round(percentile(lat, 50), 2),
                       "p95": round(percentile(lat, 95), 2),
                       "mean": round(sum(lat) / len(lat), 2)},
        "generators": sorted({r["generator"] for _, r in rows}),
    }


def attach_by_id(rows, by_id):
    for _c, r in rows:
        r["_by_id"] = by_id


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default=os.environ.get("LAB11_LLM", "extractive"))
    ap.add_argument("--after-only", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    os.environ["LAB11_LLM"] = args.mode

    cases = load_jsonl(EVAL / "rag_eval.jsonl")
    if args.limit:
        cases = cases[: args.limit]
    overlay = build_conflict_overlay()
    cards_all = load_json(DATA / "rag_cards_after.json")
    # у retrieval беремо лише картки з provenance-мапінгом на фрагмент корпусу
    cards = [c for c in cards_all if c.get("source_fragment_id")]
    drop = load_json(DATA / "rag_drop_ids.json")["drop_fragment_ids"]

    t0 = time.perf_counter()
    base = HybridRetriever(extra_chunks=overlay)
    base_by_id = {c["fragment_id"]: c["text"] for c in base.chunks}
    base_rows = []
    if not args.after_only:
        base_rows = run(RAGPipeline(base), cases, {}, "baseline", RESULTS / "rag_controlled_baseline.jsonl")
        attach_by_id(base_rows, base_by_id)
        base_m = metrics(base_rows, {})

    # after: модель переюзуємо з baseline, щоб не завантажувати e5 двічі
    model = getattr(base, "_model", None)
    after = QualityRetriever(cards, drop, overlay=overlay, model=model)
    after_by_id = {c["fragment_id"]: c["text"] for c in after.chunks}
    after_rows = run(RAGPipeline(after), cases, after.card_source, "after", RESULTS / "rag_after_run.jsonl")
    attach_by_id(after_rows, after_by_id)
    after_m = metrics(after_rows, after.card_source)

    out = {
        "date": "2026-11-30",
        "mode": args.mode,
        "elapsed_s": round(time.perf_counter() - t0, 1),
        "baseline": base_m if not args.after_only else None,
        "after": after_m,
        "cards": {"total": len(cards), "all": len(cards_all),
                  "drop_corpus_chunks": len(drop)},
        "note": "Baseline і after використовують однаковий генератор; різниця — "
                "якість контексту (dedup, verified-картки, прибраний табличний шум).",
    }
    write_json(RESULTS / f"rag_compare_{args.mode}.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
