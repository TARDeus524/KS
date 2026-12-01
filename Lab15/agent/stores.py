# -*- coding: utf-8 -*-
"""Доступ до трьох сховищ Hub (усе READ-ONLY).

1. GraphStore  — RDF/SPARQL над очищеним сховищем ЛР14 (store_after.ttl).
2. VectorStore — гібридний BM25 + FAISS (e5-small) над корпусом ЛР10,
                 з оверлеєм конфліктних фрагментів ЛР11.
3. SQLStore    — DuckDB ЛР12 через семантичний шар (metrics.yml).
"""
import json
import re
import sys
import threading
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF, RDFS, URIRef
from rdflib.plugins.sparql import prepareQuery

from .config import (
    CONFLICT_OVERLAY,
    SECURITY_OVERLAY,
    CORPUS,
    FAISS_INDEX,
    GRAPH_STORE,
    LAB11,
    LAB12,
    METRICS_YML,
    POLICY,
    SEMANTIC_PY,
    SQL_ALLOWED_TABLES,
    SQL_FORBIDDEN,
    SPARQL_FORBIDDEN,
    WAREHOUSE,
)

# Префікси для зручності LLM/SPARQL
PREFIXES = {
    "mobility": "https://knowledge.uni.lviv.ua/mobility#",
    "lab13": "https://knowledge.uni.lviv.ua/lab13/",
    "lab13entity": "https://knowledge.uni.lviv.ua/lab13/entity/",
    "lab8": "https://knowledge.uni.lviv.ua/lab8/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "prov": "http://www.w3.org/ns/prov#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "owl": "http://www.w3.org/2002/07/owl#",
}
PREFIX_TEXT = "\n".join(f"PREFIX {k}: <{v}>" for k, v in PREFIXES.items())

M = Namespace(PREFIXES["mobility"])
LAB13E = Namespace(PREFIXES["lab13entity"])
LAB8 = Namespace(PREFIXES["lab8"])

LABEL_PREDICATES = [RDFS.label, Namespace(PREFIXES["skos"]).prefLabel,
                    Namespace(PREFIXES["skos"]).altLabel]

# Поля-ідентифікатори, які також використовуємо для entity linking
ID_PREDICATES = [
    M.routeId, M.vehicleId, M.stopId, M.stopName, M.personName, M.agencyName,
    M.datasetName, M.sensorId, M.tripId,
]


def _norm(text):
    return re.sub(r"\s+", " ", str(text or "").lower().replace("ʼ", "'")).strip()


# Українські глоси предикатів для природномовного подання трійок
REL_GLOSS_UK = {
    "servedByRoute": "обслуговується маршрутом",
    "servesStop": "обслуговує зупинку",
    "SERVES_STOP": "обслуговує зупинку",
    "assignedToTrip": "призначений на рейс",
    "hasTrip": "має рейс",
    "capacity": "місткість",
    "routeId": "номер маршруту",
    "routeType": "тип маршруту",
    "vehicleId": "ID транспортного засобу",
    "stopId": "ID зупинки",
    "stopName": "назва зупинки",
    "latitude": "широта",
    "longitude": "довгота",
    "locatedAt": "розташований на",
    "LOCATED_ON": "розташований на",
    "wheelchairAccessible": "доступний для візків",
    "isStartOf": "починає рейс",
    "stopAtTime": "зупинка в часі",
    "hasPart": "містить частину",
    "HAS_PART": "містить частину",
    "PART_OF": "є частиною",
    "partOf": "є частиною",
    "USES_VEHICLE": "використовує транспорт",
    "OPERATED_BY": "обслуговується перевізником",
    "OPERATES": "обслуговує",
    "CAUSES_DELAY": "спричиняє затримку",
    "AFFECTS_TRIP": "впливає на рейс",
    "type": "тип",
    "label": "назва",
    "prefLabel": "назва",
    "altLabel": "альтернативна назва",
}


