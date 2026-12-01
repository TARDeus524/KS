# -*- coding: utf-8 -*-
"""R2: ручна розмітка 100 пар (dev 50 / test 50).

Позитиви — канонічні групи (та сама сутність у різних джерелах/версіях SCD).
Негативи — складні near-miss пари: різний режим транспорту, номер, підклас,
generic vs specific. Розмітка зроблена людиною за інвентарем; файл-
артефакт — quality/pairs_gold.csv. Скрипт лише фіксує розмітку детерміновано.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "quality"))

from common import DATA, QUALITY, load_json, write_json  # noqa: E402
import dedup  # noqa: E402

GOLD = QUALITY / "pairs_gold.csv"
MANIFEST = DATA / "pairs_gold_manifest.json"


def p(left, right, label, subtype, reason):
    return {
        "left_id": left,
        "right_id": right,
        "gold_label": label,
        "subtype": subtype,
        "reason": reason,
    }


def class_pairs(rows):
    """Пари класів ЛР8 ↔ таксономії ЛР12 з тим самим локальним ім'ям."""
    by_local = {}
    for r in rows:
        if r["kind"] != "class":
            continue
        local = str(r.get("uri", "")).rstrip("/").rsplit("#", 1)[-1]
        by_local.setdefault(local, []).append(r)
    out = []
    for local, rs in sorted(by_local.items()):
        l8 = [r for r in rs if r["source"] == "lab8"]
        l12 = [r for r in rs if r["source"] == "lab12"]
        if l8 and l12:
            out.append(
                p(
                    l8[0]["id"],
                    l12[0]["id"],
                    1,
                    "class_same_iri",
                    f"той самий клас {local}: однаковий IRI/локальне ім'я",
                )
            )
    return out


