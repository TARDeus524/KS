# -*- coding: utf-8 -*-
"""Спільні шляхи, завантажувачі та нормалізація для ЛР14.

Входи: RDF-сховище ЛР8 (Lab8/data/kb.ttl), граф витягу ЛР13
(Lab13/data/graph_load.ttl), DWH ЛР12 (data/*.parquet), корпус і RAG ЛР11.
"""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from pathlib import Path

import rdflib
from rdflib import RDF, RDFS, OWL, Namespace

LAB14 = Path(__file__).resolve().parent.parent
ROOT = LAB14.parent
LAB8 = ROOT / "Lab8"
LAB10 = ROOT / "Lab10"
LAB11 = ROOT / "Lab11"
LAB12 = ROOT / "Lab12"
LAB13 = ROOT / "Lab13"

DATA = LAB14 / "data"
QUALITY = LAB14 / "quality"
RESULTS = LAB14 / "results"
DOCS = LAB14 / "docs"
FIGURES = DOCS / "figures"
LLM_LOG = LAB14 / "llm_log"
CLAIMS = LAB14 / "claims"
TESTS = QUALITY / "tests"
CI = QUALITY / "ci"
ENRICHED = QUALITY / "enriched"

for _d in (DATA, QUALITY, RESULTS, DOCS, FIGURES, LLM_LOG, CLAIMS, TESTS, CI, ENRICHED):
    _d.mkdir(parents=True, exist_ok=True)

MM = Namespace("https://knowledge.uni.lviv.ua/mobility#")
L13 = Namespace("https://knowledge.uni.lviv.ua/lab13/")
EX = Namespace("https://knowledge.uni.lviv.ua/lab13/entity/")
PROV = Namespace("http://www.w3.org/ns/prov#")
DCT = Namespace("http://purl.org/dc/terms/")
SKOS = Namespace("http://www.w3.org/2004/02/skos/core#")
SCHEMA = Namespace("https://schema.org/")

SEED = 42
BASELINE_VERSION = "lab14-baseline-1.0.0"
AFTER_VERSION = "lab14-after-1.0.0"
TODAY = "2026-11-30"

META_TYPES = {
    OWL.Class,
    OWL.ObjectProperty,
    OWL.DatatypeProperty,
    OWL.FunctionalProperty,
    OWL.Restriction,
    OWL.AllDisjointClasses,
    OWL.Ontology,
    OWL.TransitiveProperty,
    OWL.SymmetricProperty,
    OWL.NamedIndividual,
}

NAME_PROPS = [
    MM.stopName,
    MM.agencyName,
    MM.personName,
    MM.datasetName,
    MM.vehicleId,
    MM.routeId,
]


