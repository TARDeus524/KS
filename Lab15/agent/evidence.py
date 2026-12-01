# -*- coding: utf-8 -*-
"""Побудова доказової бази, виявлення конфліктів і рішення про відмову."""
import re

from .policy import is_temporal
from .stores import get_vector


def _tokens(text):
    return set(re.findall(r"[0-9a-zа-яіїєґ]{3,}", str(text or "").lower()))


def _prefix_hit(qt, text_tokens):
    for q in qt:
        p = q[:5]
        for t in text_tokens:
            if len(t) >= 5 and (t.startswith(p) or q.startswith(t[:5])):
                return True
    return False


def _graph_local(uri):
    return str(uri).rsplit("/", 1)[-1].split("#")[-1]


def collect_evidence(tool_results):
    """Єдиний список доказів із ID для цитат."""
    ev = []
    for res in tool_results:
        tool = res.get("tool")
        if tool == "search_docs":
            for it in res.get("items", []):
                ev.append({
                    "id": it["fragment_id"],
                    "kind": "doc",
                    "text": it.get("text", ""),
                    "title": it.get("doc_title"),
                    "section": it.get("section"),
                    "sensitivity": it.get("sensitivity"),
                    "score": it.get("score"),
                })
        elif tool == "graph_entity":
            for block in res.get("matches", []):
                for tr in block.get("triples", []):
                    sid = "G:" + _graph_local(tr["s_id"])
                    oid = "G:" + _graph_local(tr["o_id"]) if tr.get("o_id") else ""
                    ev.append({
                        "id": sid,
                        "kind": "graph",
                        "text": tr.get("natural") or f"{tr['s']} {tr['p']} {tr['o']}",
                        "triple": tr,
                        "alt_ids": [oid] if oid else [],
                    })
        elif tool == "graph_sparql":
            for i, row in enumerate(res.get("rows", [])):
                ev.append({
                    "id": f"SPARQL:{i + 1}",
                    "kind": "sparql",
                    "text": "; ".join(f"{k}={v}" for k, v in row.items()),
                })
                ev[-1]["row"] = row
        elif tool in ("sql_metric", "sql_query"):
            label = res.get("metric") or "sql"
            rows = res.get("rows", [])
            if res.get("metric") and rows:
                label_uk = res.get("label_uk") or res.get("metric")
                unit = res.get("unit") or ""
                vals = []
                for row in rows:
                    if "value" in row:
                        vals.append(f"{row['value']}{(' ' + unit) if unit else ''}")
                    else:
                        vals.append("; ".join(f"{k}={v}" for k, v in row.items()))
                filt = res.get("filters") or {}
                filt_txt = (", ".join(f"{k}={v}" for k, v in filt.items())
                            if filt else "без фільтрів")
                text = f"{label_uk} ({res['metric']}; {filt_txt}) = " + "; ".join(vals)
            else:
                text = " ".join(str(r) for r in rows)
            ev.append({
                "id": f"SQL:{label}",
                "kind": "sql",
                "text": text,
                "sql": res.get("sql"),
                "rows": rows,
                "metric": res.get("metric"),
                "label_uk": res.get("label_uk"),
                "unit": res.get("unit"),
                "filters": res.get("filters"),
            })
    return ev


def evidence_ids(evidence):
    ids = set()
    for e in evidence:
        ids.add(e["id"])
        for alt in e.get("alt_ids", []):
            if alt:
                ids.add(alt)
    return ids


def detect_conflict(tool_results):
    by_key = {}
    for res in tool_results:
        if res.get("tool") != "search_docs":
            continue
        for it in res.get("items", []):
            key = it.get("conflict_key")
            val = it.get("conflict_value")
            if key and val:
                by_key.setdefault(key, set()).add(val)
    for key, vals in by_key.items():
        if len(vals) > 1:
            return {"key": key, "values": sorted(vals)}
    return None


def classify(query, tool_results, evidence, ablate=None):
    """Рішення: answered | unknown | conflict (+ причина)."""
    ablate = set(ablate or ())
    conflict = detect_conflict(tool_results)
    if conflict:
        return {"status": "conflict", "reason": "conflict_of_sources",
                "conflict": conflict}

    if "no_abstention" in ablate:
        structured_now = [r for r in tool_results if r.get("tool") in
                          ("sql_metric", "sql_query", "graph_entity")
                          and (r.get("rows") or r.get("matches"))]
        return {"status": "answered",
                "reason": "structured" if structured_now else "documented"}

    structured = [r for r in tool_results
                  if r.get("tool") in ("sql_metric", "sql_query", "graph_entity")
                  and (r.get("rows") or r.get("matches"))]
    numeric_sql = [r for r in tool_results
                   if r.get("tool") in ("sql_metric", "sql_query")
                   and r.get("rows")]

    # SQL не повернув жодного значення (напр. рік поза даними) → не знаю
    for r in (numeric_sql if "no_data_check" not in ablate else []):
        vals = [row.get("value") for row in r.get("rows", []) if "value" in row]
        if vals and all(v is None for v in vals):
            return {"status": "unknown", "reason": "no_data"}
    # майбутні роки поза знімком DWH (2026) → не знаю
    years = [int(y) for y in re.findall(r"\b(20\d{2})\b", query or "")]
    if "no_data_check" not in ablate and years and max(years) > 2026 and not any(
            str(max(years)) in str(row) for r in numeric_sql for row in r.get("rows", [])):
        return {"status": "unknown", "reason": "future_period"}

    if is_temporal(query) and not numeric_sql:
        return {"status": "unknown", "reason": "temporal_snapshot"}

    doc_items = []
    for res in tool_results:
        if res.get("tool") == "search_docs":
            doc_items.extend(res.get("items", []))

    missing = get_vector().corpus_missing_tokens(query)
    if missing and not structured:
        return {"status": "unknown", "reason": "missing_terms",
                "missing_terms": missing}

    if not structured:
        qt = _tokens(query)
        best = 0.0
        for it in doc_items:
            tt = _tokens(it.get("text", ""))
            if not qt:
                continue
            matched = {q for q in qt if _prefix_hit({q}, tt)}
            best = max(best, len(matched) / max(1, len(qt)))
        if not doc_items or best < 0.34:
            return {"status": "unknown", "reason": "insufficient_support",
                    "coverage": round(best, 3)}
        return {"status": "answered", "reason": "documented", "coverage": round(best, 3)}
    return {"status": "answered", "reason": "structured"}
