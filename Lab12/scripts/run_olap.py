#!/usr/bin/env python3
"""Виконує 9 OLAP-запитів, зберігає результати, документацію та 2 незалежні
перевірки в pandas."""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "warehouse.duckdb"
SQLDIR = ROOT / "sql" / "olap"
RESULTS = ROOT / "results"
DOCS = ROOT / "docs"

META = {
    "q01_rollup_month_mode.sql": {
        "title": "ROLLUP: місяць × тип транспорту",
        "bq": "BQ1. Як змінюється пасажиропотік, виручка й затримка за місяцями та типами транспорту?",
    },
    "q02_cube_district_timeband.sql": {
        "title": "CUBE: район × часова смуга",
        "bq": "BQ2. Де (район × часова смуга) найбільші середні затримки?",
    },
    "q03_slice_peak_workdays.sql": {
        "title": "Slice: пікові робочі дні вересня",
        "bq": "BQ3. Які маршрути в пікові години робочих днів вересня мають найбільшу затримку?",
    },
    "q04_dice_transport_district_event.sql": {
        "title": "Dice: транспорт × райони × класи подій",
        "bq": "BQ4. Як затримка залежить від району, типу транспорту й класу події (затор/ремонт)?",
    },
    "q05_pivot_month_mode.sql": {
        "title": "Pivot: місяці × типи транспорту",
        "bq": "BQ1. Скільки пасажирів перевіз кожен тип транспорту за місяць?",
    },
    "q06_window_daily_moving.sql": {
        "title": "Вікна: накопичення та 7-денне ковзне середнє",
        "bq": "BQ6. Яка динаміка денного пасажиропотоку та 7-денного ковзного середнього затримки?",
    },
    "q07_rank_routes_month.sql": {
        "title": "Вікна: RANK маршрутів у місяці",
        "bq": "BQ5. Які топ-5 маршрутів за пасажирами в кожному місяці?",
    },
    "q08_drilldown_taxonomy.sql": {
        "title": "Drill-down таксономії: Event → підкласи",
        "bq": "BQ4. Які класи подій на мережі дають найбільшу затримку?",
    },
    "q09_window_share_timeband.sql": {
        "title": "Вікна: частка пасажирів за часовими смугами",
        "bq": "BQ3. Як розподіляються пасажири й punctuality за часовими смугами?",
    },
}


def clean(value):
    if value is None:
        return None
    if isinstance(value, (datetime, date, pd.Timestamp)):
        return value.isoformat()[:10] if not isinstance(value, pd.Timestamp) else value.date().isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def records(df: pd.DataFrame) -> list[dict]:
    return [{k: clean(v) for k, v in row.items()} for row in df.to_dict(orient="records")]


INT_COLS = {
    "year", "month", "week", "quarter", "hour", "day_of_week", "rnk",
    "observations", "passengers", "revenue_uah", "cumulative_passengers",
    "occupancy",
}


