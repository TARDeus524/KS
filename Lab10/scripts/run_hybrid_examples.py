# -*- coding: utf-8 -*-
"""R4 ЛР10: гібридний пошук, RRF k=60, cross-encoder rerank, prefilter.

Порівнює 4 конфігурації на 20 gold-запитах (seed 42):
  bm25@5, dense@5, hybrid@5 (RRF), hybrid@5 + rerank (30 -> 5).
Далі:
  - 3 приклади-перемоги (де гібрид/rerank кращий за одиночні легі);
  - 1 приклад-поразка (де RRF менш влучний);
  - демонстрація prefilter за метаданими (sensitivity/type).

Вихід: results/hybrid_examples.json, results/hybrid_examples.md,
        figures/hybrid_cmp.png
"""
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import kb10
import chunking
from hybrid import HybridSearch

SAMPLE = 20
SEED = 42
TOP_K = 5

# Перевірочні pack-приклади prefilter: (qid, фільтр, очікуваний doc/стан)
PREFILTER_EXAMPLES = [
    {
        "qid": "KW16",
        "filter": {"type": ["standard"]},
        "label": "GTFS arrival_time: шукаємо тільки в стандарті (type=standard)",
    },
    {
        "qid": "MS02",
        "filter": {"sensitivity": ["internal"]},
        "label": "38 відношень: без internal не знайдеться, з фільтром — знайдеться",
    },
]


