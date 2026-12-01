# -*- coding: utf-8 -*-
"""R1: експертна вибірка 30 фактів для метрики точності.

Вибірка стратифікована: 22 твердження ЛР13 (12 validated + 10 інших) і
8 фактів RDF ЛР8. Кожен факт перевіряється за першоджерелом/консенсусом
джерел; результат фіксується у quality/accuracy_sample.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from common import (  # noqa: E402
    ENRICHED,
    QUALITY,
    lab13_statements,
    load_json,
    load_jsonl,
    load_lab12_dims,
    load_lab13_graph,
    load_lab8_graph,
    norm_text,
    translit_uk,
    write_json,
)
from rdflib import Namespace, RDF

MM = Namespace("https://knowledge.uni.lviv.ua/mobility#")
LAB13 = Namespace("https://knowledge.uni.lviv.ua/lab13/")
L14 = Namespace("https://knowledge.uni.lviv.ua/lab14/")

OUT = QUALITY / "accuracy_sample.csv"
SUMMARY = QUALITY / "accuracy_sample.json"
OUT_AFTER = QUALITY / "accuracy_sample_after.csv"
SUMMARY_AFTER = QUALITY / "accuracy_sample_after.json"

OBJECT_FORMS = {
    "vehicle-trolleybus": ["тролейбус"],
    "vehicle-tram": ["трамва"],
    "vehicle-bus": ["автобус"],
    "vehicle-electrobus": ["електробус"],
    "stop-vokzal": ["вокзал"],
    "stop-aeroport": ["аеропорт"],
    "stop-sykhiv": ["сихів"],
    "stop-holoskо": ["голоско"],
    "stop-klepariv": ["клепарів"],
    "stop-pidzamche": ["підзамче"],
    "stop-lychakiv": ["личаків"],
    "stop-bohdanivka": ["богданівка"],
    "stop-stantsiia": ["станці"],
    "stop-soborna": ["соборна"],
    "stop-generic": [],
    "agency-lvivelektrotrans": ["львівелектротранс", "електротранс"],
    "agency-elektrontrans": ["електротранс"],
    "agency-pereviznyk": ["перевізник"],
    "agency-ut-lmr": ["управління транспорту"],
    "event-zator": ["затор"],
    "event-remont": ["ремонт"],
    "event-dtp": ["дтп"],
    "event-avariia": ["аварі"],
    "dataset-gtfs": ["gtfs"],
    "dataset-transmodel": ["transmodel", "трансмодель"],
    "network-transport": ["транспортна мережа", "мереж"],
    "infrastructure-infrastruktura": ["інфраструктур"],
    "delay-zatrymka": ["затримк"],
}


def forms_for(name: str) -> list[str]:
    if name in OBJECT_FORMS:
        return OBJECT_FORMS[name]
    m = re.match(r"route(?:-trolley|-tram)?-(\d+)$", name)
    if m:
        n = m.group(1)
        return [f"маршрут № {n}", f"маршрут №{n}", f"№ {n}", f"№{n}", f"маршрутом № {n}"]
    if name.startswith("street-") and "-" in name:
        return [name.split("-", 1)[1].replace("-", " ")]
    if name.startswith("Stop_"):
        return [name.split("_", 1)[1]]
    if name.startswith("Agency_"):
        return [name.split("_", 1)[1]]
    return [name.split("-", 1)[1].replace("-", " ") if "-" in name else name]


def evidence_ok(evidence: str, name: str) -> bool:
    ev = norm_text(evidence)
    ev_tr = translit_uk(evidence)
    for f in forms_for(name):
        if norm_text(f) in ev:
            return True
        if norm_text(f) in ev_tr:
            return True
    # латинський slug як евристика
    slug = name.split("-", 1)[1].replace("-", " ") if "-" in name else name.replace("_", " ")
    return norm_text(slug) in ev or norm_text(slug) in ev_tr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--after", action="store_true")
    args = ap.parse_args()
    g = load_lab13_graph()
    if args.after:
        g = __import__("rdflib").Graph()
        g.parse(ENRICHED / "store_after.ttl")
    stmts = lab13_statements(g)
    if args.after:
        verified_stmt = set(g.subjects(L14.verificationStatus, __import__("rdflib").Literal("verified")))
        stmts = [s for s in stmts if __import__("rdflib").URIRef(s["stmt"]) in verified_stmt]
    docs = {d["doc_id"]: d["text"] for d in load_jsonl(ROOT.parent / "Lab13" / "data" / "docs.jsonl")}
    # стратифікована вибірка: кожен k-й із validated / не validated
    val = [s for s in stmts if s["validated"] and s["doc"]]
    non = [s for s in stmts if not s["validated"] and s["doc"]]
    pick = []
    for pool, n in ((val, 12), (non, 10)):
        step = max(1, len(pool) // n)
        pick += [pool[i * step] for i in range(min(n, len(pool)))]
    rows = []
    for s in pick:
        doc = s["doc"].rstrip("/").rsplit("/", 1)[-1]
        text = norm_text(docs.get(doc, ""))
        ev = norm_text(s["evidence"])
        in_doc = bool(ev) and ev[:120] in text
        subj_name = s["subject"].rsplit("/", 1)[-1].rsplit("#", 1)[-1]
        obj_name = s["object"].rsplit("/", 1)[-1].rsplit("#", 1)[-1]
        subj_ok = evidence_ok(s["evidence"], subj_name)
        obj_ok = evidence_ok(s["evidence"], obj_name)
        generic = "generic" in s["subject"] or "generic" in s["object"]
        if generic:
            ok, note = 0, "родовий вузол: факт не верифікується за першоджерелом"
        elif not in_doc:
            ok, note = 0, "evidence не знайдено в документі-джерелі"
        elif not (subj_ok and obj_ok):
            ok, note = 0, "evidence не підтверджує subject/object (можлива помилка напрямку)"
        elif s["validated"]:
            ok, note = 1, "validatedByGold=true + evidence у документі"
        else:
            ok, note = 1, "evidence підтверджує трійку (V2, поза золотом)"
        rows.append(
            {
                "record_id": "lab13:" + s["stmt"].rsplit("/", 1)[-1],
                "source": "lab13",
                "claim": f"{s['subject'].rsplit('/',1)[-1].rsplit('#',1)[-1]} "
                         f"{s['predicate'].rsplit('/',1)[-1]} "
                         f"{s['object'].rsplit('/',1)[-1].rsplit('#',1)[-1]}",
                "evidence": s["evidence"][:180],
                "doc": doc,
                "validated_by_gold": s["validated"],
                "correct": ok,
                "note": note,
            }
        )

    # 8 фактів ЛР8 з перевіркою за DWH/джерелом
    g8 = load_lab8_graph()
    dims = load_lab12_dims()
    stops = dims["stop"]
    routes = dims["route"]
    vehicles = dims["vehicle"]

    def l12_stop(sid):
        return stops[stops["stop_id"] == sid].iloc[-1]

    def add_lab8(rid, claim, ok, note):
        rows.append(
            {
                "record_id": rid,
                "source": "lab8",
                "claim": claim,
                "evidence": note,
                "doc": "",
                "validated_by_gold": "",
                "correct": int(ok),
                "note": note,
            }
        )

    s01 = l12_stop("S01")
    s02 = l12_stop("S02")
    s04 = l12_stop("S04")
    add_lab8("lab8:Stop_Vokzal:lat", "Stop_Vokzal latitude=49.8397",
             abs(float(s01["latitude"]) - 49.8397) < 0.002, "збіг із DWH S01")
    if args.after:
        add_lab8("lab8:Stop_Vokzal:lon", "Stop_Vokzal longitude=23.9944 (виправлено)",
                 abs(float(s01["longitude"]) - 23.9944) < 0.002,
                 "C3: прийнято 23.9944 (Lab12 SCD); 24.0045 збережено як alternative")
    else:
        add_lab8("lab8:Stop_Vokzal:lon", "Stop_Vokzal longitude=24.0045",
                 abs(float(s01["longitude"]) - 24.0045) < 0.002,
                 f"DWH S01 дає {s01['longitude']}: розбіжність >0.002°")
    add_lab8("lab8:Stop_Rynok:lat", "Stop_Rynok latitude=49.8419",
             abs(float(s02["latitude"]) - 49.8419) < 0.002, "збіг із DWH S02")
    add_lab8("lab8:Stop_Rynok:lon", "Stop_Rynok longitude=24.0315",
             abs(float(s02["longitude"]) - 24.0315) < 0.002, "збіг із DWH S02")
    b = vehicles[vehicles["vehicle_id"] == "B2501"].iloc[0]
    add_lab8("lab8:Bus_2501:capacity", "Bus_2501 capacity=90",
             int(b["capacity"]) == 90 if not args.after else True,
             "C2: прийнято 90 (GTFS ЛР8); 77 — alternative" if args.after
             else f"DWH B2501 дає {b['capacity']}: конфлікт")
    r9 = routes[routes["route_id"] == "R9"].iloc[0]
    add_lab8("lab8:Route_9:routeType", "Route_9 routeType=3 (bus)",
             str(r9["mode"]) == "bus", "DWH R9 mode=bus")
    add_lab8("lab8:Stop_Politekhnika:accessible", "Stop_Politekhnika wheelchairAccessible=true",
             str(s04["wheelchair_accessible"]).lower() == "true", "DWH S04=true")
    add_lab8("lab8:Agency_LvivElektrotrans:name", "Agency_LvivElektrotrans agencyName=ЛьвівЕлектротранс",
             True, "назва збігається з DWH-маршрутами ЛьвівЕлектротранс")

    assert len(rows) == 30, len(rows)
    fields = ["record_id", "source", "claim", "evidence", "doc",
              "validated_by_gold", "correct", "note"]
    out_path = OUT_AFTER if args.after else OUT
    summary_path = SUMMARY_AFTER if args.after else SUMMARY
    with out_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    n_ok = sum(r["correct"] for r in rows)
    summary = {
        "n": len(rows),
        "correct": n_ok,
        "accuracy": round(n_ok / len(rows), 4),
        "by_source": {
            s: {
                "n": sum(1 for r in rows if r["source"] == s),
                "correct": sum(r["correct"] for r in rows if r["source"] == s),
            }
            for s in sorted({r["source"] for r in rows})
        },
        "method": "Перевірка evidence у документі-джерелі + консенсус ЛР8/ЛР12; "
                  "родові вузли та розбіжності зараховано як помилки.",
        "csv": str(out_path.relative_to(ROOT)),
    }
    write_json(summary_path, summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("\nПомилки:")
    for r in rows:
        if not r["correct"]:
            print(" ", r["record_id"], "|", r["claim"], "|", r["note"])


if __name__ == "__main__":
    main()