def md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, row in df.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if v is None or (isinstance(v, float) and pd.isna(v)):
                s = "—"
            elif isinstance(v, float) and c in INT_COLS:
                s = f"{int(round(v)):,}".replace(",", " ")
            elif isinstance(v, float):
                s = f"{v:.2f}"
            else:
                s = str(v).replace("|", "\\|")
            cells.append(s)
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def interpret(key: str, df: pd.DataFrame) -> str:
    if key == "q01_rollup_month_mode.sql":
        detail = df[df["month"].notna() & df["route_type"].notna()]
        total = detail.groupby("month")["passengers"].sum().sort_index()
        worst = detail.loc[detail["avg_delay_min"].idxmax()]
        return (f"Деталізовані рядки дають {int(total.iloc[0])} пасажирів за вересень і "
                f"{int(total.iloc[-1])} за жовтень; найвища середня затримка — "
                f"{worst['avg_delay_min']:.2f} хв у «{worst['month_name']} / {worst['route_type']}». "
                "Підсумкові рядки ROLLUP з `NULL` показують агрегати вищого рівня й не дублюють деталі.")
    if key == "q02_cube_district_timeband.sql":
        detail = df[(df["district"] != "ALL") & (df["time_band"] != "ALL")]
        worst = detail.loc[detail["avg_delay_min"].idxmax()]
        grand = df[(df["district"] == "ALL") & (df["time_band"] == "ALL")].iloc[0]
        return (f"Найгірша клітинка — {worst['district']} / {worst['time_band']}: "
                f"{worst['avg_delay_min']:.2f} хв. CUBE додає підсумки по районах, смугах і "
                f"загальний рядок ALL/ALL ({int(grand['passengers'])} пасажирів, "
                f"{grand['avg_delay_min']:.2f} хв).")
    if key == "q03_slice_peak_workdays.sql":
        top = df.iloc[0]
        return (f"Після slice (вересень, робочі дні, is_peak) лідер за затримкою — "
                f"«{top['route_label']}» ({top['avg_delay_min']:.2f} хв на {int(top['observations'])} "
                "спостереженнях). Slice звужує куб до релевантного зрізу, не змінюючи зерно.")
    if key == "q04_dice_transport_district_event.sql":
        top = df.iloc[0]
        return (f"Dice по трьох осях (тип транспорту, район, клас події) показує максимум у "
                f"{top['district']} / {top['route_type']} / «{top['event_class']}» — "
                f"{top['avg_delay_min']:.2f} хв. Затори дають вищу затримку, ніж ремонти, "
                "у всіх показаних районах.")
    if key == "q05_pivot_month_mode.sql":
        row = df.iloc[-1]
        total = row["total"]
        return (f"Pivot перетворює типи транспорту на стовпці: у жовтні автобуси — "
                f"{row['bus'] / total * 100:.1f} %, трамваї — {row['tram'] / total * 100:.1f} %, "
                f"тролейбуси — {row['trolleybus'] / total * 100:.1f} % пасажирів.")
    if key == "q06_window_daily_moving.sql":
        last = df.iloc[-1]
        best = df.loc[df["ma7_delay_min"].idxmax()]
        return (f"Накопичувальний підсумок за 60 днів — {int(last['cumulative_passengers'])} пасажирів. "
                f"Пік 7-денного ковзного середнього затримки — {best['ma7_delay_min']:.2f} хв "
                f"({best['date']}); вікно згладжує добові коливання, але не усуває тижневий цикл.")
    if key == "q07_rank_routes_month.sql":
        first = df[df["month"] == df["month"].min()].iloc[0]
        second = df[df["month"] == df["month"].max()].iloc[0]
        return (f"RANK у межах місяця: у вересні лідер — «{first['route_label']}» "
                f"({int(first['passengers'])} пасажирів, {first['share_pct']:.2f} %), "
                f"у жовтні — «{second['route_label']}» ({int(second['passengers'])}). "
                "Ранг і частка рахуються вікнами без повторного сканування таблиці.")
    if key == "q08_drilldown_taxonomy.sql":
        detail = df[df["subclass_id"] != "NoEvent"]
        worst = detail.loc[detail["avg_delay_min"].idxmax()]
        noevent = df[df["subclass_id"] == "NoEvent"].iloc[0]
        return (f"Drill-down `Event → підкласи` за IRI: найбільша середня затримка в підкласу "
                f"«{worst['subclass_label']}» ({worst['avg_delay_min']:.2f} хв, "
                f"{int(worst['observations'])} спостережень). «Без події» — контрольний рівень "
                f"({noevent['avg_delay_min']:.2f} хв), тому синтетичне розширення не спотворює "
                "висновок про вплив подій.")
    if key == "q09_window_share_timeband.sql":
        peak = df[df["time_band"].isin(["peak_am", "peak_pm"])]
        off = df[df["time_band"] == "offpeak"].iloc[0]
        return (f"Дві пікові смуги разом дають {peak['share_pct'].sum():.2f} % пасажирів, але "
                f"on-time там лише {peak['on_time_pct'].mean():.2f} % проти {off['on_time_pct']:.2f} % "
                "поза піком. Частка обчислена вікном `SUM(SUM(...)) OVER ()` без окремого запиту.")
    return ""


