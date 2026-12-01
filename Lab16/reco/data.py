"""Завантаження корпусу, взаємодій і графа знань."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

from . import config


@dataclass(frozen=True)
class Item:
    doc_id: str
    title: str
    type: str
    date: date
    sensitivity: str
    source_url: str
    text: str

    @property
    def is_public(self) -> bool:
        return self.sensitivity == "public"

    @property
    def age_days(self) -> int:
        return (config.REFERENCE_DATE - self.date).days


@dataclass(frozen=True)
class Interaction:
    interaction_id: str
    user_id: str
    doc_id: str
    ts: datetime
    dwell_seconds: int
    event_type: str

    @property
    def weight(self) -> float:
        base = 1.0 if self.event_type == "view" else 2.0
        dwell = min(self.dwell_seconds / 120.0, 2.0)
        return round(base * (0.5 + 0.5 * dwell), 4)


@dataclass
class GraphIndex:
    entity_label: dict[str, str] = field(default_factory=dict)
    entity_edges: dict[str, list[tuple[str, str, float, str, str]]] = field(default_factory=dict)
    entity_docs: dict[str, set[str]] = field(default_factory=dict)
    doc_entities: dict[str, set[str]] = field(default_factory=dict)
    doc_statements: dict[str, list[dict]] = field(default_factory=dict)
    doc_verified: set[str] = field(default_factory=set)
    doc_verification_ratio: dict[str, float] = field(default_factory=dict)
    entity_idf: dict[str, float] = field(default_factory=dict)

    def add_edge(self, a: str, b: str, pred: str, confidence: float, evidence: str, doc_id: str) -> None:
        self.entity_edges.setdefault(a, []).append((b, pred, confidence, evidence, doc_id))
        self.entity_edges.setdefault(b, []).append((a, pred, confidence, evidence, doc_id))

    def finalize(self, n_docs: int) -> None:
        for ent, docs in self.entity_docs.items():
            df = max(len(docs), 1)
            self.entity_idf[ent] = round(math.log((1 + n_docs) / (1 + df)) + 1.0, 4)


def _local(uri: str) -> str:
    return uri.rstrip("/#").rsplit("/", 1)[-1].rsplit("#", 1)[-1]


def load_items(path: Path = config.CORPUS) -> dict[str, Item]:
    buckets: dict[str, dict] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            doc = buckets.setdefault(
                row["doc_id"],
                {
                    "title": row.get("doc_title", row["doc_id"]),
                    "type": row.get("type", "unknown"),
                    "date": row.get("date", "2026-01-01"),
                    "sensitivity": row.get("sensitivity", "public"),
                    "source_url": row.get("source_url", ""),
                    "parts": [],
                },
            )
            doc["parts"].append(row.get("text", ""))
    items: dict[str, Item] = {}
    for doc_id, doc in buckets.items():
        items[doc_id] = Item(
            doc_id=doc_id,
            title=doc["title"],
            type=doc["type"],
            date=date.fromisoformat(doc["date"]),
            sensitivity=doc["sensitivity"],
            source_url=doc["source_url"],
            text="\n".join(doc["parts"]),
        )
    return items


def load_interactions(path: Path = config.INTERACTIONS) -> list[Interaction]:
    rows: list[Interaction] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            rows.append(
                Interaction(
                    interaction_id=r["interaction_id"],
                    user_id=r["user_id"],
                    doc_id=r["doc_id"],
                    ts=datetime.fromisoformat(r["ts"]),
                    dwell_seconds=int(r.get("dwell_seconds", 60)),
                    event_type=r.get("event_type", "view"),
                )
            )
    rows.sort(key=lambda x: (x.user_id, x.ts, x.interaction_id))
    return rows


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_graph(
    graph_path: Path = config.GRAPH,
    store_path: Path = config.STORE_AFTER,
    items: dict[str, Item] | None = None,
) -> GraphIndex:
    import rdflib
    from rdflib import RDF, URIRef

    g = rdflib.Graph()
    g.parse(graph_path, format="turtle")
    idx = GraphIndex()

    labels: dict[str, str] = {}
    for s, _p, o in g.triples((None, URIRef("https://knowledge.uni.lviv.ua/lab13/normalizedLabel"), None)):
        labels[str(s)] = str(o)
    for s, _p, o in g.triples((None, URIRef("https://knowledge.uni.lviv.ua/lab13/label"), None)):
        labels.setdefault(str(s), str(o))

    def label(uri: str) -> str:
        return labels.get(uri) or _local(uri).replace("-", " ")

    for stmt in g.subjects(RDF.type, RDF.Statement):
        subj = g.value(stmt, RDF.subject)
        pred = g.value(stmt, RDF.predicate)
        obj = g.value(stmt, RDF.object)
        if not isinstance(subj, URIRef) or not isinstance(obj, URIRef) or not isinstance(pred, URIRef):
            continue
        docs = [str(d) for d in g.objects(stmt, URIRef("http://www.w3.org/ns/prov#wasDerivedFrom"))]
        if not docs:
            continue
        conf = g.value(stmt, URIRef("https://knowledge.uni.lviv.ua/lab13/confidence"))
        evidence = g.value(stmt, URIRef("https://knowledge.uni.lviv.ua/lab13/evidence"))
        try:
            confidence = float(conf) if conf is not None else 0.5
        except (TypeError, ValueError):
            confidence = 0.5
        a, b = str(subj), str(obj)
        idx.entity_label[a] = label(a)
        idx.entity_label[b] = label(b)
        pred_label = _local(str(pred))
        for doc_uri in docs:
            doc_id = _local(doc_uri)
            if items is not None and doc_id not in items:
                continue
            idx.doc_entities.setdefault(doc_id, set()).update({a, b})
            idx.entity_docs.setdefault(a, set()).add(doc_id)
            idx.entity_docs.setdefault(b, set()).add(doc_id)
            idx.add_edge(a, b, pred_label, confidence, str(evidence or ""), doc_id)
            idx.doc_statements.setdefault(doc_id, []).append(
                {
                    "statement": str(stmt),
                    "subject": a,
                    "predicate": pred_label,
                    "object": b,
                    "confidence": round(confidence, 4),
                    "evidence": str(evidence or ""),
                }
            )

    if store_path.exists():
        sg = rdflib.Graph()
        sg.parse(store_path, format="turtle")
        for stmt in sg.subjects(RDF.type, RDF.Statement):
            status = sg.value(stmt, URIRef("https://knowledge.uni.lviv.ua/lab14/verificationStatus"))
            docs = [str(d) for d in sg.objects(stmt, URIRef("http://www.w3.org/ns/prov#wasDerivedFrom"))]
            if str(status) != "verified":
                continue
            for doc_uri in docs:
                doc_id = _local(doc_uri)
                if items is None or doc_id in items:
                    idx.doc_verified.add(doc_id)
        for doc_id, stmts in idx.doc_statements.items():
            total = len(stmts)
            verified = sum(1 for s in stmts if s["statement"] in {str(x) for x in sg.subjects()})
            idx.doc_verification_ratio[doc_id] = round(verified / total, 4) if total else 0.0

    idx.finalize(len(items) if items else 44)
    return idx


def item_text_for_embedding(item: Item, limit: int = 2200) -> str:
    text = " ".join(item.text.split())
    return f"{item.title}. {item.type}. {text[:limit]}"


def parse_date(value: str) -> date:
    return date.fromisoformat(value)


def iter_doc_dates(items: Iterable[Item]) -> dict[str, date]:
    return {it.doc_id: it.date for it in items}
