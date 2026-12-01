# -*- coding: utf-8 -*-
"""Графовий контекст ЛР11 (R2): entity linking запиту до вузлів графа ЛР9
(за назвою/синонімами/ID), витяг підграфа (1–2 кроки, ліміт вузлів) і
лінеаризація з ID у форматі [G:node] -REL-> [G:node].

Джерело графа — CSV-експорт Neo4j з ЛР9 (Lab9/data/*.csv; 169 вузлів,
285 зв'язків): nodes_{classes,concepts,entities}.csv + rels_*.csv.
"""
import csv
import re
import unicodedata
from pathlib import Path

from kb11 import LAB9_DATA, content_tokens, normalize_ws, tokenize

HOPS_DEFAULT = 2
MAX_NODES_DEFAULT = 30

# Словник синонімів (укр. назви/ідентифікатори → вузли графа ЛР9).
# Джерело: індивіди та події ЛР7/GTFS-знімка; для вузлів без власної
# назви в CSV додано службові назви (зафіксовано в docs/graph_vs_text.md).
ALIAS_EXTRA = {
    "Congestion_Horodotska": ["затор на городоцькій", "городоцька", "затор городоцька"],
    "Seg_Vokzal_Rynok": ["вокзал — площа ринок", "сегмент вокзал ринок"],
    "Seg_Rynok_Politekhnika": ["площа ринок — політехніка"],
    "Delay_9_0800": ["затримка", "затримка поїздки"],
    "Flow_Vokzal_0800": ["пасажиропотік вокзал"],
    "C06": ["ітс"],
    "C10_Bus": ["автобус"],
    "C50_Vehicle": ["транспортний засіб"],
    "C01_GPSTracker": ["gps-трекер", "gps трекер"],
    "System_Lviv": ["транспортна система львова"],
    "Network_Lviv": ["транспортна мережа"],
}

# Українські глоси типів зв'язків (для пояснюваності в контексті й вибору
# триплета при генерації відповіді з підграфа)
REL_GLOSS = {
    "drivesTrip": "водить поїздку",
    "operatesTrip": "оперує поїздку",
    "servesStop": "обслуговує зупинку",
    "servedByRoute": "обслуговується маршрутом",
    "affectsSegment": "впливає на ділянку",
    "affectsTrip": "впливає на поїздку",
    "respondsTo": "реагує на",
    "handledBy": "обробляється",
    "measures": "вимірює",
    "measuredBy": "вимірюється",
    "measurementOf": "вимірювання для",
    "atStop": "на зупинці",
    "startsAt": "починається на",
    "endsAt": "завершується на",
    "usesVehicle": "використовує транспорт",
    "hasDriver": "має водія",
    "hasTrip": "має поїздку",
    "hasPart": "містить частину",
    "HAS_PART": "містить частину",
    "IS_A": "є різновидом",
    "DEPENDS_ON": "залежить від",
    "HAS_EXAMPLE": "має приклад",
    "GENERATES": "генерує",
    "CAUSES": "спричиняє",
    "INCREASES": "підвищує",
    "SERVES": "обслуговує",
    "RECOMMENDS": "рекомендує",
    "SCHEDULED_BY": "планується за",
    "LOCATED_AT": "розташований на",
    "RESPONDS_TO": "реагує на",
    "assignedToTrip": "призначений на поїздку",
    "stateOfTrip": "стан поїздки",
    "hasState": "має стан",
    "hasEvent": "має подію",
    "tripOfRoute": "поїздка маршруту",
    "routeFrequency": "частота маршруту",
    "frequencyOfRoute": "частота для маршруту",
    "datasetDescribes": "датасет описує",
    "basedOnForecast": "спирається на прогноз",
    "forecastFor": "прогноз для",
    "hasRecommendation": "має рекомендацію",
    "recommendationOfDecision": "рекомендація рішення",
    "forPassenger": "для пасажира",
    "passengerRecommendation": "рекомендація пасажиру",
    "partOf": "частина",
    "affectedByEvent": "порушується подією",
    "hasStopTime": "має зупинковий час",
    "stopTimeOfTrip": "зупинковий час поїздки",
    "hasMeasurement": "має вимірювання",
    "узгоджений_клас": "узгоджений із класом",
}


def gloss_of(rel):
    base = rel.replace(" (зворотний)", "")
    g = REL_GLOSS.get(base)
    if g is None:
        return rel
    return f"{g} (зворотний)" if rel.endswith("(зворотний)") else g


def _norm(s):
    s = unicodedata.normalize("NFKC", (s or "")).lower().replace("ʼ", "'")
    return normalize_ws(s)


