# -*- coding: utf-8 -*-
"""R5: побудова quality-aware карток знань для RAG.

Джерело — store_after.ttl (лише verificationStatus=verified) + структуровані
факти ЛР8. Кожна картка має provenance та (де можливо) source_fragment_id,
щоб коректно зараховувати context recall/citation accuracy.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import rdflib
from rdflib import Graph, Namespace, RDF

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from common import (  # noqa: E402
    DATA,
    ENRICHED,
    LAB8,
    LAB10,
    L13,
    MM,
    PROV,
    load_corpus,
    load_json,
    norm_text,
    write_json,
)

L14 = Namespace("https://knowledge.uni.lviv.ua/lab14/")
CARDS = DATA / "rag_cards_after.json"
DROP = DATA / "rag_drop_ids.json"


def label_of(g, node):
    for p in (rdflib.RDFS.label, rdflib.URIRef("http://www.w3.org/2004/02/skos/core#prefLabel")):
        v = g.value(node, p)
        if v:
            return str(v)
    local = str(node).rsplit("/", 1)[-1].rsplit("#", 1)[-1]
    return local.replace("_", " ").replace("-", " ")


def doc_fragments(corpus):
    by_doc = defaultdict(list)
    for c in corpus:
        by_doc[c["doc_id"]].append(c)
    return by_doc


def map_evidence(evidence, doc_id, by_doc):
    ev = norm_text(evidence)
    frags = by_doc.get(doc_id, [])
    if not ev:
        return ""
    for f in frags:
        if ev[:120] in norm_text(f["text"]):
            return f["fragment_id"]
    # best token overlap
    et = set(re.findall(r"[а-яіїєґa-z0-9]{4,}", ev))
    best, best_score = "", 0.0
    for f in frags:
        ft = set(re.findall(r"[а-яіїєґa-z0-9]{4,}", norm_text(f["text"])))
        if not ft:
            continue
        score = len(et & ft) / len(et | ft)
        if score > best_score:
            best, best_score = f["fragment_id"], score
    return best if best_score >= 0.05 else ""


def main():
    corpus = load_corpus()
    by_doc = doc_fragments(corpus)
    g = Graph()
    g.parse(ENRICHED / "store_after.ttl")

    cards = []
    for st in g.subjects(RDF.type, RDF.Statement):
        if str(g.value(st, L14.verificationStatus)) != "verified":
            continue
        s = g.value(st, RDF.subject)
        p = g.value(st, RDF.predicate)
        o = g.value(st, RDF.object)
        ev = str(g.value(st, L13.evidence) or "")
        doc = str(g.value(st, PROV.wasDerivedFrom) or "")
        doc_id = doc.rstrip("/").rsplit("/", 1)[-1] if doc else ""
        source_fid = map_evidence(ev, doc_id, by_doc)
        text = (
            f"{label_of(g, s)} — {str(p).rsplit('/',1)[-1]} — {label_of(g, o)}. "
            f"{ev}"
        ).strip()
        cards.append(
            {
                "fragment_id": f"qcard:{len(cards)+1:03d}",
                "source_fragment_id": source_fid,
                "doc_id": doc_id or "lab13",
                "doc_title": f"Верифікований факт ЛР13 ({doc_id or 'lab13'})",
                "section": "verified statement",
                "type": "verified_fact",
                "date": "2026-11-23",
                "sensitivity": "public",
                "source_url": "",
                "text": text,
                "provenance": doc,
            }
        )

    # структуровані картки ЛР8
    g8 = Graph()
    g8.parse(LAB8 / "data" / "kb.ttl")
    structured = []
    for node in set(g8.subjects(RDF.type, None)):
        if not str(node).startswith(str(MM)):
            continue
        types = [str(t).rsplit("#", 1)[-1] for t in g8.objects(node, RDF.type)]
        if not types or any(t in {"Class", "ObjectProperty", "DatatypeProperty",
                                  "FunctionalProperty", "Restriction", "AllDisjointClasses"} for t in types):
            continue
        attrs = []
        for p, o in g8.predicate_objects(node):
            if p in (RDF.type, rdflib.RDFS.comment):
                continue
            pn = str(p).rsplit("#", 1)[-1]
            if pn in {"label", "comment"}:
                continue
            if isinstance(o, rdflib.Literal):
                attrs.append(f"{pn}={o}")
        if not attrs:
            continue
        text = f"Структурований факт ЛР8: {label_of(g8, node)} ({', '.join(types)}); " + "; ".join(attrs[:8])
        structured.append(
            {
                "fragment_id": f"qcard:l8:{len(structured)+1:03d}",
                "source_fragment_id": "",
                "doc_id": "lab8-kb",
                "doc_title": "RDF-сховище ЛР8",
                "section": "structured fact",
                "type": "structured_fact",
                "date": "2026-10-27",
                "sensitivity": "public",
                "source_url": "",
                "text": text,
                "provenance": str(node),
            }
        )
        if len(structured) >= 60:
            break
    cards += structured
    write_json(CARDS, cards)

    # які корпусні чанки дублюються/є табличним шумом
    seen = set()
    drop = []
    for c in corpus:
        key = norm_text(c["text"])
        if key in seen:
            drop.append(c["fragment_id"])
            continue
        seen.add(key)
        if len(key) < 40 or "<tr" in key[:200] or "<table" in key[:200] or "{{" in key[:200]:
            drop.append(c["fragment_id"])
    write_json(DROP, {"drop_fragment_ids": sorted(set(drop)), "n": len(set(drop)),
                      "reason": "exact duplicate / короткий / HTML-табличний шум"})
    print(json.dumps({
        "cards_total": len(cards),
        "verified_statement_cards": len(cards) - len(structured),
        "structured_cards": len(structured),
        "cards_with_source_fragment": sum(1 for c in cards if c["source_fragment_id"]),
        "drop_corpus_chunks": len(set(drop)),
        "cards_out": str(CARDS.relative_to(ROOT)),
        "drop_out": str(DROP.relative_to(ROOT)),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