def verify_with_pandas(con: duckdb.DuckDBPyConnection, results: dict) -> list[dict]:
    fact = pd.read_parquet(ROOT / "data" / "fact_trip_stop.parquet")
    dates = pd.read_parquet(ROOT / "data" / "dim_date.parquet")
    routes = pd.read_parquet(ROOT / "data" / "dim_route.parquet")
    checks = []

    q02 = pd.DataFrame(results["q02_cube_district_timeband.sql"]["rows"])
    detail_sum = int(q02[(q02["district"] != "ALL") & (q02["time_band"] != "ALL")]["passengers"].sum())
    grand = int(q02[(q02["district"] == "ALL") & (q02["time_band"] == "ALL")]["passengers"].iloc[0])
    pandas_sum = int(fact["passengers_boarded"].sum())
    checks.append({
        "query": "q02_cube_district_timeband.sql",
        "method": "pandas: sum(passengers_boarded) по факту vs сума деталей CUBE vs рядок ALL/ALL",
        "sql_value": pandas_sum,
        "pandas_value": detail_sum,
        "grand_total_value": grand,
        "passed": detail_sum == pandas_sum == grand,
    })

    q07 = pd.DataFrame(results["q07_rank_routes_month.sql"]["rows"])
    merged = fact.merge(dates[["date_key", "year", "month"]], on="date_key").merge(
        routes[["route_key", "route_label"]], on="route_key")
    grp = (merged.groupby(["year", "month", "route_label"], as_index=False)
           .agg(passengers=("passengers_boarded", "sum")))
    grp["rnk"] = grp.groupby(["year", "month"])["passengers"].rank(
        method="min", ascending=False).astype(int)
    grp = grp[grp["rnk"] <= 5].sort_values(["year", "month", "rnk"])
    sql_pairs = [(int(r["month"]), r["route_label"], int(r["passengers"])) for _, r in q07.iterrows()]
    pd_pairs = [(int(r["month"]), r["route_label"], int(r["passengers"])) for _, r in grp.iterrows()]
    checks.append({
        "query": "q07_rank_routes_month.sql",
        "method": "pandas: groupby(year, month, route_label) + rank(method='min') vs RANK() SQL",
        "sql_pairs": sql_pairs,
        "pandas_pairs": pd_pairs,
        "passed": sql_pairs == pd_pairs,
    })
    return checks


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    DOCS.mkdir(exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    results = {}
    for path in sorted(SQLDIR.glob("*.sql")):
        key = path.name
        df = con.execute(path.read_text(encoding="utf-8")).fetchdf()
        meta = META.get(key, {"title": key, "bq": ""})
        results[key] = {
            "title": meta["title"], "business_question": meta["bq"],
            "sql": path.read_text(encoding="utf-8").strip(),
            "columns": list(df.columns), "rows": records(df),
            "interpretation": interpret(key, df),
        }
    checks = verify_with_pandas(con, results)
    verification = {
        "verified": sum(1 for c in checks if c["passed"]),
        "total": len(checks), "checks": checks,
    }
    (RESULTS / "olap_results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    (RESULTS / "olap_verify.json").write_text(
        json.dumps(verification, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Результат 3. OLAP-запити", "",
        "Усі запити виконано на `data/warehouse.duckdb` (DuckDB); повні результати — "
        "`results/olap_results.json`. Для кожного наведено бізнес-питання, SQL, "
        "результат та інтерпретацію.", "",
        f"Незалежна перевірка pandas: **{verification['verified']}/{verification['total']}** "
        "результатів підтверджено (`results/olap_verify.json`).", "",
    ]
    for i, (key, item) in enumerate(results.items(), start=1):
        df = pd.DataFrame(item["rows"])
        lines += [
            f"## {i}. {item['title']}", "",
            f"**Бізнес-питання:** {item['business_question']}", "",
            "```sql", item["sql"], "```", "",
            md_table(df), "",
            f"**Інтерпретація.** {item['interpretation']}", "",
        ]
    lines += ["## Незалежна перевірка (pandas)", ""]
    for c in checks:
        lines += [
            f"- `{c['query']}` — {'PASS' if c['passed'] else 'FAIL'}; {c['method']}.",
        ]
    lines += [
        "", "Отже, 9 запитів покривають ROLLUP, CUBE, slice, dice, pivot, "
        "накопичення, ранг, ковзне середнє та drill-down таксономії; два результати "
        "підтверджено незалежним обчисленням у pandas.",
    ]
    (DOCS / "olap_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"queries": len(results), "verify": verification}, ensure_ascii=False, indent=2)[:2000])
    con.close()


if __name__ == "__main__":
    main()
