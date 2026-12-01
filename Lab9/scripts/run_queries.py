# -*- coding: utf-8 -*-
"""Виконує queries/*.cypher, зберігає результати й вручну перевіряє 3 запити.

\"Ручна\" перевірка (C4) будується незалежно від графа: очікувані значення
обчислюються прямо з Lab7/data/individuals.csv (джерело ABox), а не з Neo4j."""
import csv
import json
import re
import time
from pathlib import Path

from neo4j import GraphDatabase

from kb9 import (QUERIES, RESULTS, LAB_ROOT, NEO4J_URI, NEO4J_USER,
                 NEO4J_PASSWORD, TESTS)

INDIVIDUALS = LAB_ROOT / "Lab7" / "data" / "individuals.csv"
LOAD_DATE = "2026-11-09"

META = {
    "q01_interchange_stops": {
        "cq": "CQ1", "question": "Які зупинки є пересадочними?",
        "purpose": "Мітка InterchangeStop = матеріалізований висновок HermiT.",
        "check": "q1_interchange"},
    "q02_routes_at_vokzal": {
        "cq": "CQ2", "question": "Які маршрути обслуговують зупинку «Вокзал»?",
        "purpose": "Шлях servesStop + фільтр за stopName.",
        "check": "q2_routes_vokzal"},
    "q03_delayed_trips": {
        "cq": "CQ3", "question": "Які рейси мають стан затримки?",
        "purpose": "Шлях hasState + OPTIONAL MATCH.",
        "check": None},
    "q04_congestion_impact": {
        "cq": "CQ4", "question": "Яка ділянка і який рейс зазнали впливу затору?",
        "purpose": "Ланцюг hasEvent/affectsTrip.", "check": None},
    "q05_accessible_stops": {
        "cq": "CQ5", "question": "Які зупинки доступні для маломобільних пасажирів?",
        "purpose": "Мітка vs флаг wheelchairAccessible; collect.",
        "check": "q5_accessible"},
    "q06_frequent_routes": {
        "cq": "CQ6", "question": "Які маршрути мають інтервал руху ≤ 10 хв?",
        "purpose": "WHERE з числовим порівнянням.",
        "check": "q6_frequent"},
    "q07_bus_trips": {
        "cq": "CQ7", "question": "Які рейси виконуються автобусами?",
        "purpose": "Мітка підкласу BusRoute.", "check": "q7_bus"},
    "q08_forecast_decision": {
        "cq": "CQ8", "question": "Яке рішення і рекомендація випливають з прогнозу?",
        "purpose": "Ланцюг прогноз->рішення->рекомендація->маршрут.",
        "check": None},
    "q09_delay_over_10": {
        "cq": "CQ9", "question": "Які рейси мають затримку понад 10 хвилин?",
        "purpose": "WHERE delayMinutes > 10.",
        "check": "q9_delay_over_10"},
    "q10_datasets_for_network": {
        "cq": "CQ10", "question": "Які джерела даних описують транспортну мережу?",
        "purpose": "Типізований шлях datasetDescribes.",
        "check": None},
    "q11_impact_congestion": {
        "cq": "CQ11 (аналіз впливу 1)",
        "question": "Хто зазнає впливу затору на Гороцькій (до глибини 4)?",
        "purpose": "Шлях змінної довжини *1..4 вплив події.",
        "check": "q11_impact"},
    "q12_impact_dependencies": {
        "cq": "CQ12 (аналіз впливу 2)",
        "question": "Які непрямі залежності понять мають глибину ≥ 3?",
        "purpose": "Змішані HAS_PART/IS_A/DEPENDS_ON шляхи глибиною 3..6.",
        "check": None},
    "q13_shortest_path": {
        "cq": "CQ13", "question": "Найкоротший ланцюг від Рекомендації_R1 до Route_31?",
        "purpose": "shortestPath у змішаному графі.", "check": None},
    "q14_trips_per_route": {
        "cq": "CQ14", "question": "Скільки рейсів має кожен маршрут?",
        "purpose": "Агрегація з WITH, ORDER BY, LIMIT.", "check": None},
    "q15_stop_path": {
        "cq": "CQ15", "question": "Яка послідовність зупинок рейсу Trip_9_0800?",
        "purpose": "Шлях Trip–StopTime–Stop з упорядкуванням за stopSequence; парний SPARQL-тест.",
        "check": None},
}


