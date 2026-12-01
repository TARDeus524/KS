# -*- coding: utf-8 -*-
"""Порівняння трьох стратегій чанкінгу ЛР10 (R2).

Однакова система пошуку (BM25, rank_bm25) на трьох наборах чанків;
10 золотих запитів (seed 42: 5 keyword, 3 paraphrase, 2 multi_step).
Метрики: recall@5, середній об'єм контексту (символів) у топ-5,
кількість чанків, середня довжина чанка. Довідка ж gold фіксована.

Вхід:  src/chunking.py, eval/gold.jsonl, data/raw (модель e5 hierarchical).
Вихід: results/chunking_cmp.json, results/chunking_cmp.md, figures/chunking_cmp.png
"""
import json
import random
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import kb10
import chunking
from rank_bm25 import BM25Okapi

MODEL_NAME = "intfloat/multilingual-e5-small"
N_QUERIES = 10
SEED = 42
TOP_K = 5
STRATEGY_SAMPLE = {"keyword": 5, "paraphrase": 3, "multi_step": 2}

TOK_RE = re.compile(r"[0-9a-zа-яіїєґ]+")


def tokenize(text):
    return TOK_RE.findall(text.lower())


def relevance_flags(chunks, query):
    """Прапорець релевантності чанка: містить дослівний якір запиту."""
    anchors = [kb10.normalize_whitespace(a) for a in query.get("anchors", [])]
    if not anchors:
        return [False] * len(chunks)
    return [any(a in kb10.normalize_whitespace(c["text"]) for a in anchors) for c in chunks]


def pick_queries(gold):
    rng = random.Random(SEED)
    by_type = defaultdict(list)
    for r in gold:
        by_type[r["type"]].append(r)
    picked = []
    for t, n in STRATEGY_SAMPLE.items():
        items = sorted(by_type[t], key=lambda r: r["qid"])
        picked.extend(rng.sample(items, n))
    return picked


def bm25_search(chunks, query, top_k=TOP_K):
    corpus = [tokenize(c["text"]) for c in chunks]
    bm25 = BM25Okapi(corpus)
    scores = bm25.get_scores(tokenize(query))
    order = sorted(range(len(chunks)), key=lambda i: (-scores[i], i))
    return order[:top_k]


