# -*- coding: utf-8 -*-
"""PROFILE для 2 запитів до і після оптимізації (індекси)."""
import json
import shutil
import time

from neo4j import GraphDatabase

from kb9 import RESULTS, QUERIES, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, neo4j_import_dir, LOAD_DATE


def plan_summary(driver, query):
    with driver.session() as s:
        res = s.run("PROFILE " + query.lstrip(";").strip())
        res.consume()
        plan = res.peek_plan() if hasattr(res, "peek_plan") else None
    # витягнути оператори з дерева
    ops = []

    def walk(node):
        if node is None:
            return
        detail = node.get("detail", "")
        ops.append({"operator": node.get("operatorType"),
                    "identifier": node.get("identifiers"),
                    "estimated": node.get("rows")})
        for c in node.get("children", []) or []:
            walk(c)
    walk(plan or {})
    summary = {"operators": [o["operator"] for o in ops]}
    row0 = ops[0] if ops else {}
    summary["execution_ms"] = None
    return ops, summary


def profile(driver, query):
    t0 = time.perf_counter()
    with driver.session() as s:
        res = s.run("PROFILE " + query)
        _ = [r.data() for r in res]
        summ = res.consume()
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

    def walk(node):
        if node is None:
            return []
        out = [{"operator": node.get("operatorType"),
                "rows": node.get("rows"),
                "detail": (node.get("detail") or "")[:120]}]
        for c in node.get("children", []) or []:
            out.extend(walk(c))
        return out

    return {"ops": walk(summ.profile), "elapsed_ms": elapsed_ms,
            "db_hits": sum(o.get("rows") or 0 for o in walk(summ.profile)
                           if o["operator"] == "Filter" or "Scan" in o["operator"] or "Expand" in o["operator"] or "Seek" in o["operator"])}


QUERY_HEADWAY = ("MATCH (f:Frequency)-[:frequencyOfRoute]->(r) "
                 "WHERE f.headwayMinutes <= 10 "
                 "RETURN r.id AS route, f.headwayMinutes AS headwayMinutes ORDER BY headwayMinutes")
QUERY_HEADWAY_OPT = ("MATCH (f:Entity)-[:frequencyOfRoute]->(r) "
                     "USING INDEX f:Entity(headwayMinutes) "
                     "WHERE f:Frequency AND f.headwayMinutes <= 10 "
                     "RETURN r.id AS route, f.headwayMinutes AS headwayMinutes ORDER BY headwayMinutes")
QUERY_VOKZAL = ("MATCH (r)-[:servesStop]->(s:Stop {stopName: 'Вокзал'}) "
                "RETURN r.id AS route ORDER BY route")
QUERY_VOKZAL_OPT = ("MATCH (r)-[:servesStop]->(s:Entity) "
                    "USING INDEX s:Entity(stopName) "
                    "WHERE s:Stop AND s.stopName = 'Вокзал' "
                    "RETURN r.id AS route ORDER BY route")

INDEXES = [("entity_headway", "CREATE INDEX entity_headway IF NOT EXISTS FOR (e:Entity) ON (e.headwayMinutes)"),
           ("entity_stop_name", "CREATE INDEX entity_stop_name IF NOT EXISTS FOR (e:Entity) ON (e.stopName)")]


def main() -> None:
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    out = {"date": LOAD_DATE, "queries": {}}

    # дропаємо індекси, щоб зняти реальний baseline
    with driver.session() as s:
        s.run("DROP INDEX entity_headway IF EXISTS").consume()
        s.run("DROP INDEX entity_stop_name IF EXISTS").consume()

    out["queries"]["q06_before"] = profile(driver, QUERY_HEADWAY)
    out["queries"]["q02_before"] = profile(driver, QUERY_VOKZAL)

    with driver.session() as s:
        for _, ddl in INDEXES:
            s.run(ddl).consume()
        s.run("CALL db.awaitIndexes(300)").consume()

    out["queries"]["q06_after"] = profile(driver, QUERY_HEADWAY_OPT)
    out["queries"]["q02_after"] = profile(driver, QUERY_VOKZAL_OPT)
    out["q06_after_query"] = QUERY_HEADWAY_OPT
    out["q02_after_query"] = QUERY_VOKZAL_OPT

    driver.close()
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "profile_optimization.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for k, v in out["queries"].items():
        ops = [o["operator"] for o in v["ops"]]
        print(k, "->", ops[:5])


if __name__ == "__main__":
    main()
