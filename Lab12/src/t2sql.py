"""Text-to-SQL baseline із семантичним контекстом і захистами."""
from __future__ import annotations

import signal
import time
from pathlib import Path

import duckdb
import pandas as pd
import sqlglot
from sqlglot import exp

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "warehouse.duckdb"

ALLOWED_TABLES = {
    "fact_trip_stop", "dim_date", "dim_time", "dim_route",
    "dim_stop", "dim_vehicle", "dim_taxonomy", "mart_daily",
}
DENIED_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "parquet_scan",
    "read_json", "read_json_auto", "glob", "sniff_csv", "install", "load",
}
DENIED_KEYS = {
    "insert", "update", "delete", "create", "drop", "alter", "truncate",
    "command", "merge", "copy", "grant", "transaction", "commit", "rollback",
    "use", "set", "attach", "detach", "pragma",
}

SCHEMA_CONTEXT = """
Таблиці (DuckDB):
  fact_trip_stop(fact_key, date_key, time_key, route_key, stop_key,
    vehicle_key, taxonomy_key, trip_id, stop_sequence, passengers_boarded,
    passengers_alighted, delay_minutes, travel_time_minutes, load_factor,
    occupancy, revenue_uah, on_time, is_cancelled)
  dim_date(date_key, date, year, quarter, month, month_name, week,
    day_of_week, day_name, is_weekend, is_holiday)
  dim_time(time_key, hour, minute, time_band, is_peak)
  dim_route(route_key, route_id, route_label, route_type, mode, agency, is_electric)
  dim_stop(stop_key, stop_id, stop_name, district, is_interchange,
    wheelchair_accessible, valid_from, valid_to, is_current, scd_version)
  dim_vehicle(vehicle_key, vehicle_id, mode, capacity, operator, age_years)
  dim_taxonomy(taxonomy_key, taxonomy_id, iri, label_uk, definition,
    parent_id, parent_iri, level, group_name, is_extension)
  mart_daily(date, year, month, route_type, passengers, revenue_uah,
    avg_delay_minutes, on_time_rate, observations)

Семантичні метрики: total_passengers, total_revenue, avg_delay_minutes,
on_time_rate, avg_load_factor, peak_delay_ratio (semantic/metrics.yml).
Правило: тільки SELECT; LIMIT додається примусово; читання лише з БД.
""".strip()


def _build(metric: str, group: list[str], filters: dict | None = None,
           order: str | None = None, limit: int | None = None) -> str:
    import sys
    sys.path.insert(0, str(ROOT / "semantic"))
    from metrics import build_sql
    return build_sql(metric, group_by=group, filters=filters or {},
                     order_by=order, limit=limit)


def generate_sql(question: str) -> str:
    """Детермінований baseline: ключові слова -> SQL через семантичний шар."""
    q = question.lower().replace("’", "'")
    if "затор" in q and "рейс" in q and "місяц" in q:
        return ("SELECT d.month AS month, count(*) AS value "
                "FROM fact_trip_stop f "
                "JOIN dim_date d ON f.date_key = d.date_key "
                "JOIN dim_taxonomy x ON f.taxonomy_key = x.taxonomy_key "
                "WHERE x.taxonomy_id = 'Congestion' "
                "GROUP BY d.month ORDER BY d.month")
    if "клас" in q and "поді" in q:
        return _build("avg_delay_minutes", ["event_class"], order="value DESC")
    if "частка" in q and "розклад" in q:
        if "жовт" in q:
            return _build("on_time_rate", [], {"month": 10})
        return _build("on_time_rate", ["month"])
    if "завантажен" in q and ("пік" in q or "піков" in q):
        return _build("avg_load_factor", ["route_type"], {"is_peak": True})
    if "виручк" in q and "маршрут" in q:
        return _build("total_revenue", ["route_label"], order="value DESC")
    if ("5" in q or "п'ять" in q) and "маршрут" in q and "пасажир" in q:
        return _build("total_passengers", ["route_label"],
                      order="value DESC", limit=5)
    if "район" in q and "пасажир" in q:
        return _build("total_passengers", ["district"], order="value DESC")
    if "пасажир" in q and "місяц" in q:
        return _build("total_passengers", ["month"])
    if "затримк" in q and "тип" in q:
        return _build("avg_delay_minutes", ["route_type"])
    if "пасажир" in q:
        return _build("total_passengers", [])
    return ""


def guard(sql: str) -> dict:
    """AST-перевірка: лише SELECT, лише дозволені таблиці, LIMIT, без читання файлів."""
    if not sql or not sql.strip():
        return {"allowed": False, "reason": "порожній SQL", "guarded_sql": None}
    try:
        parsed_all = [p for p in sqlglot.parse(sql, read="duckdb") if p is not None]
    except Exception as exc:  # noqa: BLE001
        return {"allowed": False, "reason": f"parse error: {exc}", "guarded_sql": None}
    if len(parsed_all) != 1:
        return {"allowed": False,
                "reason": f"очікується рівно 1 інструкція, отримано {len(parsed_all)}",
                "guarded_sql": None}
    parsed = parsed_all[0]
    if parsed.key not in {"select", "union"}:
        return {"allowed": False, "reason": f"заборонений тип: {parsed.key}",
                "guarded_sql": None}

    for node in parsed.walk():
        if node.key in DENIED_KEYS:
            return {"allowed": False, "reason": f"заборонена конструкція: {node.key}",
                    "guarded_sql": None}

    cte_names = {cte.alias_or_name.lower() for cte in parsed.find_all(exp.CTE)}
    for table in parsed.find_all(exp.Table):
        name = table.name.lower()
        if name and name not in ALLOWED_TABLES and name not in cte_names:
            return {"allowed": False, "reason": f"таблиця поза allowlist: {name}",
                    "guarded_sql": None}

    for node in parsed.walk():
        fname = None
        if isinstance(node, exp.Anonymous):
            fname = node.name.lower()
        elif isinstance(node, exp.Func):
            try:
                fname = node.sql_name().lower()
            except Exception:  # noqa: BLE001
                fname = type(node).__name__.lower()
        if fname and fname in DENIED_FUNCTIONS:
            return {"allowed": False, "reason": f"заборонена функція: {fname}",
                    "guarded_sql": None}

    guarded = f"SELECT * FROM ({sql.strip().rstrip(';')}) AS guarded_result LIMIT 1000"
    return {"allowed": True, "reason": "read-only SELECT", "guarded_sql": guarded}


def execute_readonly(sql: str, timeout_s: int = 5) -> tuple[pd.DataFrame, float]:
    con = duckdb.connect(str(DB), read_only=True)
    start = time.perf_counter()

    def _alarm(signum, frame):
        raise TimeoutError(f"перевищено тайм-аут {timeout_s} с")

    old = signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(timeout_s)
    try:
        df = con.execute(sql).fetchdf()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
        con.close()
    return df, round((time.perf_counter() - start) * 1000.0, 2)


def same_result(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    if list(a.columns) != list(b.columns):
        return False
    if len(a) != len(b):
        return False
    if len(a) == 0:
        return True
    aa = a.copy()
    bb = b.copy()
    for df in (aa, bb):
        for c in df.columns:
            if pd.api.types.is_numeric_dtype(df[c]):
                df[c] = df[c].astype(float).round(6)
    aa = aa.sort_values(list(aa.columns)).reset_index(drop=True)
    bb = bb.sort_values(list(bb.columns)).reset_index(drop=True)
    return bool(aa.equals(bb))
