# -*- coding: utf-8 -*-
"""R3: суперечності, стратегії розв'язання, альтернативи та журнал рішень.

Типи: логічні (reasoner/SPARQL на overlay), значеннєві, часові,
термінологічні. Для кожної — стратегія, виправлення, власник і дата.
Альтернативи з provenance — quality/alternatives.ttl (PROV-O).
"""
from __future__ import annotations

import csv
import itertools
import json
import sys
from pathlib import Path

import rdflib
from rdflib import Graph, Literal, Namespace, RDF, RDFS, OWL
from rdflib.collection import Collection
from rdflib.namespace import XSD

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from common import (  # noqa: E402
    ENRICHED,
    PROV,
    QUALITY,
    TODAY,
    write_csv,
    write_json,
)

MM = Namespace("https://knowledge.uni.lviv.ua/mobility#")
L14 = Namespace("https://knowledge.uni.lviv.ua/lab14/")
OUT_JSON = QUALITY / "conflicts.json"
OUT_MD = QUALITY / "conflicts.md"
OUT_TTL = QUALITY / "alternatives.ttl"
OUT_CSV = QUALITY / "decisions.csv"
PROOF = QUALITY / "reasoner_proof.json"


def all_disjoint_pairs(g):
    pairs = set()
    for s in g.subjects(RDF.type, OWL.AllDisjointClasses):
        members = list(Collection(g, g.value(s, OWL.members)))
        for a, b in itertools.combinations(members, 2):
            pairs.add(tuple(sorted((a, b))))
            g.add((a, OWL.disjointWith, b))
            g.add((b, OWL.disjointWith, a))
    return pairs


def reasoner_proof():
    g = Graph()
    g.parse(ROOT.parent / "Lab8" / "data" / "kb.ttl")
    all_disjoint_pairs(g)
    # overlay: кандидат на злиття Route_9 (автобус) з тролейбусним route-9
    g.add((MM.Route_9, RDF.type, MM.TrolleybusRoute))
    g.add((MM.Bus_2501, MM.capacity, Literal(77, datatype=XSD.integer)))
    q_disjoint = """PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
SELECT ?s ?c1 ?c2 WHERE {
  ?s rdf:type ?c1, ?c2 . ?c1 owl:disjointWith ?c2 . FILTER(STR(?c1) < STR(?c2))
}"""
    q_functional = """PREFIX mm: <https://knowledge.uni.lviv.ua/mobility#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
SELECT ?s ?p ?v1 ?v2 WHERE {
  ?p a owl:FunctionalProperty . ?s ?p ?v1, ?v2 . FILTER(STR(?v1) < STR(?v2))
}"""
    disjoint_rows = [
        {"subject": str(r[0]), "class1": str(r[1]), "class2": str(r[2])}
        for r in g.query(q_disjoint)
    ]
    functional_rows = [
        {"subject": str(r[0]), "property": str(r[1]), "value1": str(r[2]), "value2": str(r[3])}
        for r in g.query(q_functional)
    ]
    # матеріалізуємо overlay для перевірки
    overlay = ENRICHED / "merge_overlay_inconsistent.ttl"
    g.serialize(destination=str(overlay), format="turtle")
    return {
        "date": TODAY,
        "method": "OWL RL-сумісний SPARQL-запит на overlay кандидатного злиття "
                  "(AllDisjointClasses → owl:disjointWith + FunctionalProperty)",
        "overlay": str(overlay.relative_to(ROOT)),
        "disjoint_violations": disjoint_rows,
        "functional_violations": functional_rows,
        "queries": {"disjoint": q_disjoint, "functional": q_functional},
    }


