#!/usr/bin/env python3
"""Детермінований генератор сирих даних ЛР12.

Домен: інтелектуальне управління міською мобільністю (Львів).
Зерно: одне спостереження «рейс -- зупинка -- час» у межах 60 днів
(2026-09-01 .. 2026-10-30), 40 спостережень на день = 2400 рядків факту.

Усі випадкові величини генеруються з фіксованим seed, тому повторний запуск
дає ті самі файли. Таксономія читається з ЛР9 (CSV-експорт онтології ЛР7):
https://knowledge.uni.lviv.ua/mobility#<Class>.
"""
from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

SEED = 42
START = date(2026, 9, 1)
END = date(2026, 10, 30)
PER_DAY = 40
DATA_VERSION = "lab12-v1.0.0"
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
TAXONOMY_SRC = ROOT.parent / "Lab9" / "data" / "nodes_classes.csv"

HOLIDAYS = {"2026-10-14"}  # День захисників і захисниць України

MONTH_NAMES = {
    1: "січень", 2: "лютий", 3: "березень", 4: "квітень",
    5: "травень", 6: "червень", 7: "липень", 8: "серпень",
    9: "вересень", 10: "жовтень", 11: "листопад", 12: "грудень",
}
DAY_NAMES = ["понеділок", "вівторок", "середа", "четвер", "п’ятниця", "субота", "неділя"]

ROUTES = [
    ("R9", "Автобус №9", "bus", "ЛьвівАвтобус"),
    ("R25", "Автобус №25", "bus", "ЛьвівАвтобус"),
    ("R35", "Автобус №35", "bus", "ЛьвівАвтобус"),
    ("R41", "Автобус №41", "bus", "ЛьвівАвтобус"),
    ("T2", "Трамвай №2", "tram", "ЛьвівЕлектротранс"),
    ("T6", "Трамвай №6", "tram", "ЛьвівЕлектротранс"),
    ("T8", "Трамвай №8", "tram", "ЛьвівЕлектротранс"),
    ("Tr22", "Тролейбус №22", "trolleybus", "ЛьвівЕлектротранс"),
    ("Tr24", "Тролейбус №24", "trolleybus", "ЛьвівЕлектротранс"),
    ("Tr30", "Тролейбус №30", "trolleybus", "ЛьвівЕлектротранс"),
    ("Tr33", "Тролейбус №33", "trolleybus", "ЛьвівЕлектротранс"),
    ("R53", "Автобус №53", "bus", "ЛьвівАвтобус"),
]

STOPS = [
    ("S01", "Вокзал", "Залізничний", True, True, 49.8397, 23.9944),
    ("S02", "Площа Ринок", "Галицький", True, False, 49.8419, 24.0315),
    ("S03", "Університет", "Галицький", False, True, 49.8405, 24.0223),
    ("S04", "Політехніка", "Галицький", False, True, 49.8356, 24.0120),
    ("S05", "Зелена", "Галицький", False, False, 49.8334, 24.0071),
    ("S06", "Площа Франка", "Галицький", True, False, 49.8389, 24.0229),
    ("S07", "Сихів", "Сихівський", True, True, 49.7870, 24.0412),
    ("S08", "Шувар", "Сихівський", False, True, 49.8008, 24.0552),
    ("S09", "Санта-Барбара", "Сихівський", False, False, 49.8075, 24.0468),
    ("S10", "Городоцька", "Залізничний", False, False, 49.8359, 23.9832),
    ("S11", "Любінська", "Залізничний", False, True, 49.8319, 23.9868),
    ("S12", "Рясне", "Шевченківський", True, True, 49.8660, 23.9263),
    ("S13", "Голоско", "Шевченківський", False, False, 49.8684, 23.9680),
    ("S14", "Клепарів", "Шевченківський", False, True, 49.8596, 23.9682),
    ("S15", "Підзамче", "Шевченківський", False, False, 49.8597, 24.0420),
    ("S16", "Личаків", "Личаківський", False, True, 49.8487, 24.0674),
    ("S17", "Винники", "Личаківський", True, False, 49.8151, 24.1297),
    ("S18", "Знесіння", "Личаківський", False, True, 49.8645, 24.0713),
    ("S19", "Погулянка", "Личаківський", False, False, 49.8280, 24.0795),
    ("S20", "Франківський", "Франківський", False, True, 49.8290, 24.0190),
    ("S21", "Стрийська", "Франківський", True, True, 49.8123, 24.0340),
    ("S22", "Південний", "Франківський", False, False, 49.8077, 24.0244),
    ("S23", "Кульпарків", "Франківський", False, True, 49.8165, 23.9950),
    ("S24", "Богданівка", "Франківський", False, False, 49.8240, 23.9860),
]

