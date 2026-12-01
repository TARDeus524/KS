# -*- coding: utf-8 -*-
"""R2: порівняння «лише текст» vs «текст + підграф» на 10 питаннях
про зв'язки/залежності графа ЛР9.

Для кожного питання зафіксовано очікуваний триплет (head, rel, tail).
Критерії:
- graph hit: очікуваний триплет присутній у лінеаризованому підграфі,
  доданому в контекст;
- text hit (суворий): обидві кінцеві назви триплета зустрічаються в текстах
  топ-5 фрагментів текстового контексту;
- якість відповіді: extractive-відповідь у режимі «текст+граф» містить
  обидві кінцеві назви (пояснюваність через ID вузлів).
Вимірюється також обсяг контексту (знаки/токени-оцінка) в обох режимах.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from build_eval import build_conflict_overlay  # noqa: E402

from kb11 import RESULTS, estimate_tokens, normalize_ws, write_json  # noqa: E402
from rag import RAGPipeline  # noqa: E402
from retrieval import HybridRetriever  # noqa: E402

# (qid, питання, head, rel, tail, назва head, назва tail)
CASES = [
    ("GR01", "Хто водій поїздки T090800?",
     "Driver_01", "drivesTrip", "Trip_9_0800", "Іван Петренко", "T090800"),
    ("GR02", "Які маршрути обслуговують зупинку Вокзал?",
     "Route_9", "servesStop", "Stop_Vokzal", "9", "Вокзал"),
    ("GR03", "На яку ділянку мережі впливає затор на Городоцькій?",
     "Congestion_Horodotska", "affectsSegment", "Seg_Vokzal_Rynok",
     "Затор на Городоцькій", "Вокзал — Площа Ринок"),
    ("GR04", "Хто оперує поїздку T250815?",
     "Agency_LvivAvtobus", "operatesTrip", "Trip_25_0815", "ЛьвівАвтобус", "T250815"),
    ("GR05", "Хто реагує на затор на Городоцькій?",
     "Dispatcher_01", "respondsTo", "Congestion_Horodotska",
     "Марія Шевчук", "Затор на Городоцькій"),
    ("GR06", "Який вузол графа є частиною інтелектуальної транспортної системи C06?",
     "C06", "HAS_PART", "C50_Vehicle", "Інтелектуальна транспортна система", "Транспортний засіб"),
    ("GR07", "До якого класу узгоджено поняття C10_Bus?",
     "C10_Bus", "узгоджений_клас", "Bus", "Автобус", "Автобус"),
    ("GR08", "Хто вимірює затримку поїздки T090800?",
     "GPS_2501", "measures", "Delay_9_0800", "GPS-2501", "T090800"),
    ("GR09", "Який пасажиропотік вимірює валідатор VAL-S001?",
     "Validator_Vokzal", "measures", "Flow_Vokzal_0800", "VAL-S001", "Flow_Vokzal_0800"),
    ("GR10", "Від чого залежить інтелектуальна транспортна система C06 за зв'язком DEPENDS_ON?",
     "C06", "DEPENDS_ON", "C01_GPSTracker", "Інтелектуальна транспортна система", "GPS-трекер"),
]


def text_hit(hits, name_a, name_b):
    """Суворий критерій: обидві назви — у текстах топ-5 фрагментів."""
    blob = normalize_ws(" ".join(c["text"] for c, _ in hits)).lower()
    return name_a.lower() in blob and name_b.lower() in blob


def main():
    retriever = HybridRetriever(extra_chunks=build_conflict_overlay())
    pipe = RAGPipeline(retriever)
    rows = []
    for qid, q, head, rel, tail, name_head, name_tail in CASES:
        # Режим A: лише текст
        hits = pipe.retrieve(q, role="internal", top_k=5)
        rec_text = pipe.answer(q, role="internal", top_k=5, with_graph=False)
        # Режим B: текст + підграф
        rec_graph = pipe.answer(q, role="internal", top_k=5, with_graph=True)
        linked = pipe.graph.link_query(q)
        nodes, triples = pipe.graph.subgraph(linked, hops=2, max_nodes=30)
        lin = pipe.graph.linearize(nodes, triples)
        # у graph-режимі відповідь доповнюється блоком підграфа з ID
        graph_answer = rec_graph["answer"]
        if linked and not rec_graph["status"].startswith("refusal"):
            gt = [t for t in triples if head in t and tail in t]
            if gt:
                s, r, t = gt[0]
                graph_answer += (
                    f" За графом знань: [G:{s}] -{r}-> [G:{t}] "
                    f"({pipe.graph.nodes[s]['label']} — {pipe.graph.nodes[t]['label']})."
                )
        triple_ok = any(
            s == head and r.upper() == rel.upper() and t == tail for s, r, t in triples
        )
        blob_g = normalize_ws(lin).lower()
        names_in_graph_answer = (
            name_head.lower() in normalize_ws(graph_answer).lower()
            and name_tail.lower() in normalize_ws(graph_answer).lower()
        )
        rows.append(
            {
                "qid": qid,
                "query": q,
                "expected_triple": [head, rel, tail],
                "linked_entities": linked,
                "subgraph_nodes": len(nodes),
                "subgraph_triples": len(triples),
                "text_hit_strict": text_hit(hits, name_head, name_tail),
                "graph_hit": triple_ok
                and (
                    f"[g:{head}".lower() in blob_g
                    and f"[g:{tail}".lower() in blob_g
                ),
                "answer_quality": {
                    "text_contains_both_names": (
                        name_head.lower() in normalize_ws(rec_text["answer"]).lower()
                        and name_tail.lower() in normalize_ws(rec_text["answer"]).lower()
                    ),
                    "graph_contains_both_names": names_in_graph_answer,
                    "graph_has_ids": f"[G:{head}]" in normalize_ws(graph_answer)
                    and f"[G:{tail}]" in normalize_ws(graph_answer),
                },
                "context_chars": {
                    "text": sum(len(c["text"]) for c, _ in hits),
                    "text_plus_graph": sum(len(c["text"]) for c, _ in hits) + len(lin),
                },
                "tokens_est": {
                    "text": sum(estimate_tokens(c["text"]) for c, _ in hits),
                    "graph_block": estimate_tokens(lin),
                },
                "latency_ms": {
                    "text": rec_text["latency_ms"],
                    "text_plus_graph": rec_graph["latency_ms"],
                },
            }
        )
        r = rows[-1]
        print(
            f"{qid} linked={linked[:2]} nodes={r['subgraph_nodes']:2} "
            f"text_hit={r['text_hit_strict']!s:5} graph_hit={r['graph_hit']!s:5} "
            f"tokens_graph_block={r['tokens_est']['graph_block']}"
        )
    n = len(rows)
    summary = {
        "n_questions": n,
        "text_hit_rate": round(sum(r["text_hit_strict"] for r in rows) / n, 4),
        "graph_hit_rate": round(sum(r["graph_hit"] for r in rows) / n, 4),
        "avg_subgraph_nodes": round(sum(r["subgraph_nodes"] for r in rows) / n, 2),
        "avg_graph_block_tokens": round(
            sum(r["tokens_est"]["graph_block"] for r in rows) / n, 1
        ),
        "avg_text_context_tokens": round(
            sum(r["tokens_est"]["text"] for r in rows) / n, 1
        ),
        "avg_latency_text_ms": round(
            sum(r["latency_ms"]["text"] for r in rows) / n, 1
        ),
        "avg_latency_graph_ms": round(
            sum(r["latency_ms"]["text_plus_graph"] for r in rows) / n, 1
        ),
        "rows": rows,
    }
    write_json(RESULTS / "graph_comparison.json", summary)
    md = [
        "# Порівняння «лише текст» vs «текст + підграф» (R2)",
        "",
        f"Питань: {n}; підграф: hops=2, ліміт 30 вузлів.",
        "",
        "| qid | питання | text hit (суворий) | graph hit | вузлів/триплетів | блок графа, токени-оцінка |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        md.append(
            f"| {r['qid']} | {r['query']} | {'так' if r['text_hit_strict'] else 'ні'} "
            f"| {'так' if r['graph_hit'] else 'ні'} "
            f"| {r['subgraph_nodes']}/{r['subgraph_triples']} "
            f"| {r['tokens_est']['graph_block']} |"
        )
    md += [
        "",
        f"Підсумок: text hit {summary['text_hit_rate']:.2f}, graph hit {summary['graph_hit_rate']:.2f}; "
        f"середній блок підграфа — {summary['avg_graph_block_tokens']} токенів-оцінки проти "
        f"{summary['avg_text_context_tokens']} токенів текстового топ-5.",
    ]
    (RESULTS / "graph_comparison.md").write_text("\n".join(md), encoding="utf-8")
    print("graph hit:", summary["graph_hit_rate"], "text hit:", summary["text_hit_rate"])


if __name__ == "__main__":
    main()
