"""Мінімальний семантичний шар ЛР12: метрики YAML -> SQL."""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
METRICS_FILE = ROOT / "semantic" / "metrics.yml"

DIM_JOINS = {
    "date": ("dim_date d", "f.date_key = d.date_key"),
    "time": ("dim_time t", "f.time_key = t.time_key"),
    "route": ("dim_route r", "f.route_key = r.route_key"),
    "stop": ("dim_stop s", "f.stop_key = s.stop_key"),
    "vehicle": ("dim_vehicle v", "f.vehicle_key = v.vehicle_key"),
    "taxonomy": ("dim_taxonomy x", "f.taxonomy_key = x.taxonomy_key"),
}

COLUMNS = {
    "year": ("date", "d.year"),
    "quarter": ("date", "d.quarter"),
    "month": ("date", "d.month"),
    "month_name": ("date", "d.month_name"),
    "week": ("date", "d.week"),
    "day_name": ("date", "d.day_name"),
    "is_weekend": ("date", "d.is_weekend"),
    "hour": ("time", "t.hour"),
    "time_band": ("time", "t.time_band"),
    "is_peak": ("time", "t.is_peak"),
    "route_type": ("route", "r.route_type"),
    "route_label": ("route", "r.route_label"),
    "district": ("stop", "s.district"),
    "stop_name": ("stop", "s.stop_name"),
    "mode": ("vehicle", "v.mode"),
    "taxonomy_id": ("taxonomy", "x.taxonomy_id"),
    "event_class": ("taxonomy", "x.label_uk"),
    "taxonomy_level": ("taxonomy", "x.level"),
}

FILTERS = {
    "year": ("date", "d.year"),
    "month": ("date", "d.month"),
    "is_weekend": ("date", "d.is_weekend"),
    "is_holiday": ("date", "d.is_holiday"),
    "time_band": ("time", "t.time_band"),
    "is_peak": ("time", "t.is_peak"),
    "hour": ("time", "t.hour"),
    "route_type": ("route", "r.route_type"),
    "route_label": ("route", "r.route_label"),
    "district": ("stop", "s.district"),
    "mode": ("vehicle", "v.mode"),
    "taxonomy_id": ("taxonomy", "x.taxonomy_id"),
    "event_class": ("taxonomy", "x.label_uk"),
}


def load_metrics() -> dict:
    with METRICS_FILE.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _lit(value):
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    escaped = str(value).replace("'", "''")
    return f"'{escaped}'"


def build_sql(metric: str, group_by: list[str] | None = None,
              filters: dict | None = None, order_by: str | None = None,
              limit: int | None = None) -> str:
    """Генерує SELECT для назви метрики з розмірностями й фільтрами."""
    doc = load_metrics()
    metrics = doc["metrics"]
    if metric not in metrics:
        raise KeyError(f"Невідома метрика: {metric}. Доступні: {', '.join(metrics)}")
    spec = metrics[metric]
    groups = group_by or []
    filters = filters or {}

    joins: dict[str, str] = {}
    for alias in spec.get("requires", []):
        if alias not in DIM_JOINS:
            raise KeyError(f"Невідоме джерело-вимір: {alias}")
        table, cond = DIM_JOINS[alias]
        joins[alias] = f"JOIN {table} ON {cond}"

    select = []
    group_exprs = []
    for g in groups:
        if g not in COLUMNS:
            raise KeyError(f"Невідома розмірність: {g}")
        alias, expr = COLUMNS[g]
        table, cond = DIM_JOINS[alias]
        joins[alias] = f"JOIN {table} ON {cond}"
        select.append(f"{expr} AS {g}")
        group_exprs.append(expr)

    where = []
    for key, value in filters.items():
        if key not in FILTERS:
            raise KeyError(f"Невідомий фільтр: {key}")
        alias, expr = FILTERS[key]
        table, cond = DIM_JOINS[alias]
        joins[alias] = f"JOIN {table} ON {cond}"
        if isinstance(value, (list, tuple, set)):
            where.append(f"{expr} IN ({', '.join(_lit(v) for v in value)})")
        else:
            where.append(f"{expr} = {_lit(value)}")

    select.append(f"{spec['expression']} AS value")
    sql = ["SELECT " + ", ".join(select), "FROM fact_trip_stop f"]
    sql.extend(joins.values())
    if where:
        sql.append("WHERE " + " AND ".join(where))
    if group_exprs:
        sql.append("GROUP BY " + ", ".join(group_exprs))
    if order_by:
        sql.append("ORDER BY " + order_by)
    elif group_exprs:
        sql.append("ORDER BY " + group_exprs[0])
    if limit:
        sql.append(f"LIMIT {int(limit)}")
    return "\n".join(sql)


def metric_fields(metric: str) -> dict:
    return load_metrics()["metrics"][metric]