def _load_csv(name):
    with Path(LAB9_DATA / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


class GraphLinker:
    def __init__(self):
        self.nodes = {}
        self._tag = {}
        self.adj = {}  # node_id -> [(rel, other_id, source_file)]
        self._alias = {}

        def add(node_id, label, kind, tag):
            if not node_id:
                return
            self.nodes[node_id] = {"id": node_id, "label": label or node_id, "kind": kind}
            self._tag[node_id] = tag
            for key in self._keys(label):
                self._alias.setdefault(key, set()).add(node_id)
            # сам ID вузла: "C10_Bus" → "c10_bus" (цілий) і токени "c10","bus"
            nid = _norm(node_id)
            self._alias.setdefault(nid, set()).add(node_id)
            spaced = nid.replace("_", " ").replace("-", " ")
            self._alias.setdefault(spaced, set()).add(node_id)
            for tok in tokenize(nid) + tokenize(spaced):
                self._alias.setdefault(tok, set()).add(node_id)

        for r in _load_csv("nodes_concepts.csv"):
            add(r["id"], r["name"], "Concept", "concept")
        for r in _load_csv("nodes_classes.csv"):
            add(r["id"], r["def_label"], "Class", "class")
        for r in _load_csv("nodes_entities.csv"):
            label = (
                r.get("personName")
                or r.get("stopName")
                or r.get("agencyName")
                or r.get("datasetName")
                or r.get("sensorId")
                or ""
            )
            names = [x.strip() for x in label.split(";") if x.strip()]
            kind = r["labels"] or "Entity"
            add(r["id"], names[0] if names else r["id"], kind, "entity")
            for extra in names[1:]:
                for key in self._keys(extra):
                    self._alias.setdefault(key, set()).add(r["id"])
            if r.get("routeId"):
                for key in self._keys("маршрут " + r["routeId"]):
                    self._alias.setdefault(key, set()).add(r["id"])
                for key in self._keys(" route " + r["routeId"]):
                    self._alias.setdefault(key, set()).add(r["id"])
            if r.get("tripId"):
                for key in self._keys(r["tripId"]):
                    self._alias.setdefault(key, set()).add(r["id"])
        for node_id, aliases in ALIAS_EXTRA.items():
            if node_id in self.nodes:
                for alias in aliases:
                    for key in self._keys(alias):
                        self._alias.setdefault(key, set()).add(node_id)

        def add_rels(name, start_key="startId", end_key="endId", rel_key="relType"):
            for r in _load_csv(name):
                s, t, rel = r[start_key], r[end_key], r[rel_key]
                if s in self.nodes and t in self.nodes:
                    self.adj.setdefault(s, []).append((rel, t, name))
                    self.adj.setdefault(t, []).append(
                        (rel + " (зворотний)", s, name)
                    )

        add_rels("rels_concepts.csv")
        add_rels("rels_entity.csv")
        for r in _load_csv("rels_formalized.csv"):
            if r["startId"] in self.nodes and r["endId"] in self.nodes:
                self.adj.setdefault(r["startId"], []).append(
                    ("узгоджений_клас", r["endId"], "rels_formalized.csv")
                )
                self.adj.setdefault(r["endId"], []).append(
                    ("узгоджений_клас (зворотний)", r["startId"], "rels_formalized.csv")
                )
        for r in _load_csv("rels_ontology.csv"):
            if r["startId"] in self.nodes and r["endId"] in self.nodes:
                self.adj.setdefault(r["startId"], []).append(
                    ("IS_A", r["endId"], "rels_ontology.csv")
                )
                self.adj.setdefault(r["endId"], []).append(
                    ("IS_A (зворотний)", r["startId"], "rels_ontology.csv")
                )

    @staticmethod
    def _keys(label):
        label = _norm(label)
        yield label
        for tok in content_tokens(label):
            yield tok
        for tok in tokenize(label):
            if tok.isdigit():  # номери маршрутів/трипів довжиною 1–2
                yield tok

    def link_query(self, query, max_entities=6):
        """Entity linking. Яруси: (0) повна назва/синонім підрядком,
        (1) точний токен сутності, (2) точний токен класу/поняття,
        (3) стем-збіг токена сутності, (4) стем-збіг класу/поняття.
        Всередині ярусу — довший ключ, потім ID для детермінованості."""
        q = _norm(query)
        qtokens = set(content_tokens(query))
        qstems = {t[:5] for t in qtokens}
        scored = []
        for key, ids in self._alias.items():
            if not key:
                continue
            if " " in key or "_" in key:
                if key in q:
                    for node_id in ids:
                        scored.append((0, len(key), node_id))
                continue
            if key in qtokens:
                for node_id in ids:
                    scored.append((1 if self._tag[node_id] == "entity" else 2, len(key), node_id))
            elif key[:5] in qstems:
                for node_id in ids:
                    scored.append((3 if self._tag[node_id] == "entity" else 4, len(key), node_id))
        scored.sort(key=lambda kv: (kv[0], -kv[1], kv[2]))
        out, seen = [], set()
        for _, _, node_id in scored:
            if node_id not in seen:
                seen.add(node_id)
                out.append(node_id)
            if len(out) >= max_entities:
                break
        return out

    def subgraph(self, seed_ids, hops=HOPS_DEFAULT, max_nodes=MAX_NODES_DEFAULT):
        """BFS на hops кроків із лімітом вузлів; повертає (nodes, triples)."""
        nodes, order = set(), list(seed_ids)
        nodes.update(seed_ids)
        frontier = list(seed_ids)
        for _ in range(hops):
            nxt = []
            for n in frontier:
                for _rel, other, _src in self.adj.get(n, []):
                    if other not in nodes:
                        if len(nodes) >= max_nodes:
                            break
                        nodes.add(other)
                        nxt.append(other)
            frontier = nxt
            if not frontier or len(nodes) >= max_nodes:
                break
        triples = []
        collected = [n for n in order]
        for n in nodes:
            if n not in collected:
                collected.append(n)
        for n in collected:
            for rel, other, _src in self.adj.get(n, []):
                if other in nodes and not rel.endswith("(зворотний)"):
                    triples.append((n, rel, other))
        return [self.nodes[n] for n in collected], triples

    @staticmethod
    def linearize(nodes, triples):
        lines = []
        for n in nodes:
            lines.append(f"[G:{n['id']}] {n['label']} ({n['kind']})")
        for s, rel, t in triples:
            lines.append(f"[G:{s}] -{rel} ({gloss_of(rel)})-> [G:{t}]")
        return "\n".join(lines)

    def triple_present(self, triples, head_id, rel, tail_id):
        return any(s == head_id and r.upper() == rel.upper() and t == tail_id for s, r, t in triples)