def write_json(path: Path, obj) -> None:
    Path(path).write_text(
        json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_jsonl(path: Path, rows) -> None:
    with Path(path).open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_jsonl(path: Path):
    rows = []
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def read_csv(path: Path):
    with Path(path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows, fieldnames) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow(row)


def local(term) -> str:
    s = str(term)
    if "#" in s:
        return s.rsplit("#", 1)[1]
    return s.rstrip("/").rsplit("/", 1)[-1]


def norm_text(text: str) -> str:
    """Нормалізація для порівняння рядків: регістр, діакритика, пунктуація."""
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = t.replace("’", "'").replace("ʼ", "'").replace("`", "'")
    t = t.replace("ё", "е").replace("ъ", "ь")
    t = re.sub(r"[«»\"“”„]", " ", t)
    t = re.sub(r"[^\wа-яіїєґ'’\s\-]", " ", t, flags=re.UNICODE)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def norm_slug(text: str) -> str:
    t = norm_text(text)
    t = t.replace("'", "").replace("’", "")
    return re.sub(r"\s+", "-", t)


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[0-9a-zа-яіїєґ']+", norm_text(text)) if t]


STOPWORDS = {
    "маршрут",
    "маршрутний",
    "зупинка",
    "зупинки",
    "трамвай",
    "трамвайний",
    "тролейбус",
    "тролейбусний",
    "автобус",
    "автобусний",
    "львів",
    "львові",
    "львівський",
    "місто",
    "міста",
    "номер",
    "№",
    "пл",
    "площа",
    "вул",
    "вулиця",
    "проспект",
    "просп",
    "лкп",
    "кп",
}


def content_tokens(text: str) -> list[str]:
    return [t for t in tokens(text) if t not in STOPWORDS]


# ---------- Lab8 ----------


def load_lab8_graph() -> rdflib.Graph:
    g = rdflib.Graph()
    g.parse(LAB8 / "data" / "kb.ttl")
    return g


def lab8_individuals(g: rdflib.Graph):
    out = {}
    for s in set(g.subjects(RDF.type, None)):
        if not str(s).startswith(str(MM)):
            continue
        types = set(g.objects(s, RDF.type))
        if types & META_TYPES:
            continue
        out[s] = types
    return out


def lab8_label(g: rdflib.Graph, s) -> str | None:
    for p in [RDFS.label, *NAME_PROPS]:
        for o in g.objects(s, p):
            if isinstance(o, rdflib.Literal) and str(o).strip():
                return str(o).strip()
    return None


def lab8_attr(g: rdflib.Graph, s):
    attrs = {}
    for p, o in g.predicate_objects(s):
        if p in (RDF.type, RDFS.label, RDFS.comment):
            continue
        if isinstance(o, rdflib.Literal):
            attrs[local(p)] = str(o)
        else:
            attrs.setdefault(local(p), []).append(local(o))
    return attrs


# ---------- Lab13 ----------


def load_lab13_graph() -> rdflib.Graph:
    g = rdflib.Graph()
    g.parse(LAB13 / "data" / "graph_load.ttl")
    return g


def lab13_statements(g: rdflib.Graph):
    rows = []
    for st in g.subjects(RDF.type, RDF.Statement):
        rows.append(
            {
                "stmt": str(st),
                "subject": str(g.value(st, RDF.subject)),
                "predicate": str(g.value(st, RDF.predicate)),
                "object": str(g.value(st, RDF.object)),
                "doc": str(g.value(st, PROV.wasDerivedFrom)),
                "evidence": str(g.value(st, L13.evidence) or ""),
                "offset": str(g.value(st, L13.offset) or ""),
                "confidence": str(g.value(st, L13.confidence) or ""),
                "method": str(g.value(st, L13.method) or ""),
                "validated": str(g.value(st, L13.validatedByGold) or "").lower()
                == "true",
            }
        )
    return rows


def lab13_entity_type(name: str) -> str:
    prefix = name.split("-", 1)[0]
    return {
        "route": "route",
        "stop": "stop",
        "street": "street",
        "agency": "agency",
        "vehicle": "vehicle",
        "event": "event",
        "dataset": "dataset",
        "network": "network",
        "infrastructure": "infrastructure",
        "passenger": "passenger",
        "ticket": "ticket",
        "trip": "trip",
        "delay": "delay",
    }.get(prefix, "other")


def lab13_entity_label(name: str) -> str:
    """Людська підпис для slug-імені ЛР13."""
    raw = name.split("-", 1)[1] if "-" in name else name
    return raw.replace("-", " ").strip().capitalize()


# ---------- Lab12 ----------


def load_lab12_dims():
    import pandas as pd

    out = {}
    for name in ["stop", "route", "vehicle", "date", "taxonomy"]:
        path = LAB12 / "data" / f"dim_{name}.parquet"
        if path.exists():
            out[name] = pd.read_parquet(path)
    return out


def lab12_current(df, id_col: str):
    if "is_current" in df.columns:
        return df[df["is_current"] == True].copy()
    if id_col in df.columns:
        return df.drop_duplicates(subset=[id_col], keep="last").copy()
    return df.copy()


# ---------- Corpus / RAG ----------


def load_corpus():
    return load_jsonl(LAB10 / "data" / "corpus.jsonl")


def strip_iri(iri: str) -> str:
    return iri.rstrip("/").rsplit("/", 1)[-1]


def doc_to_fragments(corpus):
    by_doc = {}
    for row in corpus:
        by_doc.setdefault(row["doc_id"], []).append(row)
    return by_doc


# ---------- Транслітерація укр→лат для порівняння slug-ів ЛР13 ----------
_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e",
    "є": "ye", "ж": "zh", "з": "z", "и": "y", "і": "i", "ї": "yi", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch",
    "ш": "sh", "щ": "shch", "ь": "", "ю": "yu", "я": "ya", "'": "", "’": "",
}


def translit_uk(text: str) -> str:
    t = norm_text(text)
    return "".join(_TRANSLIT.get(ch, ch) for ch in t)


def norm_variants(text: str) -> list[str]:
    """Кілька нормалізованих форм для порівняння рядків різних джерел."""
    out = [norm_text(text), translit_uk(text)]
    return list(dict.fromkeys([x for x in out if x]))