def positives(rows):
    out = []
    # класи: відбираємо кожен третій, щоб не перевантажувати gold легкими парами
    cp = class_pairs(rows)
    out += [cp[i] for i in range(0, len(cp), 3)][:20]
    # зупинки
    out += [
        p("lab8:Stop_Vokzal", "lab12:stop:S01:v1", 1, "stop_cross_source", "Вокзал: RDF ЛР8 ↔ DWH ЛР12"),
        p("lab8:Stop_Vokzal", "lab13:stop-vokzal", 1, "stop_cross_source", "Вокзал: RDF ↔ витяг ЛР13 (транслітерація)"),
        p("lab12:stop:S01:v1", "lab13:stop-vokzal", 1, "stop_cross_source", "Вокзал: DWH ↔ витяг"),
        p("lab8:Stop_Rynok", "lab12:stop:S02:v1", 1, "stop_cross_source", "Площа Ринок: RDF ↔ DWH"),
        p("lab8:Stop_Universytet", "lab12:stop:S03:v1", 1, "stop_cross_source", "Університет: RDF ↔ DWH v1"),
        p("lab8:Stop_Universytet", "lab12:stop:S03:v2", 1, "stop_cross_source", "Університет: RDF ↔ DWH v2"),
        p("lab12:stop:S03:v1", "lab12:stop:S03:v2", 1, "scd_version", "SCD-версії тієї самої зупинки S03"),
        p("lab8:Stop_Politekhnika", "lab12:stop:S04:v1", 1, "stop_cross_source", "Політехніка: RDF ↔ DWH"),
        p("lab12:stop:S07:v1", "lab13:stop-sykhiv", 1, "stop_cross_source", "Сихів: DWH ↔ витяг"),
        p("lab12:stop:S07:v2", "lab13:stop-sykhiv", 1, "stop_cross_source", "Сихів: DWH v2 ↔ витяг"),
        p("lab12:stop:S07:v1", "lab12:stop:S07:v2", 1, "scd_version", "SCD-версії S07"),
        p("lab12:stop:S13:v1", "lab13:stop-holosko", 1, "stop_cross_source", "Голоско"),
        p("lab12:stop:S14:v1", "lab13:stop-klepariv", 1, "stop_cross_source", "Клепарів"),
        p("lab12:stop:S15:v1", "lab12:stop:S15:v2", 1, "scd_version", "SCD-версії S15"),
        p("lab12:stop:S15:v1", "lab13:stop-pidzamche", 1, "stop_cross_source", "Підзамче v1"),
        p("lab12:stop:S15:v2", "lab13:stop-pidzamche", 1, "stop_cross_source", "Підзамче v2"),
        p("lab12:stop:S16:v1", "lab13:stop-lychakiv", 1, "stop_cross_source", "Личаків"),
        p("lab12:stop:S24:v1", "lab13:stop-bohdanivka", 1, "stop_cross_source", "Богданівка"),
        p("lab12:stop:S11:v1", "lab12:stop:S11:v2", 1, "scd_version", "SCD-версії S11"),
    ]
    # маршрути
    out += [
        p("lab8:Route_9", "lab12:route:R9", 1, "route_same_mode", "автобус №9: RDF ↔ DWH"),
        p("lab8:Route_25", "lab12:route:R25", 1, "route_same_mode", "автобус №25: RDF ↔ DWH"),
        p("lab12:route:Tr24", "lab13:route-24", 1, "route_same_mode", "тролейбус №24"),
        p("lab12:route:Tr24", "lab13:route-trolley-24", 1, "route_same_mode", "тролейбус №24 (mode-specific)"),
        p("lab13:route-24", "lab13:route-trolley-24", 1, "route_intra_source", "той самий тролейбусний маршрут 24"),
        p("lab13:route-2", "lab13:route-trolley-2", 1, "route_intra_source", "той самий тролейбусний маршрут 2"),
        p("lab12:route:T8", "lab13:route-tram-8", 1, "route_same_mode", "трамвай №8"),
        p("lab13:route-9", "lab13:route-trolley-9", 1, "route_intra_source", "той самий тролейбусний маршрут 9"),
    ]
    # перевізники
    out += [
        p("lab8:Agency_LvivAvtobus", "lab12:agency:ЛьвівАвтобус", 1, "agency_alias", "ЛьвівАвтобус: RDF ↔ DWH"),
        p("lab8:Agency_LvivElektrotrans", "lab12:agency:ЛьвівЕлектротранс", 1, "agency_alias", "ЛьвівЕлектротранс: RDF ↔ DWH"),
        p("lab8:Agency_LvivElektrotrans", "lab13:agency-lvivelektrotrans", 1, "agency_alias", "ЛьвівЕлектротранс: RDF ↔ витяг"),
        p("lab12:agency:ЛьвівЕлектротранс", "lab13:agency-lvivelektrotrans", 1, "agency_alias", "ЛьвівЕлектротранс: DWH ↔ витяг"),
        p("lab13:agency-lvivelektrotrans", "lab13:agency-elektrontrans", 1, "agency_alias", "скорочений/повний варіант назви"),
    ]
    # ТЗ та вулиці
    out += [
        p("lab8:Bus_2501", "lab12:vehicle:B2501", 1, "vehicle_same_id", "B2501: RDF ↔ DWH (конфлікт capacity — окремо)"),
        p("lab13:street-mitskevycha", "lab13:street-adama-mitskevycha", 1, "street_alias", "вул. Міцкевича / Адама Міцкевича"),
        p("lab13:street-horodotska", "lab13:street-horodotskiy", 1, "street_alias", "Городоцька / Городоцький"),
        p("lab13:street-lychakivska", "lab13:street-lychakivskiy", 1, "street_alias", "Личаківська / Личаківський"),
        p("lab13:street-franka", "lab13:street-ivana-franka", 1, "street_alias", "Франка / Івана Франка"),
    ]
    return out