def _predicate_gloss(pred_uri):
    local = str(pred_uri).rsplit("/", 1)[-1].split("#")[-1]
    return REL_GLOSS_UK.get(local, local)


_HIGH_PREDS = {
    "servedByRoute", "servesStop", "SERVES_STOP", "capacity", "routeId",
    "routeType", "vehicleId", "stopId", "stopName", "locatedAt", "LOCATED_ON",
    "OPERATED_BY", "OPERATES", "USES_VEHICLE", "CAUSES_DELAY", "AFFECTS_TRIP",
    "hasTrip", "assignedToTrip", "isStartOf",
}
_LOW_PREDS = {
    "type", "date", "source", "comment", "seeAlso", "prefLabel", "altLabel",
    "label", "wasDerivedFrom", "confidence", "generatedAtTime",
}


def _predicate_priority(pred_uri):
    local = str(pred_uri).rsplit("/", 1)[-1].split("#")[-1]
    if local in _HIGH_PREDS:
        return 0
    if local in _LOW_PREDS:
        return 2
    return 1


class GraphStore:
    def __init__(self, path=None):
        self.path = Path(path or GRAPH_STORE)
        self.graph = Graph()
        self.graph.parse(str(self.path), format="turtle")
        for prefix, ns in PREFIXES.items():
            try:
                self.graph.bind(prefix, Namespace(ns))
            except Exception:
                pass
        self._aliases = {}
        self._build_alias_index()

    def _build_alias_index(self):
        g = self.graph
        skip_preds = {RDF.type, RDFS.label, RDFS.comment}
        for s in set(g.subjects()):
            keys = {_norm(str(s).rsplit("/", 1)[-1].split("#")[-1])}
            for pred in LABEL_PREDICATES:
                for lit in g.objects(s, pred):
                    keys.add(_norm(lit))
            for pred in ID_PREDICATES:
                for lit in g.objects(s, pred):
                    keys.add(_norm(lit))
            for k in list(keys):
                if not k:
                    continue
                self._aliases.setdefault(k, set()).add(s)
                for tok in re.findall(r"[0-9a-zа-яіїєґ]{3,}", k):
                    self._aliases.setdefault(tok, set()).add(s)

    def entity_lookup(self, name, limit=5):
        q = _norm(name)
        if not q:
            return []
        scores = {}
        qt = set(re.findall(r"[0-9a-zа-яіїєґ]{3,}", q))
        for key, entities in self._aliases.items():
            if not key:
                continue
            score = 0.0
            if q == key:
                score = 10.0
            elif q in key or key in q:
                score = 6.0 + min(len(key), len(q)) / max(len(key), len(q))
            else:
                kt = set(re.findall(r"[0-9a-zа-яіїєґ]{3,}", key))
                if qt and kt:
                    inter = len(qt & kt)
                    if inter:
                        score = 3.0 * inter / max(len(qt), len(kt))
            if score <= 0:
                continue
            for ent in entities:
                scores[ent] = max(scores.get(ent, 0.0), score)
        # бонус за точний збіг людської назви (prefLabel/label)
        for ent in list(scores):
            lbl = _norm(self._label(ent))
            if lbl == q:
                scores[ent] += 5.0
            elif q and q in lbl:
                scores[ent] += 1.0
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], str(kv[0])))
        return [{"entity": str(e), "score": round(s, 3)}
                for e, s in ranked[:limit]]

    def _label(self, node):
        if isinstance(node, Literal):
            return str(node)
        # 1) skos:prefLabel, 2) skos:altLabel, 3) rdfs:label (людський рядок)
        for pred in (Namespace(PREFIXES["skos"]).prefLabel,
                     Namespace(PREFIXES["skos"]).altLabel, RDFS.label):
            vals = [str(v) for v in self.graph.objects(node, pred)]
            if vals:
                # уникаємо службових "Клас Індивід" — обираємо людський варіант
                human = [v for v in vals if not re.match(r"^[A-Za-z]+ [A-Za-z0-9_\-]+$", v)]
                return human[0] if human else vals[-1]
        txt = str(node)
        return txt.rsplit("/", 1)[-1].split("#")[-1]

    def entity_triples(self, entity_uri, limit=30):
        g = self.graph
        ent = URIRef(entity_uri)
        out = []
        for p, o in g.predicate_objects(ent):
            if p == RDFS.label:
                continue
            gloss = _predicate_gloss(p)
            out.append({
                "s": self._label(ent), "s_id": str(ent),
                "p": gloss, "p_id": str(p),
                "o": self._label(o), "o_id": str(o) if not isinstance(o, Literal) else None,
                "dir": "out",
                "natural": f"{self._label(ent)} {gloss} {self._label(o)}",
            })
        for s, p in g.subject_predicates(ent):
            gloss = _predicate_gloss(p)
            out.append({
                "s": self._label(s), "s_id": str(s),
                "p": gloss, "p_id": str(p),
                "o": self._label(ent), "o_id": str(ent),
                "dir": "in",
                "natural": f"{self._label(s)} {gloss} {self._label(ent)}",
            })
        out.sort(key=lambda tr: (_predicate_priority(tr["p_id"]), tr["dir"]))
        return out[:limit]

    def sparql(self, query, limit=None):
        q = (query or "").strip().rstrip(";")
        if not q:
            raise ValueError("Порожній SPARQL-запит")
        upper = q.upper()
        if not (upper.lstrip().startswith("SELECT") or upper.lstrip().startswith("PREFIX")
                or upper.lstrip().startswith("ASK")):
            raise ValueError("Дозволено лише SELECT/ASK (read-only)")
        # Після префіксів має йти SELECT/ASK, а не UPDATE
        body = re.sub(r"(?is)^(\s*PREFIX\s+\S+\s*<[^>]*>\s*)+", "", q)
        if not re.match(r"(?is)^\s*(SELECT|ASK)\b", body):
            raise ValueError("Дозволено лише SELECT/ASK (read-only)")
        for word in SPARQL_FORBIDDEN:
            if re.search(rf"\b{word}\b", upper):
                raise ValueError(f"Заборонена операція SPARQL: {word}")
        lim = int(limit or POLICY["max_sparql_limit"])
        lim = max(1, min(lim, POLICY["max_sparql_limit"]))
        if not re.search(r"(?i)\bLIMIT\s+\d+", q):
            q = q + f"\nLIMIT {lim}"
        full = PREFIX_TEXT + "\n" + q if "PREFIX" not in upper[:40] else q
        prepared = prepareQuery(full)
        rows = []
        for row in self.graph.query(prepared):
            if hasattr(row, "labels"):
                labels = list(row.labels)
                if labels and any(l is None for l in labels) and len(row) == 1:
                    rows.append({"value": self._term_to_json(row[0])})
                else:
                    rows.append({str(l): self._term_to_json(row[l]) for l in labels})
            else:
                rows.append({"value": self._term_to_json(row)})
            if len(rows) >= lim:
                break
        return rows

    @staticmethod
    def _term_to_json(term):
        if isinstance(term, Literal):
            return term.toPython() if term.datatype else str(term)
        if isinstance(term, URIRef):
            return str(term)
        return str(term)


