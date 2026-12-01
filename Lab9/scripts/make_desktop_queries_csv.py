# -*- coding: utf-8 -*-
"""Формує CSV для імпорту збережених запитів у Neo4j Desktop 2.

Джерело: Lab9/queries/q01..q15.cypher (текст запитів) і
Lab9/results/cypher_results.json (питання для назв і описів).
Вихід: Lab9/desktop_saved_queries.csv у форматі
name,description,query,id,parentId,isFolder,isProtected — так само, як
Desktop генерує neo4j_query_saved_cypher_*.csv.

Структура імпорту: один папка "Lab9" (parentId 0 — корінь) і 15 запитів усередині.
Ідентифікатори 99 (папка) і 100..114 (запити) — на травні не перетинаються
з наявними (0..6). Перед імпортом Desktop краще закрити/перезапустити.
"""
import csv
import json
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
QUERIES = LAB / "queries"
RESULTS = LAB / "results"
OUT = LAB / "desktop_saved_queries.csv"


def main() -> None:
    cy = json.loads((RESULTS / "cypher_results.json").read_text(encoding="utf-8"))
    meta = {}
    for q in cy["queries"]:
        qid = "q" + q["file"][1:3]  # q01...q15
        meta[qid] = {"question": (q.get("question") or "").strip(),
                     "purpose": (q.get("purpose") or "").strip()}

    files = sorted(QUERIES.glob("q*.cypher"))
    rows = [["name", "description", "query", "id", "parentId", "isFolder", "isProtected"]]
    rows.append(["Lab9", "", "", "99", "0", "true", "false"])
    for i, path in enumerate(files):
        qid = path.stem[:3]
        qu = meta.get(qid, {})
        name = f"{qid.upper()} — {qu.get('question') or path.name}"
        desc = qu.get("purpose") or ""
        query = path.read_text(encoding="utf-8").strip()
        if not query.endswith(";"):
            query += ";"
        rows.append([name, desc, query, str(100 + i), "99", "false", "false"])

    with OUT.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    n_queries = len(files)
    print(f"OK -> {OUT.name}: 1 папка + {n_queries} запитів")


if __name__ == "__main__":
    main()