EVENT_WEIGHTS = [
    ("NoEvent", 0.60),
    ("Congestion", 0.14),
    ("Roadwork", 0.08),
    ("WeatherEvent", 0.06),
    ("VehicleFailure", 0.06),
    ("PassengerSurge", 0.06),
]

BANDS = [
    ("peak_am", [7, 8], 4.8, 0.72),
    ("offpeak", [12, 13], 1.6, 0.48),
    ("peak_pm", [17, 18], 5.8, 0.78),
    ("night", [22, 23], 0.9, 0.24),
]

EVENT_DELAY = {
    "NoEvent": 0.0,
    "Congestion": 9.0,
    "Roadwork": 4.8,
    "WeatherEvent": 3.4,
    "VehicleFailure": 11.0,
    "PassengerSurge": 2.1,
}


def load_taxonomy() -> list[dict]:
    rows = []
    with TAXONOMY_SRC.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["def_label"].strip() and row["iri"].startswith("https://knowledge.uni.lviv.ua/"):
                rows.append(row)
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        chain, cur, guard = [], r["id"], 0
        while cur in by_id and guard < 20:
            chain.append(cur)
            cur = by_id[cur]["parent"]
            guard += 1
        r["level"] = len(chain) - 1
        r["group_name"] = by_id[chain[-1]]["def_label"] if chain else r["def_label"]
    rows.append({
        "id": "NoEvent",
        "iri": "https://knowledge.uni.lviv.ua/mobility#NoEvent",
        "kind": "Class",
        "def_label": "Без події",
        "def_comment": "Синтетичне розширення виміру таксономії: спостереження без зафіксованої події на мережі.",
        "def_source": "ЛР12 (розширення таксономії ЛР5/ЛР7)",
        "def_version": "1.1",
        "parent": "Event",
        "level": by_id["Event"]["level"] + 1,
        "group_name": "Транспортна система",
    })
    rows.sort(key=lambda r: r["id"])
    return rows


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_dimensions() -> tuple[dict, list[dict], list[dict], list[dict], list[dict]]:
    rng = random.Random(SEED)

    dates = []
    d = START
    while d <= END:
        dates.append({
            "date_key": int(d.strftime("%Y%m%d")),
            "date": d.isoformat(),
            "year": d.year,
            "quarter": (d.month - 1) // 3 + 1,
            "month": d.month,
            "month_name": MONTH_NAMES[d.month],
            "week": d.isocalendar().week,
            "day_of_week": d.weekday(),
            "day_name": DAY_NAMES[d.weekday()],
            "is_weekend": d.weekday() >= 5,
            "is_holiday": d.isoformat() in HOLIDAYS,
        })
        d += timedelta(days=1)

    times = []
    for minute_of_day in range(0, 24 * 60, 5):
        hour, minute = divmod(minute_of_day, 60)
        if 7 <= hour < 9:
            band, peak = "peak_am", True
        elif 17 <= hour < 19:
            band, peak = "peak_pm", True
        elif hour >= 22 or hour < 6:
            band, peak = "night", False
        else:
            band, peak = "offpeak", False
        times.append({
            "time_key": minute_of_day,
            "hour": hour,
            "minute": minute,
            "time_band": band,
            "is_peak": peak,
        })

    routes = []
    for idx, (rid, label, mode, agency) in enumerate(ROUTES, start=1):
        routes.append({
            "route_key": idx,
            "route_id": rid,
            "route_label": label,
            "route_type": mode,
            "mode": mode,
            "agency": agency,
            "is_electric": mode in {"tram", "trolleybus"},
            "valid_from": "2026-01-01",
            "valid_to": "2026-12-31",
            "is_current": True,
        })

    stops = []
    stop_key = 1
    for idx, (sid, name, district, interchange, accessible, lat, lon) in enumerate(STOPS):
        if idx in {2, 6, 10, 14}:
            stops.append({
                "stop_key": stop_key, "stop_id": sid, "stop_name": name,
                "district": district, "is_interchange": interchange,
                "wheelchair_accessible": accessible, "latitude": lat, "longitude": lon,
                "valid_from": "2026-01-01", "valid_to": "2026-09-30",
                "is_current": False, "scd_version": 1,
            })
            stop_key += 1
            stops.append({
                "stop_key": stop_key, "stop_id": sid, "stop_name": name,
                "district": district, "is_interchange": interchange,
                "wheelchair_accessible": not accessible, "latitude": lat, "longitude": lon,
                "valid_from": "2026-10-01", "valid_to": "9999-12-31",
                "is_current": True, "scd_version": 2,
            })
            stop_key += 1
        else:
            stops.append({
                "stop_key": stop_key, "stop_id": sid, "stop_name": name,
                "district": district, "is_interchange": interchange,
                "wheelchair_accessible": accessible, "latitude": lat, "longitude": lon,
                "valid_from": "2026-01-01", "valid_to": "9999-12-31",
                "is_current": True, "scd_version": 1,
            })
            stop_key += 1

    vehicles = []
    for idx in range(1, 37):
        mode = ["bus", "bus", "tram", "trolleybus"][idx % 4]
        prefix = {"bus": "B", "tram": "T", "trolleybus": "TB"}[mode]
        vehicles.append({
            "vehicle_key": idx,
            "vehicle_id": f"{prefix}{2500 + idx}",
            "mode": mode,
            "capacity": 70 + (idx * 7) % 51,
            "operator": "ЛьвівЕлектротранс" if mode != "bus" else "ЛьвівАвтобус",
            "age_years": 1 + (idx * 3) % 17,
        })

    return {
        "dates": dates, "times": times, "routes": routes,
        "stops": stops, "vehicles": vehicles,
    }, dates, times, routes, stops


