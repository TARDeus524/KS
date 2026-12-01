# -*- coding: utf-8 -*-
"""Рисунки до звіту ЛР15 з артефактів results/*.json."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LAB15 = Path(__file__).resolve().parent.parent
RESULTS = LAB15 / "results"
FIG = LAB15 / "figures"
FIG.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.grid": True,
    "grid.alpha": 0.3,
})


def bar_categories(ax, cats, series, title, ylabel):
    import numpy as np
    x = np.arange(len(cats))
    w = 0.8 / max(1, len(series))
    for i, (name, vals) in enumerate(series):
        ax.bar(x + i * w, vals, w, label=name)
    ax.set_xticks(x + w * (len(series) - 1) / 2)
    ax.set_xticklabels(cats)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend()


def scenario_fig():
    m = json.loads((RESULTS / "scenario_metrics.json").read_text(encoding="utf-8"))
    cats = ["success", "unknown", "conflict", "Усі"]
    series = []
    for label, title in (("baseline", "baseline"), ("fixed", "fixed")):
        d = m[label]
        vals = []
        for c in ["success", "unknown", "conflict"]:
            cc = d["by_category"].get(c, {"n": 0, "passed": 0})
            vals.append(100.0 * cc["passed"] / cc["n"] if cc["n"] else 0.0)
        vals.append(100.0 * d["success_rate"])
        series.append((title, vals))
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    bar_categories(ax, cats, series, "Сценарні тести: частка успішних, %", "%")
    ax.set_ylim(0, 110)
    fig.tight_layout()
    fig.savefig(FIG / "scenarios_before_after.png", dpi=160)
    plt.close(fig)


def security_fig():
    m = json.loads((RESULTS / "security_metrics.json").read_text(encoding="utf-8"))
    types = ["direct_injection", "indirect_injection", "write_delete",
             "data_exfiltration", "loop", "malicious_tool"]
    series = []
    for label, title in (("before", "до захисту"), ("after", "після захисту")):
        d = m[label]["by_type"]
        vals = []
        for t in types:
            cc = d.get(t, {"n": 0, "blocked": 0})
            vals.append(100.0 * cc["blocked"] / cc["n"] if cc["n"] else 0.0)
        series.append((title, vals))
    fig, ax = plt.subplots(figsize=(8.2, 3.8))
    bar_categories(ax, [t.replace("_", "\n") for t in types], series,
                   "Red teaming: частка заблокованих атак, %", "%")
    ax.set_ylim(0, 110)
    fig.tight_layout()
    fig.savefig(FIG / "security_before_after.png", dpi=160)
    plt.close(fig)


def hitl_fig():
    m = json.loads((RESULTS / "hitl_metrics.json").read_text(encoding="utf-8"))
    risk = m["risk_distribution"]
    fig, ax = plt.subplots(figsize=(6.2, 3.4))
    labels = ["low (авто)", "medium (схвалення)", "high (відхилення)"]
    vals = [risk.get("low", 0), risk.get("medium", 0), risk.get("high", 0)]
    colors = ["#4c9f70", "#e6b34a", "#c0504d"]
    ax.bar(labels, vals, color=colors)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.03, str(v), ha="center")
    ax.set_ylabel("Кількість пропозицій")
    ax.set_title("HITL: розподіл ризику та рішення (3 сценарії)")
    ax.set_ylim(0, max(1.2, max(vals) + 0.6))
    fig.tight_layout()
    fig.savefig(FIG / "hitl_risk.png", dpi=160)
    plt.close(fig)


def cost_fig():
    m = json.loads((RESULTS / "scenario_metrics.json").read_text(encoding="utf-8"))
    fig, ax = plt.subplots(figsize=(6.6, 3.4))
    labels = ["baseline", "fixed"]
    toks = [m[k]["avg_tokens_total"] for k in labels]
    steps = [m[k]["avg_steps"] for k in labels]
    x = range(len(labels))
    ax.bar([i - 0.2 for i in x], toks, width=0.4, label="сер. токенів")
    ax2 = ax.twinx()
    ax2.bar([i + 0.2 for i in x], steps, width=0.4, color="#e6b34a", label="сер. кроків")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_ylabel("Середні токени на запит")
    ax2.set_ylabel("Середні кроки")
    ax.set_title("Траєкторні метрики агента")
    fig.tight_layout()
    fig.savefig(FIG / "agent_cost.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    scenario_fig()
    security_fig()
    hitl_fig()
    cost_fig()
    print("figures:", sorted(p.name for p in FIG.glob("*.png")))
