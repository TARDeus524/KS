# -*- coding: utf-8 -*-
"""R3 ЛР10: FAISS HNSW, дві моделі, latency, upsert/delete.

- чанки: headers (переможець R2);
- моделі: intfloat/multilingual-e5-small, paraphrase-multilingual-MiniLM-L12-v2;
- M: 16 і 32 (efConstruction 200); efSearch: 32/64/128;
- recall@5 по всіх релевантних запитах gold (41 answerable);
- latency: p50/p95 по 48 запитах, 5 повторів, однопоточно;
- upsert/delete перевірено на 5 документах.

Вихід: results/index_cmp.json, results/index_cmp.md, figures/index_latency.png,
        data/index_e5small.faiss|.meta.json, data/index_minilm.faiss|.meta.json
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import faiss

import kb10
import chunking
import index as idx_mod
from chunking import build_chunks
from index import VectorStore, MODELS, measure_latency, save_store

M_VALUES = (16, 32)
EF_VALUES = (32, 64, 128)
DELETE_DOCS = [
    "wiki_55fe3d4a6b",  # Тролейбус
    "wiki_dabe268083",  # Львівський трамвай
    "gtfs_stop_times",  # GTFS Stop times
    "lab5-data",        # ЛР5 методичний (internal)
    "wiki_c2d0de7960",  # Каршеринг
]
VERIFY_Q = [
    ("KW01", "штанговий струмоприймач", "wiki_55fe3d4a6b"),
    ("PP14", "Середня швидкість руху кінного трамвая", "wiki_dabe268083"),
    ("KW16", "GTFS arrival_time 24:00:00", "gtfs_stop_times"),
    ("MS02", "38 відношень чотирьох типів", "lab5-data"),
    ("MS09", "вразливості каршеринг-застосунків", "wiki_c2d0de7960"),
]


def gold_queries():
    rows = [
        json.loads(l)
        for l in (kb10.EVAL / "gold.jsonl").read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    return rows


def recall_eval(store, model, queries, ef=idx_mod.M_DEFAULT, k=5):
    hits = 0
    detail = []
    for q in queries:
        if not q["relevant_fragments"]:
            continue
        anchors = [kb10.normalize_whitespace(a) for a in q["anchors"]]
        flags = [
            any(a in kb10.normalize_whitespace(c["text"]) for a in anchors)
            for c in store.chunks
        ]
        ids = store.search(model, q["query"], k=k, ef=ef)
        top_flags = [flags[i] for i in ids]
        hit = any(top_flags)
        hits += hit
        detail.append(
            {"qid": q["qid"], "type": q["type"], "hit": hit,
             "first_rank": kb10.first_relevant_rank(top_flags)}
        )
    n = len(detail)
    return round(hits / n, 4), detail


def main():
    faiss.omp_set_num_threads(1)
    chunks = build_chunks(kb10.HEADERS)
    print(f"чанки headers: {len(chunks)}")
    queries = gold_queries()
    answerable = [q for q in queries if q["relevant_fragments"]]

    results = {
        "chunking": "headers",
        "n_chunks": len(chunks),
        "efConstruction": idx_mod.EF_CONSTRUCTION,
        "m_values": list(M_VALUES),
        "ef_values": list(EF_VALUES),
        "n_queries": len(queries),
        "n_answerable": len(answerable),
        "configs": [],
        "upsert_delete": None,
    }

    stores = {}
    for model_key in ("e5-small", "minilm"):
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(MODELS[model_key]["name"])
        for M in M_VALUES:
            store = VectorStore(model_key)
            info = store.build(model, chunks, M=M)
            rec5, _ = recall_eval(store, model, queries, ef=64)
            lat = {}
            for ef in EF_VALUES:
                lat[str(ef)] = measure_latency(model, store, [q["query"] for q in queries], ef=ef)
            cfg = {
                "model": model_key,
                "model_name": MODELS[model_key]["name"],
                "M": M,
                "build": info,
                "recall_at_5_ef64": rec5,
                "latency": lat,
            }
            results["configs"].append(cfg)
            print(f"{model_key} M={M}: recall@5={rec5} p50(ef64)={lat['64']['p50_ms']}ms "
                  f"p95(ef64)={lat['64']['p95_ms']}ms build={info['build_seconds']}s")
            if model_key == "e5-small" and M == 16:
                stores["e5small"] = store
            if model_key == "minilm" and M == 16:
                stores["minilm"] = store

    # базовий recall на повному індексі для верифікації upsert/delete
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(MODELS["e5-small"]["name"])
    store = stores["e5small"]
    n_total = sum(store.live)

    # delete 5 документів
    removed = store.delete_docs(DELETE_DOCS)
    rb = store.rebuild(model)
    removed_retained = 0
    docs_after = set()
    for qid, _, doc_id in VERIFY_Q:
        q = next(q for q in queries if q["qid"] == qid)
        ids = store.search(model, q["query"], k=20, ef=64)
        docs_after |= {store.chunks[i]["doc_id"] for i in ids}
    removed_retained = sum(1 for _, _, d in VERIFY_Q if d in docs_after)

    # upsert: повертаємо видалені чанки (re-encode + add)
    back = [c for c in chunks if c["doc_id"] in DELETE_DOCS]
    added = store.add_chunks(model, back)
    after_upsert_retained = 0
    upsert_hits = []
    for qid, _, doc_id in VERIFY_Q:
        q = next(q for q in queries if q["qid"] == qid)
        anchors = [kb10.normalize_whitespace(a) for a in q["anchors"]]
        flags = [
            any(a in kb10.normalize_whitespace(c["text"]) for a in anchors)
            for c in store.chunks
        ]
        ids = store.search(model, q["query"], k=10, ef=64)
        top_flags = [flags[i] for i in ids]
        hit = any(top_flags)
        after_upsert_retained += hit
        upsert_hits.append({"qid": qid, "hit@10": hit})
    final = sum(store.live)

    results["upsert_delete"] = {
        "n_total_before": n_total,
        "deleted_docs": DELETE_DOCS,
        "removed_chunks": removed,
        "rebuild": rb,
        "leak_after_delete_out_of_5": removed_retained,
        "upsert_added_chunks": added,
        "anchors_recovered_after_upsert_out_of_5": after_upsert_retained,
        "n_after": final,
        "upsert_hits": upsert_hits,
    }
    print("delete:", removed, "chunks; rebuild to", rb["n"],
          "; leak:", removed_retained, "/5")
    print("upsert:", added, "chunks; anchors recovered:", after_upsert_retained, "/5")

    stores["e5small"] = store
    for tag, store in stores.items():
        save_store(store, tag)
    print("stores ->", "data/index_e5small.faiss, data/index_minilm.faiss")

    (kb10.RESULTS / "index_cmp.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md = [
        "# FAISS HNSW: дві моделі embeddings (запуск " + time.strftime("%Y-%m-%d %H:%M") + ")",
        "",
        f"Чанки: headers ({len(chunks)}); efConstruction {idx_mod.EF_CONSTRUCTION}; "
        f"latency однопоточно, {len(queries)} запитів x 5 повторів.",
        "",
        "| Модель | M | recall@5 (ef=64) | p50 мс (ef=64) | p95 мс (ef=64) | збірка, с |",
        "|---|---|---|---|---|---|",
    ]
    for c in results["configs"]:
        lat = c["latency"]["64"]
        md.append(
            f"| {c['model']} | {c['M']} | {c['recall_at_5_ef64']:.2f} | "
            f"{lat['p50_ms']} | {lat['p95_ms']} | {c['build']['build_seconds']} |"
        )
    ud = results["upsert_delete"]
    md += [
        "",
        "## Upsert/delete на 5 документах",
        "",
        f"Видалено {ud['removed_chunks']} чанків ({len(ud['deleted_docs'])} док.); "
        f"після delete+rebuild потраплянь цих доків у топ-20 перевірочних запитів: "
        f"{ud['leak_after_delete_out_of_5']}/5 (0 — очікувано).",
        f"Upsert повернув {ud['upsert_added_chunks']} чанків; якорі знову знаходяться "
        f"у топ-10: {ud['anchors_recovered_after_upsert_out_of_5']}/5.",
    ]
    (kb10.RESULTS / "index_cmp.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 5))
    for c in results["configs"]:
        xs = [int(ef) for ef, v in sorted(c["latency"].items(), key=lambda kv: int(kv[0]))]
        ys = [v["p50_ms"] for _, v in sorted(c["latency"].items(), key=lambda kv: int(kv[0]))]
        ax.plot(xs, ys, marker="o", label=f"{c['model']} M={c['M']}")
    ax.set_xlabel("efSearch")
    ax.set_ylabel("p50 latency, мс (48 запитів)")
    ax.set_title("FAISS HNSW: latency проти efSearch")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    kb10.FIGURES.mkdir(exist_ok=True)
    fig.savefig(kb10.FIGURES / "index_latency.png", dpi=150)
    print("OK -> results/index_cmp.json, index_cmp.md, figures/index_latency.png")


if __name__ == "__main__":
    main()