def pick_event(rng: random.Random) -> str:
    x = rng.random()
    acc = 0.0
    for name, weight in EVENT_WEIGHTS:
        acc += weight
        if x <= acc:
            return name
    return "NoEvent"


def stop_key_for_date(stops: list[dict], stop_id: str, d: date) -> int:
    iso = d.isoformat()
    matches = [s for s in stops if s["stop_id"] == stop_id and s["valid_from"] <= iso <= s["valid_to"]]
    return matches[0]["stop_key"]


def main() -> None:
    rng = random.Random(SEED)
    dims, dates, times, routes, stops = build_dimensions()
    vehicles = dims["vehicles"]
    taxonomy = load_taxonomy()

    write_csv(RAW / "dim_date.csv", list(dates[0].keys()), dates)
    write_csv(RAW / "dim_time.csv", list(times[0].keys()), times)
    write_csv(RAW / "dim_route.csv", list(routes[0].keys()), routes)
    write_csv(RAW / "dim_stop.csv", list(stops[0].keys()), stops)
    write_csv(RAW / "dim_vehicle.csv", list(vehicles[0].keys()), vehicles)
    write_csv(RAW / "dim_taxonomy.csv", list(taxonomy[0].keys()), taxonomy)

    time_by_band = {}
    for band, hours, _, _ in BANDS:
        time_by_band[band] = [t for t in times if t["hour"] in hours]

    stop_lookup = {s["stop_id"]: s for s in stops if s["is_current"]}
    stop_ids = sorted({s["stop_id"] for s in stops})
    route_by_key = {r["route_key"]: r for r in routes}
    vehicles_by_mode = {}
    for v in vehicles:
        vehicles_by_mode.setdefault(v["mode"], []).append(v)

    facts = []
    fact_key = 1
    for day in dates:
        d = date.fromisoformat(day["date"])
        weather_bad = day["month"] == 10 and day["day_of_week"] in {0, 2, 4}
        for band, hours, base_delay, base_load in BANDS:
            for _ in range(PER_DAY // len(BANDS)):
                route = routes[rng.randrange(len(routes))]
                vehicle = vehicles_by_mode[route["mode"]][rng.randrange(len(vehicles_by_mode[route["mode"]]))]
                stop_id = stop_ids[rng.randrange(len(stop_ids))]
                event = pick_event(rng)
                t = time_by_band[band][rng.randrange(len(time_by_band[band]))]

                delay = base_delay + EVENT_DELAY[event] + rng.gauss(0, 1.8)
                if weather_bad and event in {"NoEvent", "WeatherEvent"}:
                    delay += 1.4
                if day["is_weekend"]:
                    delay += 1.1
                    load_penalty = -0.10
                else:
                    load_penalty = 0.0
                delay = max(0.0, min(120.0, round(delay, 1)))

                cancelled = event == "VehicleFailure" and rng.random() < 0.22
                capacity = vehicle["capacity"]
                if cancelled:
                    load = 0.0
                else:
                    load = base_load + load_penalty + rng.uniform(-0.16, 0.13)
                    if event == "PassengerSurge":
                        load += 0.12
                    if event == "Congestion":
                        load -= 0.03
                    load = max(0.05, min(0.99, load))
                load = round(load, 3)
                occupancy = int(round(load * capacity))
                if cancelled:
                    boarded = alighted = 0
                else:
                    boarded = int(round(occupancy * rng.uniform(0.25, 0.68)))
                    alighted = int(round(occupancy * rng.uniform(0.18, 0.55)))
                fare = 12.0 if route["mode"] == "bus" else 10.0
                revenue = round(boarded * fare, 2)
                travel_time = 0.0 if cancelled else round(2.5 + 0.55 * delay + rng.uniform(0.5, 2.5), 1)
                on_time = (not cancelled) and delay <= 3.0

                facts.append({
                    "fact_key": fact_key,
                    "date_key": day["date_key"],
                    "time_key": t["time_key"],
                    "route_key": route["route_key"],
                    "stop_key": stop_key_for_date(stops, stop_id, d),
                    "vehicle_key": vehicle["vehicle_key"],
                    "taxonomy_key": next(i for i, x in enumerate(taxonomy, start=1) if x["id"] == event),
                    "trip_id": f"TR{route['route_id']}_{day['date'].replace('-', '')}_{band}",
                    "stop_sequence": 1 + (fact_key * 7) % 18,
                    "passengers_boarded": boarded,
                    "passengers_alighted": alighted,
                    "delay_minutes": delay,
                    "travel_time_minutes": travel_time,
                    "load_factor": load,
                    "occupancy": occupancy,
                    "revenue_uah": revenue,
                    "on_time": on_time,
                    "is_cancelled": cancelled,
                })
                fact_key += 1

    write_csv(RAW / "fact_trip_stop.csv", list(facts[0].keys()), facts)
    (ROOT / "data" / "_VERSION.json").write_text(json.dumps({
        "data_version": DATA_VERSION,
        "generated_at": "2026-11-23",
        "generator": "etl/generate_data.py",
        "seed": SEED,
        "date_range": [START.isoformat(), END.isoformat()],
        "fact_rows": len(facts),
        "dim_rows": {k: len(v) for k, v in dims.items()},
        "taxonomy_rows": len(taxonomy),
        "synthetic": True,
        "notes": "Синтетичні дані для навчальної роботи; генератор детермінований (seed=42).",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print("generated", len(facts), "facts;", Counter(f["fact_key"] for f in facts).most_common(1))
    print("taxonomy classes:", len(taxonomy))
    print("event distribution:", Counter(f["taxonomy_key"] for f in facts).most_common())


if __name__ == "__main__":
    main()