def evaluate(chunks, queries, strategy):
    hits, ctx_sizes, per_query = 0, [], []
    # індивідуально по кожному запиту:
    for q in queries:
        flags = relevance_flags(chunks, q)
        if not any(flags):
            raise RuntimeError(f"{q['qid']}: жоден чанк не містить якір — неочікувано")
        idxs = bm25_search(chunks, q["query"])
        top_flags = [flags[i] for i in idxs]
        hit = any(top_flags)
        hits += hit
        ctx = sum(len(chunks[i]["text"]) for i in idxs)
        ctx_sizes.append(ctx)
        n_rel = sum(flags)
        per_query.append(
            {
                "qid": q["qid"],
                "type": q["type"],
                "relevant_chunks": n_rel,
                "hit@5": hit,
                "first_rank": kb10.first_relevant_rank(top_flags),
                "context_chars": ctx,
            }
        )
    lens = sorted(len(c["text"]) for c in chunks)
    return {
        "strategy": strategy,
        "n_chunks": len(chunks),
        "avg_chunk_chars": round(sum(lens) / len(lens)),
        "median_chunk_chars": lens[len(lens) // 2],
        "recall_at_5": round(hits / len(queries), 4),
        "hits": hits,
        "n_queries": len(queries),
        "avg_context_chars": round(sum(ctx_sizes) / len(ctx_sizes)),
        "median_context_chars": sorted(ctx_sizes)[len(ctx_sizes) // 2],
        "per_query": per_query,
    }


def main():
    gold = [
        json.loads(l)
        for l in (kb10.EVAL / "gold.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    queries = pick_queries(gold)
    print("Запити:", [q["qid"] for q in queries])

    results, timings = [], {}
    for strat in (kb10.FIXED, kb10.HEADERS, kb10.HIERARCHICAL):
        t0 = time.time()
        if strat == kb10.HIERARCHICAL:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(MODEL_NAME)
            chunks = chunking.build_chunks(strat, model=model)
        else:
            chunks = chunking.build_chunks(strat)
        t_build = time.time() - t0
        t1 = time.time()
        res = evaluate(chunks, queries, strat)
        res["build_seconds"] = round(t_build, 1)
        timings[strat] = t_build
        print(f"{strat}: chunks={res['n_chunks']} recall@5={res['recall_at_5']:.2f} "
              f"ctx={res['avg_context_chars']} build={t_build:.1f}s")
        results.append(res)

    out = {
        "date": kb10.__file__ and str(Path(__file__).name),
        "model_embed": MODEL_NAME,
        "retriever": "BM25 (rank_bm25) — однаковий для всіх стратегій",
        "seed": SEED,
        "n_queries": N_QUERIES,
        "queries": [{"qid": q["qid"], "type": q["type"]} for q in queries],
        "top_k": TOP_K,
        "results": results,
    }
    (kb10.RESULTS / "chunking_cmp.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md = [
        "# Порівняння стратегій чанкінгу (запуск " + kb10.normalize_whitespace(time.strftime("%Y-%m-%d %H:%M")) + ")",
        "",
        "Retriever однаковий для всіх стратегій: BM25 (rank_bm25), топ-5.",
        f"Модель семантичного групування (hierarchical): `{MODEL_NAME}`; запити: "
        f"{', '.join(q['qid'] for q in queries)} (seed {SEED}).",
        "",
        "| Стратегія | чанків | ср. довж. чанка | recall@5 | ср. контекст, симв. | збірка, с |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        md.append(
            f"| {r['strategy']} | {r['n_chunks']} | {r['avg_chunk_chars']} | "
            f"{r['recall_at_5']:.2f} ({r['hits']}/{r['n_queries']}) | "
            f"{r['avg_context_chars']} | {r['build_seconds']} |"
        )
    best = max(results, key=lambda r: (r["recall_at_5"], -r["avg_context_chars"]))
    md += [
        "",
        f"**Найкраща**: `{best['strategy']}` — recall@5 {best['recall_at_5']:.2f} "
        f"при середньому контексті {best['avg_context_chars']} символів.",
        "",
        "## По-запитне hit@5",
        "",
        "| qid | тип | fixed | headers | hierarchical |",
        "|---|---|---|---|---|",
    ]
    for i, q in enumerate(queries):
        cells = [
            next(r for r in results if r["strategy"] == s)["per_query"][i]["hit@5"]
            for s in (kb10.FIXED, kb10.HEADERS, kb10.HIERARCHICAL)
        ]
        md.append(f"| {q['qid']} | {q['type']} | {int(cells[0])} | {int(cells[1])} | {int(cells[2])} |")
    (kb10.RESULTS / "chunking_cmp.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # Рисунок
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(14, 4.2))
    names = [r["strategy"] for r in results]
    for ax, key, title in zip(
        axes, ("recall_at_5", "avg_context_chars", "n_chunks"),
        ("recall@5", "сер. контекст топ-5, символів", "кількість чанків"),
    ):
        bars = ax.bar(names, [r[key] for r in results], color="#3366cc")
        ax.set_title(title)
        ax.bar_label(bars, fmt="%.2f" if key == "recall_at_5" else "%.0f")
        ax.grid(axis="y", alpha=0.3)
    fig.suptitle("Порівняння стратегій чанкінгу (10 запитів, BM25)")
    fig.tight_layout()
    kb10.FIGURES.mkdir(exist_ok=True)
    fig.savefig(kb10.FIGURES / "chunking_cmp.png", dpi=150)
    print("OK -> results/chunking_cmp.json, chunking_cmp.md, figures/chunking_cmp.png")


if __name__ == "__main__":
    main()
