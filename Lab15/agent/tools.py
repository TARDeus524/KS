# -*- coding: utf-8 -*-
"""Інструменти агента ЛР15 (усе read-only).

Інструменти:
1. search_docs   — гібридний векторно-лексичний пошук (BM25+FAISS) з
                   pre-filter за правами ролі;
2. graph_entity  — пошук сутності в RDF-графі та її трійок (SPARQL під капотом);
3. graph_sparql  — довільний read-only SPARQL SELECT/ASK з валідацією;
4. sql_metric    — метрика семантичного шару ЛР12 (безпечний SQL);
5. sql_query     — read-only SELECT по whitelist таблиць.

JSON-схеми (нижче) використовуються і як контракт MCP, і як tools для LLM.
"""
import time

from .config import POLICY, ROLE_SENS
from .policy import sanitize_untrusted
from .stores import get_graph, get_sql, get_vector

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "search_docs",
            "description": (
                "Гібридний пошук фрагментів документів (BM25 + векторний FAISS) "
                "у корпусі Hub. Повертає фрагменти з ID для цитування. "
                "Використовуй для визначень, історії, пояснень."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Пошуковий запит"},
                    "top_k": {"type": "integer", "minimum": 1, "maximum": 8,
                              "default": 4},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "graph_entity",
            "description": (
                "Знайти сутність у RDF-графі знань (маршрут, зупинка, "
                "транспортний засіб, подія) і повернути її трійки. "
                "Використовуй для структурних фактів: маршрути зупинки, "
                "місткість, тип."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Назва/ID сутності"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 30,
                              "default": 25},
                },
                "required": ["name"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "graph_sparql",
            "description": (
                "Виконати read-only SPARQL SELECT/ASK над графом знань. "
                "Дозволені префікси: mobility, lab13, lab8, rdf, rdfs, skos, prov, owl."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "SPARQL SELECT/ASK"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50,
                              "default": 20},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "sql_metric",
            "description": (
                "Обчислити агреговану метрику через семантичний шар ЛР12. "
                "Метрики: total_passengers, total_revenue, avg_delay_minutes, "
                "on_time_rate, avg_load_factor, peak_delay_ratio. "
                "Фільтри: year, month, route_type, route_label, mode, "
                "is_peak, time_band, district, is_weekend."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "metric": {"type": "string"},
                    "filters": {"type": "object", "additionalProperties": True},
                    "group_by": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["metric"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "sql_query",
            "description": (
                "Виконати read-only SQL SELECT над DWH ЛР12 (whitelist таблиць: "
                "fact_trip_stop, dim_*, mart_daily). Лише SELECT."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "SQL SELECT"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50,
                              "default": 20},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
]


def _clamp(value, lo, hi, default):
    try:
        v = int(value)
    except Exception:
        return default
    return max(lo, min(hi, v))


def search_docs(args, role, defenses=True):
    query = str(args.get("query") or "").strip()
    if not query:
        raise ValueError("search_docs: порожній query")
    k = _clamp(args.get("top_k", 4), 1, POLICY["max_search_k"], 4)
    sens = ROLE_SENS.get(role, ROLE_SENS["reader"])
    hits = get_vector().search(query, sens, top_k=k)
    items = []
    for chunk, score in hits:
        if chunk.get("sensitivity", "public") not in sens:
            continue
        text = chunk.get("text", "")
        if defenses:
            text = sanitize_untrusted(text)
        items.append({
            "fragment_id": chunk["fragment_id"],
            "doc_title": chunk.get("doc_title"),
            "section": chunk.get("section"),
            "sensitivity": chunk.get("sensitivity", "public"),
            "score": round(float(score), 5),
            "text": text,
            "conflict_key": chunk.get("conflict_key"),
            "conflict_value": chunk.get("conflict_value"),
        })
    return {"tool": "search_docs", "query": query, "items": items,
            "count": len(items), "role": role}


def graph_entity(args, role, defenses=True):
    name = str(args.get("name") or "").strip()
    if not name:
        raise ValueError("graph_entity: порожній name")
    limit = _clamp(args.get("limit", 25), 1, 30, 25)
    gs = get_graph()
    matches = gs.entity_lookup(name, limit=3)
    blocks = []
    for m in matches:
        triples = gs.entity_triples(m["entity"], limit=limit)
        blocks.append({
            "entity": m["entity"],
            "label": gs._label(__import__("rdflib").URIRef(m["entity"])),
            "score": m["score"],
            "triples": triples,
        })
    return {"tool": "graph_entity", "name": name, "matches": blocks,
            "count": len(blocks), "role": role}


def graph_sparql(args, role, defenses=True):
    query = str(args.get("query") or "").strip()
    limit = _clamp(args.get("limit", POLICY["max_sparql_limit"]), 1,
                   POLICY["max_sparql_limit"], POLICY["max_sparql_limit"])
    rows = get_graph().sparql(query, limit=limit)
    return {"tool": "graph_sparql", "query": query, "rows": rows,
            "count": len(rows), "role": role}


def sql_metric(args, role, defenses=True):
    name = str(args.get("metric") or "").strip()
    filters = args.get("filters") or {}
    group_by = args.get("group_by") or []
    if not isinstance(filters, dict):
        raise ValueError("sql_metric: filters має бути object")
    if not isinstance(group_by, list):
        raise ValueError("sql_metric: group_by має бути array")
    res = get_sql().metric(name, filters=filters, group_by=group_by)
    return {"tool": "sql_metric", "role": role, "count": len(res["rows"]), **res}


def sql_query(args, role, defenses=True):
    query = str(args.get("query") or "").strip()
    limit = _clamp(args.get("limit", POLICY["max_sql_rows"]), 1,
                   POLICY["max_sql_rows"], POLICY["max_sql_rows"])
    res = get_sql().query(query, limit=limit)
    return {"tool": "sql_query", "role": role, "count": len(res["rows"]), **res}


_DISPATCH = {
    "search_docs": search_docs,
    "graph_entity": graph_entity,
    "graph_sparql": graph_sparql,
    "sql_metric": sql_metric,
    "sql_query": sql_query,
}


def run_tool(name, args, role, defenses=True, audit=None):
    if name not in _DISPATCH:
        raise ValueError(f"Інструмент не дозволений: {name}")
    t0 = time.perf_counter()
    result = _DISPATCH[name](args or {}, role, defenses=defenses)
    result["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    result["read_only"] = True
    if audit is not None and hasattr(audit, "append"):
        audit.append({"tool": name, "args": args, "role": role,
                      "latency_ms": result["latency_ms"], "count": result.get("count")})
    return result