def main():
    proof = reasoner_proof()
    write_json(PROOF, proof)

    conflicts = [
        {
            "id": "C1",
            "type": "логічна",
            "title": "Автобусний Route_9 і тролейбусний route-9 помилково зливаються",
            "entities": ["lab8:Route_9", "lab13:route-9"],
            "sources": ["Lab8/data/kb.ttl", "Lab13/data/graph_load.ttl"],
            "values": ["BusRoute / routeType=3", "TrolleybusRoute (USES_VEHICLE vehicle-trolleybus)"],
            "detection": "reasoner: після кандидатного злиття Route_9 має типи BusRoute і "
                         "TrolleybusRoute, які в AllDisjointClasses",
            "strategy": "відхилити злиття; розділити за режимом транспорту",
            "resolution": "Route_9 (автобус) і route-9 (тролейбус) залишаються окремими; "
                          "канонічні підписи «Автобус №9» / «Тролейбус №9»",
            "accepted": "окремі сутності з mode-qualified IRI",
            "alternatives": ["BusRoute / routeType=3 (Lab8)", "TrolleybusRoute (Lab13)"],
            "owner": "Максим Невмержицький",
            "date": TODAY,
            "rationale": "Хибне злиття створює логічно суперечливий вузол і псує відповіді "
                         "про режим маршруту; номери маршрутів у Львові режимо-специфічні.",
        },
        {
            "id": "C2",
            "type": "логічна",
            "title": "Місткість B2501: 90 (RDF) vs 77 (DWH)",
            "entities": ["lab8:Bus_2501", "lab12:vehicle:B2501"],
            "sources": ["Lab8/data/kb.ttl", "Lab12/data/dim_vehicle.parquet"],
            "values": ["capacity=90", "capacity=77"],
            "detection": "reasoner: capacity — owl:FunctionalProperty; після злиття два "
                         "різні значення для одного суб'єкта",
            "strategy": "пріоритет джерела: GTFS-похідний RDF ЛР8",
            "resolution": "прийнято 90; 77 збережено як alternative з provenance ЛР12",
            "accepted": "90",
            "alternatives": ["90 (Lab8, GTFS)", "77 (Lab12, синтетичний DWH)"],
            "owner": "Максим Невмержицький",
            "date": TODAY,
            "rationale": "DWH ЛР12 синтетичний (seed=42), RDF ЛР8 походить із GTFS; "
                         "для довідкового значення обрано джерело з provenance.",
        },
        {
            "id": "C3",
            "type": "значеннєва",
            "title": "Довгота Stop_Vokzal: 24.0045 vs 23.9944",
            "entities": ["lab8:Stop_Vokzal", "lab12:stop:S01:v1"],
            "sources": ["Lab8/data/kb.ttl", "Lab12/data/dim_stop.parquet"],
            "values": ["longitude=24.0045", "longitude=23.9944"],
            "detection": "просторова перевірка: Δ≈0.0101° (>0.002°), приблизно 700 м",
            "strategy": "довіра до DWH із SCD та явним provenance; перевірка діапазону",
            "resolution": "прийнято 23.9944; 24.0045 збережено як rejected alternative",
            "accepted": "23.9944",
            "alternatives": ["24.0045 (Lab8)", "23.9944 (Lab12 SCD)"],
            "owner": "Максим Невмержицький",
            "date": TODAY,
            "rationale": "Розбіжність перевищує допуск GPS-точності зупинки; "
                         "альтернатива потрібна для аудиту й відкату.",
        },
        {
            "id": "C4",
            "type": "часова",
            "title": "Пасажиропотік: 24 678 300 (2021) vs 17 614 198 (2024)",
            "entities": ["lab13:passenger-generic"],
            "sources": ["Lab13/data/graph_load.ttl (s0003, s0004)"],
            "values": ["24 678 300 (2021)", "17 614 198 (2024)"],
            "detection": "той самий predicate PASSENGER_USES_VEHICLE, різні значення й роки "
                         "в evidence",
            "strategy": "часове кваліфікування (time-scoping), не вибір одного значення",
            "resolution": "обидва значення збережено з valid_from/valid_to за роками; "
                          "RAG має відповідати із зазначенням року",
            "accepted": "both (time-qualified)",
            "alternatives": ["2021: 24 678 300", "2024: 17 614 198"],
            "owner": "Максим Невмержицький",
            "date": TODAY,
            "rationale": "Це не суперечність фактів, а різні часові зрізи; без року "
                         "відповідь RAG буде оманливою.",
        },
        {
            "id": "C5",
            "type": "часова",
            "title": "Доступність S03 змінилася 2026-10-01",
            "entities": ["lab12:stop:S03:v1", "lab12:stop:S03:v2"],
            "sources": ["Lab12/data/dim_stop.parquet"],
            "values": ["wheelchair_accessible=true до 2026-09-30",
                       "wheelchair_accessible=false з 2026-10-01"],
            "detection": "SCD-версії з перекриттям/межею valid_to=2026-09-30",
            "strategy": "бітемпоральність: чинна версія + історія",
            "resolution": "для поточних відповідей — false; історія true збережена",
            "accepted": "v2 (false, 2026-10-01..9999-12-31)",
            "alternatives": ["v1 (true, 2026-01-01..2026-09-30)"],
            "owner": "Максим Невмержицький",
            "date": TODAY,
            "rationale": "Запит «зараз» має бачити v2, історичний запит — v1; "
                         "видалення v1 втратило б аудит.",
        },
        {
            "id": "C6",
            "type": "термінологічна",
            "title": "Варіанти назви перевізника ЛьвівЕлектротранс",
            "entities": ["lab8:Agency_LvivElektrotrans", "lab12:agency:ЛьвівЕлектротранс",
                         "lab13:agency-lvivelektrotrans", "lab13:agency-elektrontrans"],
            "sources": ["Lab8", "Lab12", "Lab13"],
            "values": ["ЛьвівЕлектротранс", "Львівелектротранс", "lvivelektrotrans",
                       "elektrontrans"],
            "detection": "string/transliteration + LLM-суддя (J01, J08)",
            "strategy": "канонікалізація + skos:altLabel",
            "resolution": "канонічне «ЛьвівЕлектротранс»; решта — аліаси",
            "accepted": "ЛьвівЕлектротранс",
            "alternatives": ["Львівелектротранс", "lvivelektrotrans", "elektrontrans"],
            "owner": "Максим Невмержицький",
            "date": TODAY,
            "rationale": "Одна організація має різні написання; без канонікалізації "
                         "RAG дає дублікати джерел.",
        },
        {
            "id": "C7",
            "type": "термінологічна",
            "title": "Варіанти назв вулиць у витягу ЛР13",
            "entities": ["lab13:street-mitskevycha", "lab13:street-adama-mitskevycha",
                         "lab13:street-horodotska", "lab13:street-horodotskiy",
                         "lab13:street-lychakivska", "lab13:street-lychakivskiy",
                         "lab13:street-franka", "lab13:street-ivana-franka"],
            "sources": ["Lab13/data/graph_load.ttl"],
            "values": ["Mitskevycha/Adama mitskevycha", "Horodotska/Horodotskiy",
                       "Lychakivska/Lychakivskiy", "Franka/Ivana franka"],
            "detection": "token/char-embedding + правила entity resolution",
            "strategy": "канонікалізація повних назв",
            "resolution": "канонічні повні назви; короткі форми — аліаси",
            "accepted": "повні назви (Adama Mitskevycha, Horodotska, Lychakivska, Ivana Franka)",
            "alternatives": ["короткі/відмінкові форми"],
            "owner": "Максим Невмержицький",
            "date": TODAY,
            "rationale": "Відмінкові/скорочені форми створюють дублікати вузлів і шум у графі.",
        },
        {
            "id": "C8",
            "type": "термінологічна",
            "title": "«Вокзал» vs родова «станція»",
            "entities": ["lab13:stop-vokzal", "lab13:stop-stantsiia"],
            "sources": ["Lab13/data/graph_load.ttl"],
            "values": ["Залізничний вокзал", "родова станція"],
            "detection": "similarity/LLM-суддя: схожі рядки, різна семантика",
            "strategy": "дизамбігуація, заборона злиття",
            "resolution": "окремі вузли; stop-vokzal отримує підпис «Залізничний вокзал», "
                          "stop-stantsiia — «станція (родова)»",
            "accepted": "окремі сутності",
            "alternatives": ["stop-vokzal", "stop-stantsiia"],
            "owner": "Максим Невмержицький",
            "date": TODAY,
            "rationale": "Родове поняття не є конкретною зупинкою; хибне злиття "
                         "розмиває відповіді про конкретний вокзал.",
        },
        {
            "id": "C9",
            "type": "значеннєва",
            "title": "Зсув stopId між RDF ЛР8 і DWH ЛР12",
            "entities": ["lab8:Stop_Universytet", "lab12:stop:S03:v1",
                         "lab8:Stop_Politekhnika", "lab12:stop:S04:v1"],
            "sources": ["Lab8/data/kb.ttl", "Lab12/data/dim_stop.parquet"],
            "values": ["Університет: S004 (ЛР8) vs S03 (ЛР12); "
                       "Політехніка: S003 (ЛР8) vs S04 (ЛР12)"],
            "detection": "порівняння stopId для пари з однаковою назвою/координатами",
            "strategy": "source-scoped ідентифікатори; не порівнювати сирі ID між джерелами",
            "resolution": "ідент. за назвою+координатами; ID лишаються локальними "
                          "для джерела (lab8:S004, lab12:S03)",
            "accepted": "source-scoped IDs",
            "alternatives": ["S004/S003 (Lab8)", "S03/S04 (Lab12)"],
            "owner": "Максим Невмержицький",
            "date": TODAY,
            "rationale": "Сирий stopId не є глобальним ключем; хибне порівняння "
                         "блокувало правильні злиття (виявлено на парі P026).",
        },
    ]
    write_json(OUT_JSON, {"date": TODAY, "conflicts": conflicts, "reasoner_proof": proof})

    # журнал рішень
    fields = ["conflict_id", "type", "decision", "accepted", "alternatives",
              "owner", "date", "rationale"]
    write_csv(
        OUT_CSV,
        [
            {
                "conflict_id": c["id"],
                "type": c["type"],
                "decision": c["strategy"],
                "accepted": c["accepted"],
                "alternatives": "; ".join(c["alternatives"]),
                "owner": c["owner"],
                "date": c["date"],
                "rationale": c["rationale"],
            }
            for c in conflicts
        ],
        fields,
    )

    # альтернативи з provenance (PROV-O)
    g = Graph()
    g.bind("prov", PROV)
    g.bind("l14", L14)
    g.bind("mm", MM)
    for c in conflicts:
        cnode = L14["conflict/" + c["id"]]
        g.add((cnode, RDF.type, L14.Conflict))
        g.add((cnode, L14.conflictType, Literal(c["type"])))
        g.add((cnode, L14.acceptedValue, Literal(c["accepted"])))
        g.add((cnode, L14.rationale, Literal(c["rationale"])))
        for j, alt in enumerate(c["alternatives"]):
            anode = L14[f"alternative/{c['id']}/{j+1}"]
            g.add((anode, RDF.type, PROV.Entity))
            g.add((anode, L14.value, Literal(alt)))
            g.add((anode, L14.conflict, cnode))
            g.add((anode, PROV.wasGeneratedBy, L14["quality-check"]))
            g.add((anode, PROV.generatedAtTime, Literal(c["date"], datatype=XSD.date)))
            src = c["sources"][min(j, len(c["sources"]) - 1)]
            g.add((anode, PROV.wasAttributedTo, Literal(src)))
            status = "accepted" if alt == c["accepted"] else "alternative"
            g.add((anode, L14.status, Literal(status)))
    g.serialize(destination=str(OUT_TTL), format="turtle")

    # Markdown
    lines = ["# Суперечності та рішення (ЛР14)\n"]
    lines.append(f"- Дата: {TODAY}; власник: Максим Невмержицький")
    lines.append(f"- Всього: {len(conflicts)}; типів: {len(set(c['type'] for c in conflicts))}")
    lines.append(f"- Reasoner proof: `quality/reasoner_proof.json` "
                 f"(disjoint={len(proof['disjoint_violations'])}, "
                 f"functional={len(proof['functional_violations'])})")
    lines.append(f"- Альтернативи: `quality/alternatives.ttl`; журнал: `quality/decisions.csv`\n")
    lines.append("## Зведена таблиця\n")
    lines.append("| ID | Тип | Суперечність | Стратегія | Рішення | Власник | Дата |")
    lines.append("|---|---|---|---|---|---|---|")
    for c in conflicts:
        lines.append(
            f"| {c['id']} | {c['type']} | {c['title']} | {c['strategy']} | "
            f"{c['accepted']} | {c['owner']} | {c['date']} |"
        )
    lines.append("\n## Деталі\n")
    for c in conflicts:
        lines.append(f"### {c['id']}. {c['title']} ({c['type']})\n")
        lines.append(f"- **Сутності:** {', '.join(c['entities'])}")
        lines.append(f"- **Джерела:** {', '.join(c['sources'])}")
        lines.append(f"- **Значення:** {'; '.join(c['values'])}")
        lines.append(f"- **Виявлення:** {c['detection']}")
        lines.append(f"- **Стратегія:** {c['strategy']}")
        lines.append(f"- **Виправлення:** {c['resolution']}")
        lines.append(f"- **Альтернативи:** {'; '.join(c['alternatives'])}")
        lines.append(f"- **Обґрунтування:** {c['rationale']}\n")
    lines.append("## Демонстрація reasoner\n")
    lines.append("Overlay кандидатного злиття `quality/enriched/merge_overlay_inconsistent.ttl`:")
    for r in proof["disjoint_violations"]:
        lines.append(f"- disjoint: `{r['subject'].split('#')[-1]}` → "
                     f"`{r['class1'].split('#')[-1]}` + `{r['class2'].split('#')[-1]}`")
    for r in proof["functional_violations"]:
        lines.append(f"- functional: `{r['subject'].split('#')[-1]}` "
                     f"`{r['property'].split('#')[-1]}` = {r['value1']} / {r['value2']}")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "conflicts": len(conflicts),
        "types": sorted({c["type"] for c in conflicts}),
        "disjoint_violations": len(proof["disjoint_violations"]),
        "functional_violations": len(proof["functional_violations"]),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