def main():
    from sentence_transformers import CrossEncoder, SentenceTransformer

    model = SentenceTransformer("intfloat/multilingual-e5-small")
    chunks = chunking.build_chunks(kb10.HEADERS)
    docmeta = {d["doc_id"]: d for d in json.load((kb10.DATA / "corpus_docs.json").open(encoding="utf-8"))}
    for c in chunks:
        d = docmeta.get(c["doc_id"], {})
        c["type"] = d.get("type", "?")
        c["sensitivity"] = d.get("sensitivity", "?")
    hs = HybridSearch(chunks, model)

    gold = [
        json.loads(l)
        for l in (kb10.EVAL / "gold.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    answerable = sorted([q for q in gold if q["relevant_fragments"]], key=lambda r: r["qid"])
    rng = random.Random(SEED)
    queries = rng.sample(answerable, min(SAMPLE, len(answerable)))
    print("Запити (20):", [q["qid"] for q in queries])

    def flags_for(q):
        anchors = [kb10.normalize_whitespace(a) for a in q["anchors"]]
        return [
            any(a in kb10.normalize_whitespace(c["text"]) for a in anchors)
            for c in chunks
        ]

    reranker = CrossEncoder("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")

    rows = []
    hits = {"bm25": 0, "dense": 0, "hybrid": 0, "hybrid_rerank": 0}
    t_rrf, t_re = 0.0, 0.0
    for q in queries:
        flags = flags_for(q)

        def post(ids):
            return ids, any(flags[i] for i in ids), kb10.first_relevant_rank(
                [flags[i] for i in ids]
            )

        bm = post(hs.bm25_rank(q["query"], list(range(len(chunks))), top_n=TOP_K))
        de = post(hs.dense_rank(q["query"], list(range(len(chunks))), top_n=TOP_K))
        t0 = time.time()
        hy_ids, _ = hs.search(q["query"], top_k=TOP_K)
        t_rrf += time.time() - t0
        hy = post(hy_ids)
        t0 = time.time()
        rr_ids, stage = hs.search(q["query"], top_k=TOP_K, reranker=reranker)
        assert stage == "rerank"
        t_re += time.time() - t0
        rr = post(rr_ids)
        for name, (_, hit, _) in zip(("bm25", "dense", "hybrid", "hybrid_rerank"), (bm, de, hy, rr)):
            hits[name] += hit
        rows.append(
            {
                "qid": q["qid"],
                "query": q["query"],
                "bm25_hit": bm[1], "bm25_rank": bm[2],
                "dense_hit": de[1], "dense_rank": de[2],
                "hybrid_hit": hy[1], "hybrid_rank": hy[2],
                "rerank_hit": rr[1], "rerank_rank": rr[2],
            }
        )
        print(
            q["qid"], "bm25", bm[1], "dense", de[1],
            "hybrid", hy[1], "rerank", rr[1], flush=True,
        )
    n = len(rows)
    summary = {
        "n_queries": n,
        "seed": SEED,
        "rrf_k": 60,
        "candidates_pre_rerank": 30,
        "reranker": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        "hits_at_5": {k: v for k, v in hits.items()},
        "hit_rates": {k: round(v / n, 4) for k, v in hits.items()},
        "avg_rrf_ms": round(t_rrf * 1000 / n, 2),
        "avg_rerank_ms": round(t_re * 1000 / n, 2),
        "per_query": rows,
    }
    print("hits@5:", summary["hits_at_5"])

    # 3 перемоги гібриду (RRF) проти одиночних легів: hybrid влучив, а bm25 і dense
    # разом не покрили запит
    pool = [r for r in rows if r["hybrid_hit"] and not (r["bm25_hit"] and r["dense_hit"])]
    wins = pool[:3]
    assert len(wins) >= 3, f"перемог гібриду лише {len(wins)}"
    # поразка: одиночна легі влучила, а rerank втратив hit
    loss = next(
        (
            dict(r)
            for r in rows
            if (r["bm25_hit"] or r["dense_hit"]) and not r["rerank_hit"]
        ),
        None,
    )
    assert loss is not None, "немає прикладу поразки rerank"

    prefilter = []
    for ex in PREFILTER_EXAMPLES:
        q = next(q for q in gold if q["qid"] == ex["qid"])
        anchors = [kb10.normalize_whitespace(a) for a in q["anchors"]]
        flags = [
            any(a in kb10.normalize_whitespace(c["text"]) for a in anchors)
            for c in chunks
        ]
        no_ids, _ = hs.search(q["query"], top_k=TOP_K)
        no_res = [chunks[i] for i in no_ids]
        fl_ids, _ = hs.search(q["query"], top_k=TOP_K, meta_filter=ex["filter"])
        fl_res = [chunks[i] for i in fl_ids]
        sens_hot = {c.get("sensitivity") for c in fl_res}
        types_hot = {c.get("type", "?") for c in fl_res}
        filt_hit = any(flags[i] for i in fl_ids)
        prefilter.append(
            {
                "qid": ex["qid"],
                "label": ex["label"],
                "filter": ex["filter"],
                "no_filter_doc_types": sorted({c.get("type", "?") for c in no_res}),
                "with_filter_doc_types": sorted(types_hot),
                "with_filter_sensitivity": sorted(sens_hot),
                "with_filter_hit@5": filt_hit,
                "first_with_filter_rank": kb10.first_relevant_rank(
                    [flags[i] for i in fl_ids]
                ),
            }
        )

    summary["wins"] = [
        {
            "qid": w["qid"],
            "query": w["query"],
            "bm25_hit": w["bm25_hit"], "dense_hit": w["dense_hit"],
            "hybrid_hit": w["hybrid_hit"], "rerank_hit": w["rerank_hit"],
            "rerank_rank": w["rerank_rank"],
        }
        for w in wins
    ]
    summary["loss"] = loss
    summary["prefilter_examples"] = prefilter

    (kb10.RESULTS / "hybrid_examples.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md = [
        "# Гібридний пошук: BM25 + dense + RRF + rerank (запитів: " + str(n) + ", seed " + str(SEED) + ")",
        "",
        "| hit@5 | влучань | частка |",
        "|---|---|---|",
    ]
    for k, v in hits.items():
        md.append(f"| {k} | {v}/{n} | {v/n:.2f} |")
    md += [
        "",
        f"Середній час RRF: {summary['avg_rrf_ms']} мс; rerank (топ-30): {summary['avg_rerank_ms']} мс.",
        "",
        "## Перемоги гібриду",
        "",
        "| qid | запит | bm25 | dense | hybrid | rerank | ранг rerank |",
        "|---|---|---|---|---|---|---|",
    ]
    for w in summary["wins"]:
        md.append(
            f"| {w['qid']} | {kb10.normalize_whitespace(w['query'])[:70]} "
            f"| {w['bm25_hit']} | {w['dense_hit']} | {w['hybrid_hit']} | {w['rerank_hit']} | {w['rerank_rank'] or '-'} |"
        )
    if loss:
        md += [
            "",
            "## Поразка гібриду",
            "",
            f"- `{loss['qid']}` — запит: «{kb10.normalize_whitespace(loss['query'])}» "
            f"(bm25_hit={loss['bm25_hit']}, dense_hit={loss['dense_hit']}, "
            f"rerank_hit={loss['rerank_hit']}).",
        ]
    md += ["", "## Prefilter за метаданими", ""]
    for p in prefilter:
        md.append(
            f"- `{p['qid']}` {p['label']}: без фільтра типи топ-5: "
            f"{p['no_filter_doc_types']}; з фільтром типи: {p['with_filter_doc_types']}, "
            f"sensitivity: {p['with_filter_sensitivity']}; hit@5: {p['with_filter_hit@5']}."
        )
    (kb10.RESULTS / "hybrid_examples.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 4.2))
    names = list(hits.keys())
    vals = [hits[k] / n for k in names]
    bars = ax.bar(names, vals, color="#3366cc")
    ax.set_ylim(0, 1)
    ax.set_title("Гібридний пошук: hit@5 по 20 запитах")
    ax.bar_label(bars, fmt="%.2f")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    kb10.FIGURES.mkdir(exist_ok=True)
    fig.savefig(kb10.FIGURES / "hybrid_cmp.png", dpi=150)
    print("OK -> results/hybrid_examples.json, hybrid_examples.md, figures/hybrid_cmp.png")


if __name__ == "__main__":
    main()