def props(r):
    """Парсинг 'k=v;k=v;…' у список пар; повтори ключів зберігаються."""
    return [tuple(kv.split("=", 1)) for kv in r["properties"].split(";") if "=" in kv]


def expected_all():
    """\"Ручні\" очікування, обчислені прямо з individuals.csv."""
    rows = list(csv.DictReader(INDIVIDUALS.open(encoding="utf-8-sig")))
    pairs_by_id = {r["id"]: props(r) for r in rows}

    exp = {}
    # CQ2: маршрути з servesStop=Stop_Vokzal
    exp["q2_routes_vokzal"] = []
    for rid, pairs in pairs_by_id.items():
        if any(k == "servesStop" and v == "Stop_Vokzal" for k, v in pairs):
            exp["q2_routes_vokzal"].append(rid)
    exp["q2_routes_vokzal"].sort()
    # CQ6: headwayMinutes <= 10 -> frequencyOfRoute
    exp["q6_frequent"] = sorted(
        v for rid, pairs in pairs_by_id.items()
        for k, v in pairs
        if k == "frequencyOfRoute" and any(
            kk == "headwayMinutes" and int(vv) <= 10 for kk, vv in pairs))
    # CQ9: delayMinutes > 10 -> measurementOf
    exp["q9_delay_over_10"] = sorted(
        v for rid, pairs in pairs_by_id.items()
        for k, v in pairs
        if k == "measurementOf" and any(
            kk == "delayMinutes" and int(vv) > 10 for kk, vv in pairs))
    return exp


def verify_manual(driver, exp):
    checks = {}
    with driver.session() as s:
        checks["q2_routes_vokzal"] = {
            "expected": exp["q2_routes_vokzal"],
            "got": [r["route"] for r in s.run(
                "MATCH (r)-[:servesStop]->(:Stop {stopName:'Вокзал'}) RETURN r.id AS route ORDER BY route")],
        }
        checks["q6_frequent"] = {
            "expected": exp["q6_frequent"],
            "got": [r["route"] for r in s.run(
                "MATCH (f:Frequency)-[:frequencyOfRoute]->(r) WHERE f.headwayMinutes <= 10 RETURN r.id AS route ORDER BY route")],
        }
        checks["q9_delay_over_10"] = {
            "expected": exp["q9_delay_over_10"],
            "got": [r["trip"] for r in s.run(
                "MATCH (d:Delay)-[:measurementOf]->(t:Trip) WHERE d.delayMinutes > 10 RETURN t.id AS trip ORDER BY trip")],
        }
    for k, v in checks.items():
        v["status"] = "PASS" if v["expected"] == v["got"] else "FAIL"
    return checks


def main() -> None:
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    results = []
    files = sorted(QUERIES.glob("q*.cypher"))
    with driver.session() as s:
        for f in files:
            key = f.stem
            text = f.read_text(encoding="utf-8")
            query = "\n".join(l for l in text.splitlines()
                              if not l.strip().startswith("//")).strip()
            meta = META.get(key, {})
            t0 = time.perf_counter()
            recs = [r.data() for r in s.run(query)]
            ms = round((time.perf_counter() - t0) * 1000, 2)
            results.append({"id": key.upper().replace("_", " ").replace(" Q", "Q", 1)
                            if False else key, "file": f.name,
                            "cq": meta.get("cq"), "question": meta.get("question"),
                            "purpose": meta.get("purpose"), "query": query,
                            "elapsed_ms": ms, "count": len(recs), "rows": recs})
    manual = verify_manual(driver, expected_all())
    driver.close()

    payload = {"date": LOAD_DATE, "source": "queries/*.cypher",
               "manual_verification_source": "Lab7/data/individuals.csv",
               "query_count": len(results), "queries": results,
               "manual_verification": manual,
               "manual_pass": sum(1 for v in manual.values() if v["status"] == "PASS")}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "cypher_results.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"queries": len(results),
                      "manual": {k: v["status"] for k, v in manual.items()}},
                     ensure_ascii=False))
    for q in results:
        print(f"{q['id']}: {q['count']} рядків, {q['elapsed_ms']} мс")


if __name__ == "__main__":
    main()
