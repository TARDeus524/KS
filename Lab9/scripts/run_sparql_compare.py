# -*- coding: utf-8 -*-
"""R5: 5 питань одночасно у SPARQL (Fuseki, ЛР8) та Cypher (Neo4j).
Порівнює результати, вимірює час (медіана 5 прогонів), будує метрики.
Вихід: results/sparql_vs_cypher.json"""
import json
import statistics
import time
import urllib.parse
import urllib.request

from neo4j import GraphDatabase

from kb9 import RESULTS, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, LOAD_DATE

FUSEKI = "http://127.0.0.1:3030/ds/query"

PREFIX = ("PREFIX mm: <https://knowledge.uni.lviv.ua/mobility#>\n"
          "PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n")

SPARQL_NAMES = {"Stop_Vokzal": "Вокзал", "Stop_Rynok": "Площа Ринок",
                "Stop_Politekhnika": "Політехніка"}


def val(row, key):
    """Fuseki JSON: {key: {type: uri/literal, value: …}} -> значення."""
    v = row[key]
    return v["value"] if isinstance(v, dict) else v


PAIRS = [
    {
        "id": "P1", "cq": "CQ1",
        "question": "Які зупинки є пересадочними?",
        "sparql": PREFIX + "SELECT DISTINCT ?stop WHERE { ?stop a mm:InterchangeStop . } ORDER BY ?stop",
        "cypher": "MATCH (s:InterchangeStop) RETURN s.id AS stop ORDER BY stop",
        "normalize": lambda rows: sorted(val(r, "stop").split("#")[-1] for r in rows),
        "norm_cypher": lambda rows: sorted(r["stop"] for r in rows),
    },
    {
        "id": "P2", "cq": "CQ2",
        "question": "Які маршрути обслуговують зупинку «Вокзал»?",
        "sparql": PREFIX + "SELECT DISTINCT ?route WHERE { ?route mm:servesStop mm:Stop_Vokzal . } ORDER BY ?route",
        "cypher": ("MATCH (r)-[:servesStop]->(:Stop {stopName: 'Вокзал'}) "
                   "RETURN r.id AS route ORDER BY route"),
        "normalize": lambda rows: sorted(val(r, "route").split("#")[-1] for r in rows),
        "norm_cypher": lambda rows: sorted(r["route"] for r in rows),
    },
    {
        "id": "P3", "cq": "CQ3",
        "question": "Які рейси мають стан затримки?",
        "sparql": (PREFIX + "SELECT DISTINCT ?trip WHERE { ?trip mm:hasState ?state . "
                   "?state a mm:DelayedState . } ORDER BY ?trip"),
        "cypher": "MATCH (t:Trip)-[:hasState]->(:DelayedState) RETURN t.id AS trip ORDER BY trip",
        "normalize": lambda rows: sorted(val(r, "trip").split("#")[-1] for r in rows),
        "norm_cypher": lambda rows: sorted(r["trip"] for r in rows),
    },
    {
        "id": "P4", "cq": "CQ9",
        "question": "Які рейси мають затримку понад 10 хвилин?",
        "sparql": (PREFIX + "SELECT DISTINCT ?trip WHERE { ?d a mm:Delay ; mm:measurementOf ?trip ; "
                   "mm:delayMinutes ?dm . FILTER(?dm > 10) } ORDER BY ?trip"),
        "cypher": ("MATCH (d:Delay)-[:measurementOf]->(t:Trip) WHERE d.delayMinutes > 10 "
                   "RETURN t.id AS trip ORDER BY trip"),
        "normalize": lambda rows: sorted(val(r, "trip").split("#")[-1] for r in rows),
        "norm_cypher": lambda rows: sorted(r["trip"] for r in rows),
    },
    {
        "id": "P5", "cq": "CQ15",
        "question": "Яка послідовність зупинок рейсу Trip_9_0800?",
        "sparql": (PREFIX + "SELECT ?seq ?stop WHERE { mm:Trip_9_0800 mm:hasStopTime ?st . "
                   "?st mm:stopSequence ?seq ; mm:atStop ?stop . } ORDER BY ?seq"),
        "cypher": ("MATCH (t:Trip {id: 'Trip_9_0800'})-[:hasStopTime]->(st:StopTime)-[:atStop]->(stop) "
                   "RETURN st.stopSequence AS seq, stop.stopName AS stopName ORDER BY seq"),
        "normalize": lambda rows: [SPARQL_NAMES.get(val(r, "stop").split("#")[-1],
                                                   val(r, "stop").split("#")[-1]) for r in rows],
        "norm_cypher": lambda rows: [r["stopName"] for r in rows],
        "expected": ["Вокзал", "Площа Ринок", "Політехніка"],
    },
]


def run_sparql(query):
    data = urllib.parse.urlencode({"query": query, "format": "json"}).encode()
    req = urllib.request.Request(FUSEKI, data=data,
                                 headers={"Accept": "application/sparql-results+json",
                                          "User-Agent": "Lab9-GKB/1.0"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read())
    ms = (time.perf_counter() - t0) * 1000
    rows = body["results"]["bindings"]
    return rows, ms


def main() -> None:
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    out = {"date": LOAD_DATE, "pairs": [], "sparql_triples": 1193}

    with driver.session() as s:
        for p in PAIRS:
            sq_rows, sq_ms = run_sparql(p["sparql"])
            med = []
            for _ in range(5):
                _, m = run_sparql(p["sparql"])
                med.append(m)
            sq_ms_med = round(statistics.median(med), 2)

            cy_rows, timed = None, []
            for i in range(6):
                t0 = time.perf_counter()
                recs = [r.data() for r in s.run(p["cypher"])]
                m = (time.perf_counter() - t0) * 1000
                if i > 0:
                    timed.append(m)
                if i == 0:
                    cy_rows = recs
            cy_ms_med = round(statistics.median(timed), 2)

            norm_s = p["normalize"](sq_rows)
            norm_c = p["norm_cypher"](cy_rows)
            match = norm_s in (norm_c, [SPARQL_NAMES.get(v, v) for v in norm_c])

            out["pairs"].append({
                "id": p["id"], "cq": p["cq"], "question": p["question"],
                "sparql": p["sparql"], "cypher": p["cypher"],
                "sparql_ms_median": sq_ms_med, "sparql_rows": len(sq_rows),
                "cypher_ms_median": cy_ms_med, "cypher_rows": len(cy_rows),
                "sparql_result": norm_s, "cypher_result": norm_c,
                "match": match,
                "sparql_ms_first": round(sq_ms, 2),
                "cypher_char_len": len(p["cypher"]),
                "sparql_char_len": len(p["sparql"]),
            })

    driver.close()
    out["all_match"] = all(x["match"] for x in out["pairs"])
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "sparql_vs_cypher.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pairs": len(out["pairs"]), "all_match": out["all_match"],
                      "times": [(x["id"], x["sparql_ms_median"], x["cypher_ms_median"])
                                for x in out["pairs"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
