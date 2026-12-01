#!/usr/bin/env python3
"""Перевіряє семантичний шар: SQL за метрикою та узгодженість різних шляхів."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "semantic"))
from metrics import build_sql, load_metrics  # noqa: E402

RESULTS = ROOT / "results"
DOCS = ROOT / "docs"
DB = ROOT / "data" / "warehouse.duckdb"


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def main() -> None:
    con = duckdb.connect(str(DB), read_only=True)
    fact = pd.read_parquet(ROOT / "data" / "fact_trip_stop.parquet")
    times = pd.read_parquet(ROOT / "data" / "dim_time.parquet")
    mart = pd.read_parquet(ROOT / "data" / "mart_daily.parquet")

    checks = []

    sql = build_sql("total_passengers")
    sem = scalar(con, sql)
    pandas_val = int(fact["passengers_boarded"].sum())
    mart_val = int(mart["passengers"].sum())
    checks.append({
        "metric": "total_passengers",
        "sql": sql,
        "semantic_value": sem,
        "independent_values": {
            "pandas_fact_sum": pandas_val,
            "mart_daily_sum": mart_val,
        },
        "passed": sem == pandas_val == mart_val,
        "note": "два незалежні шляхи: прямий факт і денний март",
    })

    sql = build_sql("avg_delay_minutes")
    sem = scalar(con, sql)
    pandas_val = round(float(fact["delay_minutes"].mean()), 2)
    checks.append({
        "metric": "avg_delay_minutes",
        "sql": sql,
        "semantic_value": sem,
        "independent_values": {"pandas_mean": pandas_val},
        "passed": abs(float(sem) - pandas_val) < 1e-9,
        "note": "SQL-метрика проти pandas mean",
    })

    sql = build_sql("on_time_rate")
    sem = scalar(con, sql)
    pandas_val = round(100.0 * float(fact["on_time"].mean()), 2)
    checks.append({
        "metric": "on_time_rate",
        "sql": sql,
        "semantic_value": sem,
        "independent_values": {"pandas_mean_pct": pandas_val},
        "passed": abs(float(sem) - pandas_val) < 1e-9,
        "note": "SQL-метрика проти pandas mean(on_time)*100",
    })

    sql = build_sql("peak_delay_ratio")
    sem = scalar(con, sql)
    joined = fact.merge(times[["time_key", "is_peak"]], on="time_key")
    peak = joined[joined["is_peak"]]["delay_minutes"].mean()
    off = joined[~joined["is_peak"]]["delay_minutes"].mean()
    pandas_val = round(float(peak / off), 3)
    checks.append({
        "metric": "peak_delay_ratio",
        "sql": sql,
        "semantic_value": sem,
        "independent_values": {"pandas_peak_over_off": pandas_val},
        "passed": abs(float(sem) - pandas_val) < 1e-9,
        "note": "метрика з обов’язковим join dim_time",
    })

    grouped = con.execute(build_sql(
        "total_passengers", group_by=["month", "route_type"],
        order_by="month, route_type")).fetchdf()
    grouped_rows = [
        {"month": int(r["month"]), "route_type": r["route_type"], "value": int(r["value"])}
        for _, r in grouped.iterrows()
    ]

    output = {
        "metrics_version": load_metrics()["version"],
        "reviewed_at": load_metrics()["reviewed_at"],
        "checks": checks,
        "passed": sum(1 for c in checks if c["passed"]),
        "total": len(checks),
        "grouped_example": grouped_rows,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "semantic_consistency.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")

    doc = load_metrics()
    lines = [
        "# Результат 4. Семантичний шар", "",
        f"Версія `{doc['version']}`; власник: {doc['owner']}; перегляд: "
        f"`{doc['reviewed_at']}`; статус: `{doc['status']}`.", "",
        "## Метрики", "",
        "| Метрика | Визначення | Формула | Одиниця | Власник | Джерела | Обмеження | Статус |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, m in doc["metrics"].items():
        lines.append(
            f"| `{name}` ({m['label_uk']}) | {m['definition']} | `{m['formula']}` | "
            f"{m['unit']} | {m['owner']} | {', '.join(m['sources'])} | {m['limitations']} | "
            f"{m['status']} / {m['reviewed_at']} |")
    lines += [
        "", "## Генерація SQL за назвою метрики", "",
        "Функція `semantic/metrics.py::build_sql(metric, group_by, filters, order_by, limit)` "
        "бере визначення з `semantic/metrics.yml` і додає лише потрібні join-и.", "",
        "```python",
        "from metrics import build_sql",
        "sql = build_sql('total_passengers', group_by=['month', 'route_type'])",
        "```", "",
        "Приклад згенерованого SQL:", "",
        "```sql",
        checks[0]["sql"],
        "```", "",
        "## Узгодженість результатів", "",
        "| Метрика | Значення семантичного шару | Незалежний шлях | Результат |",
        "|---|---:|---|---|",
    ]
    for c in checks:
        indep = "; ".join(f"{k} = {v}" for k, v in c["independent_values"].items())
        lines.append(
            f"| `{c['metric']}` | {c['semantic_value']} | {indep} | "
            f"{'PASS' if c['passed'] else 'FAIL'} |")
    lines += [
        "", f"Узгоджено {output['passed']} з {output['total']} метрик. Для "
        "`total_passengers` однаковий результат отримано двома шляхами: прямим "
        "агрегатом факту та сумою денного марту `mart_daily`; для `avg_delay_minutes`, "
        "`on_time_rate` і `peak_delay_ratio` — SQL-метрикою та pandas.", "",
        "## Метадані", "",
        f"- Власник даних: {doc['owner']}.",
        f"- Стюард: {doc['steward']}.",
        f"- Дата перегляду: {doc['reviewed_at']}; статус: {doc['status']}.",
        "- Джерела: `fact_trip_stop`, `dim_date`, `dim_time`, `dim_route`, "
        "`dim_stop`, `dim_vehicle`, `dim_taxonomy`, `mart_daily`.",
        "- Сирі значення: `results/semantic_consistency.json`.",
    ]
    (DOCS / "semantic_layer.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    con.close()


if __name__ == "__main__":
    main()
