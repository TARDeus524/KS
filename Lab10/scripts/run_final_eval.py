# -*- coding: utf-8 -*-
"""R5 ЛР10: фінальна оцінка ≥4 конфігурацій на усьому gold set (48 запитів).

Конфігурації:
  C1 bm25          — токен-пошуку див. rank_bm25;
  C2 dense         — e5-small + FAISS (точний косинус по збереженим векторам);
  C3 hybrid        — BM25 + dense, RRF k=60;
  C4 hybrid+rerank — C3, потім cross-encoder (30 -> 10).

Метрики по 41 релевантному запиту: recall@5, recall@10, MRR@10, nDCG@10.
7 unanswerable запитів не оцінюються за релевантність (немає еталонів),
лише реєструються. Додатково: для kappa береться вибірка з
results/gold_stats.json (10 запитів: 4 keyword, 3 paraphrase, 3 multi_step,
seed 42; джерело істини — scripts/build_gold.py) і зберігаються топ-10 списків
hybrid -> eval/kappa_top10.json.

Вихід: results/final_eval.json, results/final_eval.md, figures/final_eval.png,
        eval/kappa_top10.json
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np

import kb10
import chunking
from hybrid import HybridSearch

TOP_K = 10
RERANKER_NAME = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"


def metrics(top_flags, k=TOP_K):
    r5 = 1.0 if any(top_flags[:5]) else 0.0
    r10 = 1.0 if any(top_flags[:k]) else 0.0
    rr = 1.0 / kb10.first_relevant_rank(top_flags) if kb10.first_relevant_rank(top_flags) else 0.0
    ndcg = kb10.ndcg_at_k(top_flags, k)
    return r5, r10, rr, ndcg


def enrich(chunks):
    docmeta = {d["doc_id"]: d for d in json.load((kb10.DATA / "corpus_docs.json").open(encoding="utf-8"))}
    for c in chunks:
        d = docmeta.get(c["doc_id"], {})
        c["type"] = d.get("type", "?")
        c["sensitivity"] = d.get("sensitivity", "?")
    return chunks


def main():
    from sentence_transformers import CrossEncoder, SentenceTransformer

    model = SentenceTransformer("intfloat/multilingual-e5-small")
    chunks = enrich(chunking.build_chunks(kb10.HEADERS))
    hs = HybridSearch(chunks, model)
    reranker = CrossEncoder(RERANKER_NAME)

    gold = [
        json.loads(l)
        for l in (kb10.EVAL / "gold.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    answerable = [q for q in gold if q["relevant_fragments"]]
    unanswerable = [q for q in gold if not q["relevant_fragments"]]

    def top_ids(q, cfg):
        if cfg == "bm25":
            return hs.bm25_rank(q["query"], list(range(len(chunks))), top_n=TOP_K)
        if cfg == "dense":
            return hs.dense_rank(q["query"], list(range(len(chunks))), top_n=TOP_K)
        if cfg == "hybrid":
            return hs.rrf_candidates(q["query"], candidates=TOP_K)
        if cfg == "hybrid_rerank":
            pool = hs.rrf_candidates(q["query"], candidates=30)
            pairs = [(q["query"], chunks[i]["text"][:1000]) for i in pool]
            ce = reranker.predict(pairs, show_progress_bar=False)
            order = sorted(range(len(pool)), key=lambda j: (-float(ce[j]), pool[j]))
            return [pool[j] for j in order[:TOP_K]]
        raise ValueError(cfg)

    def flags_for(q):
        anchors = [kb10.normalize_whitespace(a) for a in q["anchors"]]
        return [
            any(a in kb10.normalize_whitespace(c["text"]) for a in anchors)
            for c in chunks
        ]

    results = {cfg: {"sum": [0.0, 0.0, 0.0, 0.0], "lat_ms": 0.0, "rows": []} for cfg in
               ("bm25", "dense", "hybrid", "hybrid_rerank")}
    for q in answerable:
        flags = flags_for(q)
        for cfg in results:
            t0 = time.time()
            ids = top_ids(q, cfg)
            dt = (time.time() - t0) * 1000.0
            tf = [flags[i] for i in ids]
            r5, r10, rr, nd = metrics(tf)
            acc = results[cfg]["sum"]
            acc[0] += r5; acc[1] += r10; acc[2] += rr; acc[3] += nd
            results[cfg]["lat_ms"] += dt
            results[cfg]["rows"].append(
                {"qid": q["qid"], "recall@5": r5, "recall@10": r10,
                 "RR@10": round(rr, 4), "nDCG@10": round(nd, 4)}
            )
    n = len(answerable)
    out_configs = {}
    for cfg, v in results.items():
        s = v["sum"]
        out_configs[cfg] = {
            "recall_at_5": round(s[0] / n, 4),
            "recall_at_10": round(s[1] / n, 4),
            "mrr_at_10": round(s[2] / n, 4),
            "ndcg_at_10": round(s[3] / n, 4),
            "avg_latency_ms": round(v["lat_ms"] / n, 1),
        }
        print(cfg, out_configs[cfg])

    # unanswerable: не оцінюємо релевантність, зберігаємо факт прогону
    out_un = [q["qid"] for q in unanswerable]

    # kappa вибірка: спільне джерело істини — results/gold_stats.json
    gold_stats = json.loads((kb10.RESULTS / "gold_stats.json").read_text(encoding="utf-8"))
    kappa_ids = sorted(gold_stats["kappa_subset"])
    gold_by_qid = {q["qid"]: q for q in answerable}
    missing = [q for q in kappa_ids if q not in gold_by_qid]
    if missing:
        raise SystemExit(f"kappa-запити відсутні серед answerable: {missing}")
    kappa_rows = []
    for qid in kappa_ids:
        q = gold_by_qid[qid]
        ids = hs.rrf_candidates(q["query"], candidates=TOP_K)
        kappa_rows.append(
            {
                "qid": q["qid"],
                "query": q["query"],
                "type": q["type"],
                "top10_ids": [chunks[i]["chunk_id"] for i in ids],
            }
        )
    (kb10.EVAL / "kappa_top10.json").write_text(
        json.dumps(kappa_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    out = {
        "date": time.strftime("%Y-%m-%d %H:%M"),
        "chunking": "headers",
        "embedding": "intfloat/multilingual-e5-small",
        "reranker": RERANKER_NAME,
        "n_queries_total": len(gold),
        "n_answerable": n,
        "n_unanswerable": len(unanswerable),
        "unanswerable_qids": out_un,
        "configs": out_configs,
        "kappa_subset": [r["qid"] for r in kappa_rows],
        "kappa_retrieval": "hybrid (RRF k=60), топ-10",
        "per_query": {cfg: results[cfg]["rows"] for cfg in results},
    }
    (kb10.RESULTS / "final_eval.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md = [
        "# Фінальна оцінка конфігурацій ЛР10",
        "",
        f"Запитів: 48 (41 з еталонами, 7 unanswerable). RRF k=60, rerank 30->10, reranker `{RERANKER_NAME}`.",
        "",
        "| Конфігурація | recall@5 | recall@10 | MRR@10 | nDCG@10 | latency, мс/запит |",
        "|---|---|---|---|---|---|",
    ]
    for cfg, c in out_configs.items():
        md.append(
            f"| {cfg} | {c['recall_at_5']:.2f} | {c['recall_at_10']:.2f} | "
            f"{c['mrr_at_10']:.3f} | {c['ndcg_at_10']:.3f} | {c['avg_latency_ms']} |"
        )
    md += [
        "",
        f"Unanswerable запити (не оцінюються, програні всіма конфігураціями): {', '.join(out_un)}.",
        f"Kappa-вибірка ({len(kappa_rows)}): {', '.join(r['qid'] for r in kappa_rows)}.",
    ]
    (kb10.RESULTS / "final_eval.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 4.5))
    names = list(out_configs)
    mets = ("recall_at_5", "recall_at_10", "mrr_at_10", "ndcg_at_10")
    width = 0.2
    x = np.arange(len(names))
    for i, m in enumerate(mets):
        vals = [out_configs[nm][m] for nm in names]
        bars = ax.bar(x + i * width, vals, width, label=m)
    ax.set_xticks(x + 1.5 * width)
    ax.set_xticklabels(names)
    ax.set_ylim(0, 1.05)
    ax.legend(ncol=4, fontsize=8)
    ax.set_title("Фінальна оцінка (41 релевантний запит)")
    fig.tight_layout()
    kb10.FIGURES.mkdir(exist_ok=True)
    fig.savefig(kb10.FIGURES / "final_eval.png", dpi=150)

    # зручний текст для другого annotator
    lines = []
    for r in kappa_rows:
        lines.append(f"=== {r['qid']} ({r['type']}) | запит: {r['query']}")
        for pos, cid in enumerate(r["top10_ids"], 1):
            ch = next(c for c in chunks if c["chunk_id"] == cid)
            lines.append(f"[{pos}] {cid} | {ch['doc_title']}\n{kb10.normalize_whitespace(ch['text'])}")
        lines.append("")
    (Path("/tmp/opencode/kappa_source.txt").write_text("\n".join(lines), encoding="utf-8"))
    print("OK -> results/final_eval.json, final_eval.md, figures/final_eval.png, eval/kappa_top10.json")


if __name__ == "__main__":
    main()
