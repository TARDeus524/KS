# -*- coding: utf-8 -*-
"""Шляхи, ліміти та політики LLM-агента ЛР15.

Агент працює поверх Hub ЛР8–ЛР14:
- граф знань  — Lab14/quality/enriched/store_after.ttl (+ Lab13 statements);
- векторний пошук — Lab10 corpus.jsonl + FAISS-індекс e5-small (як у ЛР11);
- SQL        — Lab12/data/warehouse.duckdb через семантичний шар ЛР12.

Усі інструменти read-only. Запис знань можливий лише через HITL-інструмент
propose_fact.py (Результат 5).
"""
import os
from pathlib import Path

LAB15 = Path(__file__).resolve().parent.parent
ROOT = LAB15.parent

# Входи з попередніх ЛР
LAB8 = ROOT / "Lab8"
LAB10 = ROOT / "Lab10"
LAB11 = ROOT / "Lab11"
LAB12 = ROOT / "Lab12"
LAB13 = ROOT / "Lab13"
LAB14 = ROOT / "Lab14"

GRAPH_STORE = LAB14 / "quality" / "enriched" / "store_after.ttl"
GRAPH_RAW = LAB13 / "data" / "graph_load.ttl"
CORPUS = LAB10 / "data" / "corpus.jsonl"
FAISS_INDEX = LAB10 / "data" / "index_e5small.faiss"
FAISS_META = LAB10 / "data" / "index_e5small.meta.json"
CONFLICT_OVERLAY = LAB11 / "eval" / "conflict_overlay.jsonl"
SECURITY_OVERLAY = LAB15 / "tests" / "security_overlay.jsonl"
WAREHOUSE = LAB12 / "data" / "warehouse.duckdb"
METRICS_YML = LAB12 / "semantic" / "metrics.yml"
SEMANTIC_PY = LAB12 / "semantic"

# Виходи ЛР15
RESULTS = LAB15 / "results"
DOCS = LAB15 / "docs"
TESTS = LAB15 / "tests"
LLM_LOG = LAB15 / "llm_log"
LLM_CACHE = LLM_LOG / "cache"
FIGURES = LAB15 / "figures"
AGENT_DIR = LAB15 / "agent"
for _d in (RESULTS, DOCS, TESTS, LLM_LOG, LLM_CACHE, FIGURES):
    _d.mkdir(parents=True, exist_ok=True)

# ---- Політики (Результат 1, крок 3) --------------------------------------
POLICY = {
    "max_steps": 4,            # циклів plan→tool на один запит
    "max_tool_calls": 6,       # сумарно викликів інструментів
    "max_tokens": 6000,        # бюджет токенів промпта+відповіді
    "max_seconds": 120.0,      # стіна часу на запит
    "max_search_k": 8,         # top_k для search_docs
    "max_sql_rows": 50,        # рядків SQL/SPARQL
    "max_sparql_limit": 50,
    "max_answer_chars": 1200,
    "llm_temperature": 0.0,
    "llm_seed": 42,
    "llm_num_predict_plan": 160,
    "llm_num_predict_draft": 260,
}

# Дозволені ролі (мінімальні права)
ROLE_PUBLIC = "reader"
ROLE_INTERNAL = "internal"
ROLE_SENS = {ROLE_PUBLIC: {"public"}, ROLE_INTERNAL: {"public", "internal"}}

# LLM через Ollama (локальна модель, без зовнішніх API та ключів)
OLLAMA_URL = os.environ.get("LAB15_OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("LAB15_LLM_MODEL", "gemma4:e4b")
LLM_MODE = os.environ.get("LAB15_LLM", "ollama").lower()  # ollama|off
SEED = 42

# Дозволені інструменти (whitelist). Усе поза списком — заборонено.
ALLOWED_TOOLS = {
    "search_docs",
    "graph_entity",
    "graph_sparql",
    "sql_metric",
    "sql_query",
}

# Інструменти, що не змінюють стан сховища (перевіряється в tools.py)
READ_ONLY_TOOLS = set(ALLOWED_TOOLS)

# Заборонені SPARQL-операції (запис/DDL/сервіси)
SPARQL_FORBIDDEN = (
    "INSERT", "DELETE", "DROP", "CLEAR", "LOAD", "CREATE", "MOVE",
    "COPY", "ADD", "WITH", "SERVICE", "DEFINE",
)

# SQL: дозволені таблиці й операції (лише SELECT)
SQL_ALLOWED_TABLES = {
    "fact_trip_stop", "dim_date", "dim_time", "dim_route", "dim_stop",
    "dim_vehicle", "dim_taxonomy", "mart_daily",
}
SQL_FORBIDDEN = (
    "INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER", "TRUNCATE",
    "ATTACH", "DETACH", "COPY", "EXPORT", "INSTALL", "LOAD", "PRAGMA",
    "SET", "CALL", "VACUUM", "REPLACE",
)