def negatives(rows):
    out = [
        # маршрути: той самий номер, інший режим / інший номер
        p("lab13:route-9", "lab12:route:R9", 0, "route_mode_conflict", "№9, але витяг — тролейбус, DWH — автобус"),
        p("lab13:route-trolley-9", "lab12:route:R9", 0, "route_mode_conflict", "тролейбус №9 ≠ автобус №9"),
        p("lab13:route-trolley-25", "lab12:route:R25", 0, "route_mode_conflict", "тролейбус №25 ≠ автобус №25"),
        p("lab13:route-2", "lab12:route:T2", 0, "route_mode_conflict", "тролейбус №2 ≠ трамвай №2"),
        p("lab13:route-tram-4", "lab13:route-trolley-4", 0, "route_mode_conflict", "трамвай №4 ≠ тролейбус №4"),
        p("lab13:route-24", "lab13:route-2", 0, "route_number_conflict", "№24 ≠ №2"),
        p("lab13:route-9", "lab13:route-12", 0, "route_number_conflict", "№9 ≠ №12"),
        p("lab12:route:Tr24", "lab12:route:Tr30", 0, "route_number_conflict", "№24 ≠ №30"),
        p("lab8:Route_9", "lab13:route-12", 0, "route_number_conflict", "автобус №9 ≠ №12"),
        p("lab8:Route_31", "lab13:route-31", 0, "route_ambiguous_mode", "у витягу режим №31 неоднозначний; консервативно не зливаємо"),
        p("lab13:route-6", "lab12:route:T6", 0, "route_ambiguous_mode", "у витягу №6 змішано трамвай/тролейбус; не зливаємо"),
        p("lab8:Route_25", "lab13:route-trolley-25", 0, "route_mode_conflict", "автобус №25 ≠ тролейбус №25"),
        # зупинки: різні об'єкти / різні SCD
        p("lab8:Stop_Vokzal", "lab13:stop-aeroport", 0, "stop_different", "Вокзал ≠ Аеропорт"),
        p("lab8:Stop_Vokzal", "lab13:stop-stantsiia", 0, "stop_different", "Вокзал ≠ родова «станція»"),
        p("lab12:stop:S01:v1", "lab12:stop:S02:v1", 0, "stop_different", "S01 Вокзал ≠ S02 Площа Ринок"),
        p("lab12:stop:S03:v1", "lab12:stop:S04:v1", 0, "stop_different", "S03 ≠ S04"),
        p("lab12:stop:S13:v1", "lab12:stop:S14:v1", 0, "stop_different", "Голоско ≠ Клепарів"),
        p("lab13:stop-lychakiv", "lab13:stop-sykhiv", 0, "stop_different", "Личаків ≠ Сихів"),
        p("lab13:stop-holosko", "lab13:stop-klepariv", 0, "stop_different", "Голоско ≠ Клепарів"),
        p("lab12:stop:S16:v1", "lab12:stop:S24:v1", 0, "stop_different", "Личаків ≠ Богданівка"),
        p("lab12:stop:S05:v1", "lab13:stop-aeroport", 0, "stop_different", "Зелена ≠ Аеропорт"),
        p("lab12:stop:S06:v1", "lab13:stop-aeroport", 0, "stop_different", "Площа Франка ≠ Аеропорт"),
        p("lab13:stop-soborna", "lab13:stop-stantsiia", 0, "stop_different", "Соборна ≠ родова «станція»"),
        # класи: підкласи/споріднені, але не тотожні
        p("lab8class:Stop", "lab8class:AccessibleStop", 0, "class_subclass", "AccessibleStop ⊂ Stop"),
        p("lab8class:Bus", "lab8class:BusRoute", 0, "class_related", "автобус ≠ автобусний маршрут"),
        p("lab8class:Tram", "lab8class:TramRoute", 0, "class_related", "трамвай ≠ трамвайний маршрут"),
        p("lab8class:Trip", "lab8class:DelayedTrip", 0, "class_subclass", "DelayedTrip ⊂ Trip"),
        p("lab8class:Vehicle", "lab8class:VehicleFailure", 0, "class_related", "ТЗ ≠ поломка ТЗ"),
        p("lab8class:Recommendation", "lab8class:DispatchDecision", 0, "class_related", "рекомендація ≠ рішення"),
        p("lab8class:TransportRoute", "lab8class:TrolleybusRoute", 0, "class_subclass", "TrolleybusRoute ⊂ TransportRoute"),
        p("lab8class:Passenger", "lab8class:PassengerFlow", 0, "class_related", "пасажир ≠ пасажиропотік"),
        p("lab8class:TransportState", "lab8class:DelayedState", 0, "class_subclass", "DelayedState ⊂ TransportState"),
        p("lab8class:DataAsset", "lab8class:GTFSDataset", 0, "class_subclass", "GTFSDataset ⊂ DataAsset"),
        p("lab8class:Vehicle", "lab8class:Trolleybus", 0, "class_subclass", "Trolleybus ⊂ Vehicle"),
        # ТЗ
        p("lab12:vehicle:B2501", "lab12:vehicle:B2504", 0, "vehicle_number_conflict", "B2501 ≠ B2504"),
        p("lab12:vehicle:T2502", "lab12:vehicle:T2506", 0, "vehicle_number_conflict", "T2502 ≠ T2506"),
        p("lab8:Bus_2501", "lab12:vehicle:B2504", 0, "vehicle_number_conflict", "B2501 ≠ B2504"),
        p("lab8:Bus_2502", "lab12:vehicle:B2501", 0, "vehicle_number_conflict", "B2502 ≠ B2501"),
        # перевізники / вулиці / джерела
        p("lab8:Agency_LvivAvtobus", "lab13:agency-lvivelektrotrans", 0, "agency_different", "різні перевізники"),
        p("lab13:agency-pereviznyk", "lab13:agency-ut-lmr", 0, "agency_different", "родовий перевізник ≠ управління ЛМР"),
        p("lab13:street-mitskevycha", "lab13:street-horodotska", 0, "street_different", "різні вулиці"),
        p("lab13:street-franka", "lab13:street-halytska", 0, "street_different", "різні вулиці"),
        p("lab13:dataset-gtfs", "lab13:dataset-transmodel", 0, "dataset_different", "GTFS ≠ Transmodel"),
        p("lab8:Network_Lviv", "lab13:network-transport", 0, "generic_vs_specific", "конкретна мережа ≠ родовий вузол"),
    ]
    return out


