#!/usr/bin/env python3
"""Малює діаграму зіркової схеми (docs/star_schema.png)."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]


def box(ax, x, y, w, h, title, lines, color):
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.03",
        linewidth=1.4, edgecolor="#333333", facecolor=color))
    ax.text(x + w / 2, y + h - 0.07, title, ha="center", va="top",
            fontsize=10, fontweight="bold")
    ax.text(x + 0.04, y + h - 0.16, "\n".join(lines), ha="left", va="top",
            fontsize=6.6, linespacing=1.25)


def main():
    fig, ax = plt.subplots(figsize=(12.2, 7.4))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 7.6)
    ax.axis("off")

    box(ax, 4.35, 2.75, 3.3, 2.25,
        "fact_trip_stop  (зерно: рейс–зупинка–час)",
        ["fact_key PK", "date_key FK → dim_date", "time_key FK → dim_time",
         "route_key FK → dim_route", "stop_key FK → dim_stop",
         "vehicle_key FK → dim_vehicle", "taxonomy_key FK → dim_taxonomy",
         "passengers_boarded (адитивна)", "passengers_alighted (адитивна)",
         "delay_minutes / travel_time (адитивні)",
         "revenue_uah (адитивна)", "occupancy (напівадитивна)",
         "load_factor (неадитивна)", "on_time (неадитивна)"],
        "#FFF2CC")

    box(ax, 0.25, 5.15, 3.25, 2.0, "dim_date",
        ["date_key PK", "date, year, quarter, month", "week, day_of_week, day_name",
         "is_weekend, is_holiday"], "#DCE9F7")
    box(ax, 0.25, 2.85, 3.25, 2.0, "dim_time",
        ["time_key PK", "hour, minute", "time_band (peak_am/peak_pm/offpeak/night)",
         "is_peak"], "#DCE9F7")
    box(ax, 0.25, 0.35, 3.25, 2.2, "dim_route",
        ["route_key PK", "route_id, route_label", "route_type / mode", "agency, is_electric",
         "SCD Type 1 (перезапис атрибутів)"], "#E4F1E4")
    box(ax, 8.5, 5.15, 3.25, 2.0, "dim_stop  (SCD Type 2)",
        ["stop_key PK", "stop_id, stop_name, district", "is_interchange, wheelchair_accessible",
         "valid_from, valid_to, is_current", "scd_version"], "#FBE3E0")
    box(ax, 8.5, 2.85, 3.25, 2.0, "dim_vehicle",
        ["vehicle_key PK", "vehicle_id, mode", "capacity, operator, age_years"],
        "#E4F1E4")
    box(ax, 8.5, 0.35, 3.25, 2.2, "dim_taxonomy  (таксономія ЛР5/ЛР7)",
        ["taxonomy_key PK", "taxonomy_id, iri", "label_uk, definition",
         "parent_id, parent_iri, level", "group_name, is_extension"], "#EADFF3")

    arrows = [
        ((3.5, 6.15), (4.35, 4.55)), ((3.5, 3.85), (4.35, 3.85)),
        ((3.5, 1.55), (4.35, 3.0)), ((8.5, 6.15), (7.65, 4.55)),
        ((8.5, 3.85), (7.65, 3.85)), ((8.5, 1.55), (7.65, 3.0)),
    ]
    for (x1, y1), (x2, y2) in arrows:
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="->", lw=1.5, color="#1F5FA8"))

    ax.text(6.0, 0.1,
            "OLAP-куб: 6 вимірів × 8 мір; таксономія з IRI утворює ієрархію Event → підкласи",
            ha="center", fontsize=8.5, style="italic", color="#444444")
    fig.tight_layout()
    out = ROOT / "docs" / "star_schema.png"
    fig.savefig(out, dpi=180, bbox_inches="tight", facecolor="white")
    print("saved", out)


if __name__ == "__main__":
    main()
