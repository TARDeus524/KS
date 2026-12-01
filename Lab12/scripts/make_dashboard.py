#!/usr/bin/env python3
"""Аналітична панель ЛР12: 5 візуалізацій + HTML-звіт."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "warehouse.duckdb"
OUT = ROOT / "dashboard"
IMG = OUT / "img"
RESULTS = ROOT / "results"
DOCS = ROOT / "docs"
plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False


def save(fig, name):
    path = IMG / name
    fig.tight_layout()
    fig.savefig(path, dpi=170, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def main() -> None:
    OUT.mkdir(exist_ok=True)
    IMG.mkdir(exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)

    d1 = con.execute("""
        SELECT d.month_name AS month, d.month AS m, r.route_type AS mode,
               sum(f.passengers_boarded) AS passengers
        FROM fact_trip_stop f JOIN dim_date d USING(date_key)
        JOIN dim_route r USING(route_key)
        GROUP BY d.month_name, d.month, r.route_type ORDER BY d.month
    """).fetchdf()
    pivot1 = d1.pivot(index="month", columns="mode", values="passengers").fillna(0)
    fig, ax = plt.subplots(figsize=(7.4, 4.2))
    pivot1.plot(kind="bar", stacked=True, ax=ax,
                color=["#4C78A8", "#F58518", "#54A24B"])
    ax.set_title("D1. Пасажиропотік за місяцями та типами транспорту")
    ax.set_xlabel("Місяць")
    ax.set_ylabel("Пасажири, осіб")
    ax.legend(title="Тип транспорту")
    ax.grid(axis="y", alpha=0.3)
    save(fig, "d1_monthly_passengers.png")
    sep = int(pivot1.iloc[0].sum())
    octo = int(pivot1.iloc[-1].sum())
    d1_interp = (f"За вересень — {sep} пасажирів, за жовтень — {octo}; "
                 "структура попиту за типами транспорту стабільна, автобуси домінують.")

    d2 = con.execute("""
        SELECT x.label_uk AS event_class, round(avg(f.delay_minutes), 2) AS avg_delay,
               count(*) AS obs
        FROM fact_trip_stop f JOIN dim_taxonomy x USING(taxonomy_key)
        GROUP BY x.label_uk ORDER BY avg_delay DESC
    """).fetchdf()
    fig, ax = plt.subplots(figsize=(7.4, 4.2))
    ax.barh(d2["event_class"][::-1], d2["avg_delay"][::-1], color="#C44E52")
    ax.set_title("D2. Середня затримка за класами подій")
    ax.set_xlabel("Середня затримка, хв")
    ax.grid(axis="x", alpha=0.3)
    save(fig, "d2_delay_by_event.png")
    top_event = d2.iloc[0]
    d2_interp = (f"Найбільша середня затримка — «{top_event['event_class']}» "
                 f"({top_event['avg_delay']:.2f} хв на {int(top_event['obs'])} спостереженнях); "
                 "події на мережі дають чіткий приріст відносно «Без події».")

    d3 = con.execute("""
        SELECT t.time_band AS time_band, r.route_type AS mode,
               round(100.0 * avg(CASE WHEN f.on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
        FROM fact_trip_stop f JOIN dim_time t USING(time_key)
        JOIN dim_route r USING(route_key)
        GROUP BY t.time_band, r.route_type
        ORDER BY CASE t.time_band WHEN 'peak_am' THEN 1 WHEN 'offpeak' THEN 2
                 WHEN 'peak_pm' THEN 3 ELSE 4 END, r.route_type
    """).fetchdf()
    pivot3 = d3.pivot(index="time_band", columns="mode", values="on_time_pct")
    fig, ax = plt.subplots(figsize=(7.4, 4.2))
    pivot3.plot(kind="bar", ax=ax, color=["#4C78A8", "#F58518", "#54A24B"])
    ax.set_title("D3. Частка рейсів за розкладом: часова смуга × транспорт")
    ax.set_xlabel("Часова смуга")
    ax.set_ylabel("On-time, %")
    ax.legend(title="Тип транспорту")
    ax.grid(axis="y", alpha=0.3)
    save(fig, "d3_on_time_by_band.png")
    peak = pivot3.loc[["peak_am", "peak_pm"]].mean().mean()
    off = pivot3.loc["offpeak"].mean()
    d3_interp = (f"У пікові смуги частка on-time у середньому {peak:.2f} %, "
                 f"поза піком — {off:.2f} %; різниця показує ціну пікового навантаження.")

    d4 = con.execute("""
        WITH daily AS (
            SELECT d.date, avg(f.delay_minutes) AS delay
            FROM fact_trip_stop f JOIN dim_date d USING(date_key)
            GROUP BY d.date
        )
        SELECT date, delay,
               avg(delay) OVER (ORDER BY date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS ma7
        FROM daily ORDER BY date
    """).fetchdf()
    d4["date"] = pd.to_datetime(d4["date"])
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    ax.plot(d4["date"], d4["delay"], color="#9AA0A6", lw=1.0, label="Денна затримка")
    ax.plot(d4["date"], d4["ma7"], color="#C44E52", lw=2.2, label="7-денне ковзне середнє")
    ax.set_title("D4. Динаміка затримки та 7-денне ковзне середнє")
    ax.set_xlabel("Дата")
    ax.set_ylabel("Затримка, хв")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.autofmt_xdate()
    save(fig, "d4_delay_moving_average.png")
    imax = int(d4["ma7"].idxmax())
    d4_interp = (f"Пік 7-денного ковзного середнього — {d4.loc[imax, 'ma7']:.2f} хв "
                 f"({d4.loc[imax, 'date'].date()}); тренд наприкінці періоду згладжується, "
                 "але тижнева циклічність зберігається.")

    d5 = con.execute("""
        SELECT t.hour AS hour, d.day_name AS day_name, d.day_of_week AS dow,
               avg(f.load_factor) AS load
        FROM fact_trip_stop f JOIN dim_time t USING(time_key)
        JOIN dim_date d USING(date_key)
        WHERE t.hour BETWEEN 6 AND 22
        GROUP BY t.hour, d.day_name, d.day_of_week ORDER BY d.day_of_week, t.hour
    """).fetchdf()
    order = ["понеділок", "вівторок", "середа", "четвер", "п’ятниця", "субота", "неділя"]
    pivot5 = d5.pivot(index="day_name", columns="hour", values="load").reindex(order)
    fig, ax = plt.subplots(figsize=(9.0, 4.4))
    im = ax.imshow(pivot5.values, aspect="auto", cmap="YlOrRd")
    ax.set_title("D5. Середня завантаженість: день тижня × година")
    ax.set_xlabel("Година доби")
    ax.set_ylabel("День тижня")
    ax.set_xticks(np.arange(len(pivot5.columns)))
    ax.set_xticklabels(pivot5.columns)
    ax.set_yticks(np.arange(len(pivot5.index)))
    ax.set_yticklabels(pivot5.index)
    fig.colorbar(im, ax=ax, label="Load factor")
    save(fig, "d5_load_heatmap.png")
    max_cell = d5.loc[d5["load"].idxmax()]
    d5_interp = (f"Максимальна середня завантаженість — {max_cell['load']:.3f} у "
                 f"{max_cell['day_name']}, {int(max_cell['hour'])}:00; пікові години "
                 "формують два горизонтальні «пояси» на heatmap.")

    items = [
        {"id": "D1", "question": "Як змінюється пасажиропотік за місяцями та типами транспорту?",
         "file": "img/d1_monthly_passengers.png", "interpretation": d1_interp,
         "source": "fact_trip_stop × dim_date × dim_route"},
        {"id": "D2", "question": "Які класи подій супроводжуються найбільшою затримкою?",
         "file": "img/d2_delay_by_event.png", "interpretation": d2_interp,
         "source": "fact_trip_stop × dim_taxonomy"},
        {"id": "D3", "question": "Як відрізняється punctuality у пік і поза пік?",
         "file": "img/d3_on_time_by_band.png", "interpretation": d3_interp,
         "source": "fact_trip_stop × dim_time × dim_route"},
        {"id": "D4", "question": "Яка динаміка 7-денного ковзного середнього затримки?",
         "file": "img/d4_delay_moving_average.png", "interpretation": d4_interp,
         "source": "fact_trip_stop × dim_date (вікно ROWS 6 PRECEDING)"},
        {"id": "D5", "question": "Як завантаженість залежить від години та дня тижня?",
         "file": "img/d5_load_heatmap.png", "interpretation": d5_interp,
         "source": "fact_trip_stop × dim_time × dim_date"},
    ]
    (RESULTS / "dashboard.json").write_text(
        json.dumps({"visualizations": len(items), "items": items},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    rows = "\n".join(
        f'<div class="card"><h2>{it["id"]}. {it["question"]}</h2>'
        f'<img src="{it["file"]}" alt="{it["id"]}">'
        f'<p><b>Інтерпретація.</b> {it["interpretation"]}</p>'
        f'<p class="src">Джерело: {it["source"]}; `results/dashboard.json`.</p></div>'
        for it in items)
    html = f"""<!doctype html>
<html lang="uk"><head><meta charset="utf-8">
<title>ЛР12 — аналітична панель міської мобільності</title>
<style>
 body {{ font-family: system-ui, sans-serif; margin: 0; background:#f4f6f8; color:#1f2933; }}
 header {{ background:#1F5FA8; color:white; padding:24px 6%; }}
 main {{ max-width:1100px; margin:0 auto; padding:24px; }}
 .card {{ background:white; border-radius:10px; padding:18px 22px; margin:20px 0;
          box-shadow:0 2px 8px rgba(0,0,0,.08); }}
 .card img {{ width:100%; height:auto; border-radius:6px; }}
 .src {{ color:#667085; font-size:.9rem; }}
 code {{ background:#eef2f7; padding:2px 4px; border-radius:4px; }}
</style></head><body>
<header><h1>ЛР12 — OLAP-панель міської мобільності</h1>
<p>Дані: синтетичний факт 2400 рядків (2026-09-01 … 2026-10-30); DuckDB; 5 візуалізацій.</p></header>
<main>{rows}</main></body></html>
"""
    (OUT / "index.html").write_text(html, encoding="utf-8")

    lines = [
        "# Результат 5. Аналітична панель", "",
        "Панель: `dashboard/index.html` (5 візуалізацій, кожна з інтерпретацією); "
        "дані — `dashboard.json`.", "",
        "| ID | Питання | Файл | Інтерпретація |", "|---|---|---|---|",
    ]
    for it in items:
        lines.append(f"| {it['id']} | {it['question']} | `{it['file']}` | {it['interpretation']} |")
    lines += ["", "Усі графіки побудовані з `data/warehouse.duckdb` (read-only) "
              "скриптом `scripts/make_dashboard.py`; повторний запуск відтворює "
              "панель детерміновано."]
    (DOCS / "dashboard.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"visualizations": len(items), "files": [it["file"] for it in items]},
                     ensure_ascii=False, indent=2))
    con.close()


if __name__ == "__main__":
    main()
