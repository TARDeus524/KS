#!/usr/bin/env python3
"""ELT-завантаження ЛР12: CSV -> DuckDB -> Parquet + звіт про якість."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DATA = ROOT / "data"
DB = DATA / "warehouse.duckdb"
RESULTS = ROOT / "results"
DOCS = ROOT / "docs"

TABLES = [
    "dim_date", "dim_time", "dim_route", "dim_stop",
    "dim_vehicle", "dim_taxonomy", "fact_trip_stop", "mart_daily",
]

LOADS = {
    "dim_date": """
        INSERT INTO dim_date
        SELECT date_key, date, year, quarter, month, month_name, week,
               day_of_week, day_name, is_weekend, is_holiday
        FROM read_csv_auto('{raw}/dim_date.csv', header=true)
    """,
    "dim_time": """
        INSERT INTO dim_time
        SELECT time_key, hour, minute, time_band, is_peak
        FROM read_csv_auto('{raw}/dim_time.csv', header=true)
    """,
    "dim_route": """
        INSERT INTO dim_route
        SELECT route_key, route_id, route_label, route_type, mode, agency,
               is_electric, valid_from, valid_to, is_current
        FROM read_csv_auto('{raw}/dim_route.csv', header=true)
    """,
    "dim_stop": """
        INSERT INTO dim_stop
        SELECT stop_key, stop_id, stop_name, district, is_interchange,
               wheelchair_accessible, latitude, longitude,
               valid_from, valid_to, is_current, scd_version
        FROM read_csv_auto('{raw}/dim_stop.csv', header=true)
    """,
    "dim_vehicle": """
        INSERT INTO dim_vehicle
        SELECT vehicle_key, vehicle_id, mode, capacity, operator, age_years
        FROM read_csv_auto('{raw}/dim_vehicle.csv', header=true)
    """,
    "dim_taxonomy": """
        INSERT INTO dim_taxonomy
        SELECT row_number() OVER (ORDER BY id) AS taxonomy_key,
               id, iri, def_label, def_comment, parent, NULL,
               level, group_name, id = 'NoEvent'
        FROM read_csv_auto('{raw}/dim_taxonomy.csv', header=true)
    """,
    "fact_trip_stop": """
        INSERT INTO fact_trip_stop
        SELECT fact_key, date_key, time_key, route_key, stop_key, vehicle_key,
               taxonomy_key, trip_id, stop_sequence, passengers_boarded,
               passengers_alighted, delay_minutes, travel_time_minutes,
               load_factor, occupancy, revenue_uah, on_time, is_cancelled
        FROM read_csv_auto('{raw}/fact_trip_stop.csv', header=true)
    """,
}

CHECKS = [
    ("C01_not_null_keys_and_measures", "NOT NULL у ключах і мірах", """
        SELECT count(*) FROM fact_trip_stop
        WHERE fact_key IS NULL OR date_key IS NULL OR time_key IS NULL
           OR route_key IS NULL OR stop_key IS NULL OR vehicle_key IS NULL
           OR taxonomy_key IS NULL OR passengers_boarded IS NULL
           OR delay_minutes IS NULL OR revenue_uah IS NULL
           OR load_factor IS NULL OR on_time IS NULL
    """, 0),
    ("C02_unique_fact_key", "Унікальність сурогатного ключа факту", """
        SELECT count(*) - count(DISTINCT fact_key) FROM fact_trip_stop
    """, 0),
    ("C03_fact_rows_ge_1000", "Щонайменше 1000 рядків факту", """
        SELECT count(*) FROM fact_trip_stop
    """, ">=1000"),
    ("C04_passengers_non_negative", "Невід’ємна кількість пасажирів", """
        SELECT count(*) FROM fact_trip_stop
        WHERE passengers_boarded < 0 OR passengers_alighted < 0
    """, 0),
    ("C05_revenue_non_negative", "Невід’ємна виручка", """
        SELECT count(*) FROM fact_trip_stop WHERE revenue_uah < 0
    """, 0),
    ("C06_delay_range_0_120", "Затримка в діапазоні 0..120 хв", """
        SELECT count(*) FROM fact_trip_stop
        WHERE delay_minutes < 0 OR delay_minutes > 120
    """, 0),
    ("C07_load_factor_0_1", "Завантаженість у діапазоні 0..1", """
        SELECT count(*) FROM fact_trip_stop
        WHERE load_factor < 0 OR load_factor > 1
    """, 0),
    ("C08_occupancy_le_capacity", "Заповненість не перевищує місткість ТЗ", """
        SELECT count(*) FROM fact_trip_stop f
        JOIN dim_vehicle v USING(vehicle_key)
        WHERE f.occupancy > v.capacity
    """, 0),
    ("C09_on_time_flag_consistent", "Прапорець on_time узгоджений із затримкою ≤ 3 хв", """
        SELECT count(*) FROM fact_trip_stop
        WHERE on_time <> ((NOT is_cancelled) AND delay_minutes <= 3.0)
    """, 0),
    ("C10_no_orphan_keys", "Немає «сиріт» за 6 зовнішніми ключами", """
        SELECT
          (SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_date d USING(date_key) WHERE d.date_key IS NULL)
        + (SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_time t USING(time_key) WHERE t.time_key IS NULL)
        + (SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_route r USING(route_key) WHERE r.route_key IS NULL)
        + (SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_stop s USING(stop_key) WHERE s.stop_key IS NULL)
        + (SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_vehicle v USING(vehicle_key) WHERE v.vehicle_key IS NULL)
        + (SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_taxonomy x USING(taxonomy_key) WHERE x.taxonomy_key IS NULL)
    """, 0),
    ("C11_stop_scd_date_valid", "Дата факту входить у SCD-інтервал версії зупинки", """
        SELECT count(*) FROM fact_trip_stop f
        JOIN dim_date d USING(date_key)
        JOIN dim_stop s USING(stop_key)
        WHERE NOT (d.date BETWEEN s.valid_from AND s.valid_to)
    """, 0),
    ("C12_route_vehicle_mode_match", "Тип маршруту збігається з типом ТЗ", """
        SELECT count(*) FROM fact_trip_stop f
        JOIN dim_route r USING(route_key)
        JOIN dim_vehicle v USING(vehicle_key)
        WHERE r.mode <> v.mode
    """, 0),
    ("C13_cancelled_zero_measures", "Скасований рейс не має пасажирів і виручки", """
        SELECT count(*) FROM fact_trip_stop
        WHERE is_cancelled AND (passengers_boarded <> 0 OR revenue_uah <> 0)
    """, 0),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def qident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    DOCS.mkdir(exist_ok=True)
    if DB.exists():
        DB.unlink()
    con = duckdb.connect(str(DB))
    ddl = (ROOT / "sql" / "ddl.sql").read_text(encoding="utf-8")
    con.execute(ddl)

    for table, sql in LOADS.items():
        con.execute(sql.format(raw=str(RAW).replace("\\", "/")))
    con.execute("""
        UPDATE dim_taxonomy t
        SET parent_iri = p.iri
        FROM dim_taxonomy p
        WHERE t.parent_id = p.taxonomy_id
    """)
    con.execute("""
        CREATE OR REPLACE TABLE mart_daily AS
        SELECT d.date_key, d.date, d.year, d.month, d.month_name,
               r.route_type,
               sum(f.passengers_boarded) AS passengers,
               sum(f.revenue_uah) AS revenue_uah,
               round(avg(f.delay_minutes), 4) AS avg_delay_minutes,
               avg(CASE WHEN f.on_time THEN 1.0 ELSE 0.0 END) AS on_time_rate,
               count(*) AS observations
        FROM fact_trip_stop f
        JOIN dim_date d USING(date_key)
        JOIN dim_route r USING(route_key)
        GROUP BY ALL
    """)

    checks = []
    for cid, label, sql, expected in CHECKS:
        value = con.execute(sql).fetchone()[0]
        if expected == ">=1000":
            passed = value >= 1000
        else:
            passed = value == expected
        checks.append({
            "id": cid, "check": label, "query": sql.strip(),
            "expected": expected, "actual": value, "passed": bool(passed),
        })

    orphan_queries = {
        "date": "SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_date d USING(date_key) WHERE d.date_key IS NULL",
        "time": "SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_time t USING(time_key) WHERE t.time_key IS NULL",
        "route": "SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_route r USING(route_key) WHERE r.route_key IS NULL",
        "stop": "SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_stop s USING(stop_key) WHERE s.stop_key IS NULL",
        "vehicle": "SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_vehicle v USING(vehicle_key) WHERE v.vehicle_key IS NULL",
        "taxonomy": "SELECT count(*) FROM fact_trip_stop f LEFT JOIN dim_taxonomy x USING(taxonomy_key) WHERE x.taxonomy_key IS NULL",
    }
    orphans = {k: con.execute(v).fetchone()[0] for k, v in orphan_queries.items()}

    counts = {t: con.execute(f"SELECT count(*) FROM {qident(t)}").fetchone()[0] for t in TABLES}
    parquet = {}
    for table in TABLES:
        path = DATA / f"{table}.parquet"
        con.execute(f"COPY {qident(table)} TO '{path.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        parquet[table] = {"file": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)}

    version = json.loads((DATA / "_VERSION.json").read_text(encoding="utf-8"))
    report = {
        "data_version": version["data_version"],
        "generated_at": version["generated_at"],
        "duckdb_version": duckdb.__version__,
        "seed": version["seed"],
        "source": "etl/generate_data.py (синтетичні дані, детермінований seed=42)",
        "db_file": DB.name,
        "row_counts": counts,
        "parquet": parquet,
        "quality_checks": checks,
        "quality_passed": sum(1 for c in checks if c["passed"]),
        "quality_total": len(checks),
        "orphans": orphans,
        "orphan_total": sum(orphans.values()),
    }
    (RESULTS / "load_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Звіт про якість даних ЛР12", "",
        f"Версія даних: `{version['data_version']}`; DuckDB {duckdb.__version__}; "
        f"seed {version['seed']}; джерело — `etl/generate_data.py`.", "",
        "## Обсяги", "",
        "| Таблиця | Рядків | Parquet |", "|---|---:|---|",
    ]
    for t in TABLES:
        lines.append(f"| `{t}` | {counts[t]} | `{parquet[t]['file']}` |")
    lines += [
        "", "## Перевірки якості", "",
        "| ID | Перевірка | Очікування | Факт | Результат |", "|---|---|---|---:|---|",
    ]
    for c in checks:
        lines.append(
            f"| `{c['id']}` | {c['check']} | {c['expected']} | {c['actual']} | "
            f"{'PASS' if c['passed'] else 'FAIL'} |")
    lines += [
        "", f"Пройдено {report['quality_passed']} з {report['quality_total']} перевірок. "
        f"Сумарна кількість «сиріт»: {report['orphan_total']} "
        f"({orphans}).", "",
        "## Версія та відтворення", "",
        f"- `data/_VERSION.json` — версія `{version['data_version']}`.",
        "- `etl/generate_data.py` — генератор сирих CSV (seed=42).",
        "- `etl/load.py` — DDL, завантаження, перевірки, експорт Parquet.",
        "- `sql/ddl.sql` — зіркова схема з зовнішніми ключами.",
    ]
    (DOCS / "data_quality.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "rows": counts, "checks": f"{report['quality_passed']}/{report['quality_total']}",
        "orphans": orphans, "parquet": list(parquet),
    }, ensure_ascii=False, indent=2))
    con.close()


if __name__ == "__main__":
    main()