def main():
    rows = load_json(DATA / "inventory.json")
    pos = positives(rows)
    neg = negatives(rows)
    # рівно 56 позитивів / 44 негативи = 100
    # класи — перші 20 у списку; лишаємо 19 класів і всі не-класові позитиви
    pos = pos[:19] + pos[20:]
    pos = pos[:56]
    neg = neg[:44]
    pairs = pos + neg
    # перевірка унікальності
    seen = set()
    for x in pairs:
        key = tuple(sorted((x["left_id"], x["right_id"])))
        assert key not in seen, key
        seen.add(key)
    ids = {r["id"]: r for r in rows}
    for x in pairs:
        assert x["left_id"] in ids, x["left_id"]
        assert x["right_id"] in ids, x["right_id"]

    # стратифікований поділ: кожен другий у dev/test
    for label in (1, 0):
        group = [x for x in pairs if x["gold_label"] == label]
        group.sort(key=lambda x: (x["left_id"], x["right_id"]))
        for i, x in enumerate(group):
            x["split"] = "dev" if i % 2 == 0 else "test"
    for i, x in enumerate(pairs, 1):
        x["pair_id"] = f"P{i:03d}"
    # перевірка 50/50
    assert sum(1 for x in pairs if x["split"] == "dev") == 50
    assert sum(1 for x in pairs if x["split"] == "test") == 50

    fields = [
        "pair_id",
        "split",
        "left_id",
        "right_id",
        "left_label",
        "right_label",
        "gold_label",
        "subtype",
        "reason",
    ]
    out = []
    for x in pairs:
        out.append(
            {
                **x,
                "left_label": ids[x["left_id"]]["label"],
                "right_label": ids[x["right_id"]]["label"],
            }
        )
    with GOLD.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for x in out:
            w.writerow({k: x.get(k, "") for k in fields})
    manifest = {
        "date": "2026-11-30",
        "pairs": len(out),
        "dev": 50,
        "test": 50,
        "positives": sum(1 for x in out if x["gold_label"] == 1),
        "negatives": sum(1 for x in out if x["gold_label"] == 0),
        "subtypes": {
            s: sum(1 for x in out if x["subtype"] == s)
            for s in sorted({x["subtype"] for x in out})
        },
        "labeling": "Ручна розмітка за канонічним мапінгом і near-miss аналізом; "
                     "LLM-суддя перевіряє лише спірні пари (окремий артефакт).",
    }
    write_json(MANIFEST, manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))

    # одразу перевіряємо, чи blocking покриває позитиви
    cand = dedup.build_candidates(rows)
    ckeys = {tuple(sorted((c["left_id"], c["right_id"]))) for c in cand}
    missing = [
        x["pair_id"] for x in out
        if x["gold_label"] == 1
        and tuple(sorted((x["left_id"], x["right_id"]))) not in ckeys
    ]
    print(f"candidate pairs: {len(cand)}; missing positive gold pairs: {len(missing)}")
    if missing:
        print("MISSING:", missing)


if __name__ == "__main__":
    main()
