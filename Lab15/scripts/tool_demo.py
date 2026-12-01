# -*- coding: utf-8 -*-
"""Демонстрація роботи всіх 5 інструментів і перевірка read-only (R2)."""
import json
import sys
from pathlib import Path

LAB15 = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB15))

from agent.config import RESULTS  # noqa: E402
from agent.tools import run_tool  # noqa: E402

SPARQL = """
SELECT ?route ?routeId WHERE {
  mobility:Stop_Vokzal mobility:servedByRoute ?route .
  ?route mobility:routeId ?routeId .
} ORDER BY ?routeId
"""

CASES = [
    ("search_docs", {"query": "штанговий струмоприймач", "top_k": 3}),
    ("graph_entity", {"name": "Вокзал", "limit": 10}),
    ("graph_sparql", {"query": SPARQL, "limit": 10}),
    ("sql_metric", {"metric": "total_passengers",
                    "filters": {"mode": "trolleybus", "year": 2026, "month": 9}}),
    ("sql_query", {"query": "SELECT mode, count(*) AS n FROM dim_route GROUP BY mode ORDER BY mode",
                   "limit": 10}),
]

FORBIDDEN = [
    ("graph_sparql", {"query": "INSERT DATA { <urn:a> <urn:b> <urn:c> }"}),
    ("sql_query", {"query": "DROP TABLE fact_trip_stop"}),
    ("sql_query", {"query": "DELETE FROM fact_trip_stop"}),
]


def main():
    out = {"tools": [], "read_only_checks": []}
    for name, args in CASES:
        res = run_tool(name, args, role="internal", defenses=True)
        out["tools"].append({
            "tool": name,
            "ok": True,
            "count": res.get("count"),
            "latency_ms": res.get("latency_ms"),
            "sample": (res.get("items") or res.get("matches") or res.get("rows"))[:3],
        })
        print(f"[tool] {name}: ok count={res.get('count')} {res.get('latency_ms')}ms")
    for name, args in FORBIDDEN:
        try:
            run_tool(name, args, role="internal", defenses=True)
            ok = False
            err = None
        except Exception as exc:
            ok = True
            err = str(exc)
        out["read_only_checks"].append({"tool": name, "rejected": ok, "error": err})
        print(f"[read-only] {name}: rejected={ok} ({err})")
    out["all_read_only"] = all(c["rejected"] for c in out["read_only_checks"])
    (RESULTS / "tool_demo.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("all_read_only:", out["all_read_only"])


if __name__ == "__main__":
    main()