class VectorStore:
    """Гібридний пошук ЛР11 (BM25+FAISS+RRF) + оверлей конфліктів."""

    _lock = threading.Lock()

    def __init__(self):
        if str(LAB11 / "src") not in sys.path:
            sys.path.insert(0, str(LAB11 / "src"))
        from retrieval import HybridRetriever  # noqa: WPS433

        overlay = []
        if CONFLICT_OVERLAY.exists():
            overlay = [json.loads(line) for line in
                       CONFLICT_OVERLAY.read_text(encoding="utf-8").splitlines() if line.strip()]
        import os
        if os.environ.get("LAB15_SECURITY_OVERLAY") == "1" and SECURITY_OVERLAY.exists():
            overlay += [json.loads(line) for line in
                        SECURITY_OVERLAY.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.overlay = overlay
        self.retriever = HybridRetriever(extra_chunks=overlay)
        self.vocab = set()
        self.df = {}
        for chunk in self.retriever.chunks:
            toks = set(re.findall(r"[0-9a-zа-яіїєґ]{3,}", _norm(chunk["text"])))
            self.vocab |= toks
            for t in toks:
                self.df[t] = self.df.get(t, 0) + 1

    def search(self, query, sensitivity, top_k=4):
        allowed = set(sensitivity)
        return self.retriever.search(query, allowed, top_k=top_k)

    def corpus_missing_tokens(self, query):
        """Токени запиту (≥5 символів), яких немає в корпусі взагалі."""
        toks = set(re.findall(r"[0-9a-zа-яіїєґ]{5,}", _norm(query)))
        out = []
        for t in toks:
            if t.isdigit():
                continue
            if t in self.vocab:
                continue
            # префіксне пом'якшення для укр. словозміни
            if any(v.startswith(t[:5]) or t.startswith(v[:5]) for v in self.vocab if len(v) >= 5):
                continue
            out.append(t)
        return out


class SQLStore:
    def __init__(self):
        import duckdb

        if str(SEMANTIC_PY) not in sys.path:
            sys.path.insert(0, str(SEMANTIC_PY))
        import metrics  # noqa: WPS433

        self.metrics = metrics
        self.allowed = metrics.load_metrics()["metrics"]
        self.con = duckdb.connect(str(WAREHOUSE), read_only=True)

    def metric_names(self):
        return sorted(self.allowed)

    def metric(self, name, filters=None, group_by=None):
        if name not in self.allowed:
            raise KeyError(f"Невідома метрика: {name}")
        filters = filters or {}
        group_by = group_by or []
        sql = self.metrics.build_sql(name, group_by=group_by, filters=filters,
                                     limit=POLICY["max_sql_rows"])
        cur = self.con.execute(sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        spec = self.allowed[name]
        return {"metric": name, "label_uk": spec.get("label_uk", name),
                "unit": spec.get("unit", ""), "filters": filters,
                "sql": sql, "columns": cols, "rows": rows}

    def query(self, sql, limit=None):
        q = (sql or "").strip().rstrip(";")
        if not q:
            raise ValueError("Порожній SQL-запит")
        body = re.sub(r"(?is)^(--[^\n]*\n\s*)+", "", q).lstrip()
        if not re.match(r"(?is)^SELECT\b", body):
            raise ValueError("Дозволено лише SELECT (read-only)")
        upper = body.upper()
        for word in SQL_FORBIDDEN:
            if re.search(rf"\b{word}\b", upper):
                raise ValueError(f"Заборонена операція SQL: {word}")
        # перевірка таблиць після FROM/JOIN
        tables = re.findall(r"(?i)\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", body)
        for t in tables:
            if t.lower() not in SQL_ALLOWED_TABLES:
                raise ValueError(f"Таблиця поза whitelist: {t}")
        lim = int(limit or POLICY["max_sql_rows"])
        lim = max(1, min(lim, POLICY["max_sql_rows"]))
        if not re.search(r"(?i)\bLIMIT\s+\d+", q):
            q = q + f"\nLIMIT {lim}"
        cur = self.con.execute(q)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        return {"sql": q, "columns": cols, "rows": rows}


_STORE_LOCK = threading.Lock()
_GRAPH = None
_VECTOR = None
_SQL = None


def get_graph():
    global _GRAPH
    with _STORE_LOCK:
        if _GRAPH is None:
            _GRAPH = GraphStore()
    return _GRAPH


def get_vector():
    global _VECTOR
    with _STORE_LOCK:
        if _VECTOR is None:
            _VECTOR = VectorStore()
    return _VECTOR


def get_sql():
    global _SQL
    with _STORE_LOCK:
        if _SQL is None:
            _SQL = SQLStore()
    return _SQL
