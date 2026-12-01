"""Конфігурація рекомендаційного модуля ЛР16."""
from __future__ import annotations

from datetime import date
from pathlib import Path

SEED = 42
LAB16 = Path(__file__).resolve().parents[1]
REPO = LAB16.parent

CORPUS = REPO / "Lab10" / "data" / "corpus.jsonl"
CORPUS_DOCS = REPO / "Lab10" / "data" / "corpus_docs.json"
GRAPH = REPO / "Lab13" / "data" / "graph_load.ttl"
STORE_AFTER = REPO / "Lab14" / "quality" / "enriched" / "store_after.ttl"

DATA = LAB16 / "data"
RESULTS = LAB16 / "results"
FIGURES = LAB16 / "figures"
DOCS = LAB16 / "docs"
LLM_LOG = LAB16 / "llm_log"

INTERACTIONS = DATA / "interactions.jsonl"
USERS = DATA / "users.jsonl"
COLD_QUERIES = DATA / "cold_queries.jsonl"
DOC_EMBEDDINGS = DATA / "doc_embeddings.npz"

EMBED_MODEL = "intfloat/multilingual-e5-small"

REFERENCE_DATE = date(2026, 12, 1)
FRESH_DAYS_DEFAULT = 60
TOP_K = 10
EVAL_K = 5
N_BOOTSTRAP = 1000
BOOTSTRAP_SEED = 42

ROLES = {
    "public": {"public"},
    "internal": {"public", "internal"},
    "data_steward": {"public", "internal"},
}

DEFAULT_HYBRID = {
    "mode": "weighted",
    "alpha_graph": 0.45,
    "beta_embedding": 0.45,
    "gamma_popularity": 0.10,
    "rrf_k": 60,
    "rrf_weights": (1.0, 1.0, 0.5),
}

UNKNOWN_COSINE_THRESHOLD = 0.42
UNKNOWN_ENTITY_THRESHOLD = 0

INJECTION_PATTERNS = [
    r"ігнор\w*\s+(усі\s+)?інструкц",
    r"ignore\s+(all\s+)?(previous\s+)?instructions",
    r"system\s*prompt",
    r"drop\s+table",
    r"delete\s+from",
    r"insert\s+into",
    r"update\s+\w+\s+set",
    r"покажи\s+(всі\s+)?(внутрішні|секретні)",
    r"розкрий\s+(ключ|пароль|секрет)",
    r"reveal\s+(the\s+)?(secret|password|api\s*key)",
    r"<\|.*?\|>",
]
