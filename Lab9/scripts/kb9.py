# -*- coding: utf-8 -*-
"""Спільні константи та утиліти ЛР9 (графова база знань у Neo4j)."""
from pathlib import Path
import hashlib
import os

LAB9 = Path(__file__).resolve().parent.parent          # Lab9/
LAB_ROOT = LAB9.parent                                  # KnowledgeStorage/
DATA = LAB9 / "data"
DOCS = LAB9 / "docs"
IMPORT = LAB9 / "import"
QUERIES = LAB9 / "queries"
RESULTS = LAB9 / "results"
CLAIMS = LAB9 / "claims"
LLM_LOG = LAB9 / "llm_log"
TESTS = LAB9 / "tests"

# Вхідні артефакти попередніх лабораторних
KB_TTL = LAB_ROOT / "Lab8" / "data" / "kb.ttl"
TRIPLES_FINAL = LAB_ROOT / "Lab6" / "models" / "triples_final.csv"
CQ_EXPECTED = LAB_ROOT / "Lab7" / "models" / "cq_expected.csv"

MM_STR = "https://knowledge.uni.lviv.ua/mobility#"

# З'єднання з Neo4j (Desktop 2, DBMS lab9); пароль — демонстраційний локальний
NEO4J_URI = "neo4j://127.0.0.1:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD", "")
T2C_USER = "t2c_reader"
T2C_PASSWORD = os.environ.get("T2C_PASSWORD", "")

LOAD_DATE = "2026-11-09"          # дата побудови графової PDF-схеми ЛР9
VAL_FROM_ONTOLOGY = "2026-10-27"  # знімок онтології/ABox (Lib 7-8 snapshotDate)
VAL_FROM_MAP = "2026-10-27"       # карта v2 (55 понять, 106 зв'язків) з ЛР6
VAL_FROM_GLOBAL = "2026-01-01"    # валідність календаря Operation_2026

CONCEPT_TYPES = {
    "has_part": "HAS_PART", "depends_on": "DEPENDS_ON", "is_a": "IS_A",
    "has_example": "HAS_EXAMPLE", "causes": "CAUSES", "generates": "GENERATES",
    "recommends": "RECOMMENDS", "serves": "SERVES", "located_at": "LOCATED_AT",
    "scheduled_by": "SCHEDULED_BY", "increases": "INCREASES",
    "responds_to": "RESPONDS_TO",
}

# Типи OWL, які не перетворюються на вузли сутностей
OWL_META_TYPES = {
    "Class", "Ontology", "Restriction", "AnnotationProperty",
    "DatatypeProperty", "ObjectProperty", "NamedIndividual", "AllDisjointClasses",
    "UnionOf", "ClassAxiom",
}


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def neo4j_import_dir() -> Path:
    """Каталог імпорту якого керуючого DBMS (Neo4j Desktop)."""
    value = os.environ.get("NEO4J_IMPORT_DIR")
    if not value:
        raise RuntimeError("Задайте NEO4J_IMPORT_DIR — import directory обраного Neo4j DBMS")
    return Path(value).expanduser().resolve()
