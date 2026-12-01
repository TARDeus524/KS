"""Рисунки ЛР16 з реальних результатів (results/*.json)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reco import config

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.grid": True,
        "grid.alpha": 0.3,
        "figure.dpi": 160,
    }
)

SHORT = {
    "popularity": "popularity",
    "graph": "graph",
    "embedding": "embedding",
    "hybrid_rrf": "hybrid RRF",
    "hybrid_weighted": "hybrid weighted",
    "hybrid_embedding_heavy": "hybrid emb-heavy",
}


def load(name: str) -> dict:
    return json.loads((config.RESULTS / name).read_text(encoding="utf-8"))


def fig_metrics(metrics: dict) -> None:
    names = list(metrics["configs"])
    x = np.arange(len(names))
    w = 0.26
    fig, ax = plt.subplots(figsize=(8.2, 3.6))
    for i, (key, label) in enumerate(
        [("precision@5", "precision@5"), ("recall@5", "recall@5"), ("ndcg@10", "nDCG@10")]
    ):
        vals = [metrics["configs"][n]["aggregate"][key] for n in names]
        ax.bar(x + (i - 1) * w, vals, width=w, label=label)
    ax.set_xticks(x)
    ax.set_xticklabels([SHORT.get(n, n) for n in names], rotation=15, ha="right")
    ax.set_ylabel("значення метрики")
    ax.set_title("Офлайн-метрики рекомендацій (60 користувачів, часове розбиття)")
    ax.legend(ncol=3, fontsize=8)
    fig.tight_layout()
    fig.savefig(config.FIGURES / "metrics_by_config.png")
    plt.close(fig)


def fig_ndcg_ci(metrics: dict) -> None:
    names = list(metrics["configs"])
    vals = [metrics["configs"][n]["aggregate"]["ndcg@10"] for n in names]
    cis = [metrics["configs"][n]["aggregate"]["bootstrap"]["ndcg@10"] for n in names]
    lo = [v - c["ci95_low"] for v, c in zip(vals, cis)]
    hi = [c["ci95_high"] - v for v, c in zip(vals, cis)]
    fig, ax = plt.subplots(figsize=(8.2, 3.4))
    ax.bar(range(len(names)), vals, yerr=[lo, hi], capsize=4, color="#4c78a8")
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels([SHORT.get(n, n) for n in names], rotation=15, ha="right")
    ax.set_ylabel("nDCG@10")
    ax.set_title("nDCG@10 з 95% bootstrap-інтервалами (1000 повторів)")
    fig.tight_layout()
    fig.savefig(config.FIGURES / "ndcg_bootstrap_ci.png")
    plt.close(fig)


def fig_coverage_novelty(metrics: dict) -> None:
    fig, ax = plt.subplots(figsize=(5.4, 4.0))
    for name, cfg in metrics["configs"].items():
        agg = cfg["aggregate"]
        ax.scatter(agg["coverage"], agg["novelty"], s=55, label=SHORT.get(name, name))
        ax.annotate(SHORT.get(name, name), (agg["coverage"], agg["novelty"]),
                    textcoords="offset points", xytext=(5, 3), fontsize=7)
    ax.set_xlabel("coverage (частка каталогу в топ-10)")
    ax.set_ylabel("novelty (середня self-information)")
    ax.set_title("Компроміс coverage–novelty")
    fig.tight_layout()
    fig.savefig(config.FIGURES / "coverage_novelty.png")
    plt.close(fig)


def fig_cold(cold: dict) -> None:
    methods = list(cold["new_user"])
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.6))
    x = np.arange(len(methods))
    w = 0.26
    for i, key in enumerate(["precision@5", "recall@5", "ndcg@10"]):
        axes[0].bar(x + (i - 1) * w, [cold["new_user"][m][key] for m in methods], width=w, label=key)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([SHORT.get(m, m) for m in methods], rotation=20, ha="right")
    axes[0].set_title("Новий користувач (лише запит)")
    axes[0].legend(fontsize=7)

    axes[1].bar(x - 0.18, [cold["new_document"][m]["cold_hit_rate@10"] for m in methods],
                width=0.36, label="нові документи")
    axes[1].bar(x + 0.18, [cold["new_document"][m]["warm_hit_rate@10"] for m in methods],
                width=0.36, label="звичайні документи")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels([SHORT.get(m, m) for m in methods], rotation=20, ha="right")
    axes[1].set_ylim(0, 1)
    axes[1].set_title("Новий документ: hit rate@10")
    axes[1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(config.FIGURES / "cold_start.png")
    plt.close(fig)


def fig_filters(engine) -> dict:
    combos = [
        ("public", False, None, "public"),
        ("public", True, None, "public+verified"),
        ("public", False, 30, "public+fresh30"),
        ("public", True, 30, "public+verified+fresh30"),
        ("internal", False, None, "internal"),
    ]
    labels = []
    allowed = []
    excluded = []
    for role, verified, fresh, label in combos:
        allowed_set, rep = engine.reco.filter_allowed(
            role=role, require_verified=verified, max_age_days=fresh
        )
        labels.append(label)
        allowed.append(rep.allowed)
        excluded.append(rep.total - rep.allowed)
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    x = np.arange(len(labels))
    ax.bar(x, allowed, label="дозволено", color="#54a24b")
    ax.bar(x, excluded, bottom=allowed, label="відфільтровано", color="#e45756")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel("кількість документів")
    ax.set_title("Фільтри якості та прав доступу (44 документи)")
    ax.legend(fontsize=8)
    for i, v in enumerate(allowed):
        ax.text(i, v / 2, str(v), ha="center", va="center", color="white", fontsize=8)
    fig.tight_layout()
    fig.savefig(config.FIGURES / "filter_effect.png")
    plt.close(fig)
    return {"labels": labels, "allowed": allowed, "excluded": excluded}


def fig_explanations(explanations: dict) -> None:
    summary = explanations["check_summary"]
    fig, ax = plt.subplots(figsize=(5.2, 3.4))
    vals = [summary["fraction_correct"], summary["control_detection_rate"]]
    ax.bar(["коректні\nпояснення", "вигадані сутності\nспіймано"], vals, color=["#4c78a8", "#f58518"])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("частка")
    ax.set_title(f"Автоперевірка пояснень (n={summary['n_checked']})")
    for i, v in enumerate(vals):
        ax.text(i, v + 0.02, f"{v:.2f}", ha="center")
    fig.tight_layout()
    fig.savefig(config.FIGURES / "explanation_check.png")
    plt.close(fig)


def main() -> None:
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    metrics = load("reco_metrics.json")
    cold = load("cold_start.json")
    explanations = load("explanations.json")
    fig_metrics(metrics)
    fig_ndcg_ci(metrics)
    fig_coverage_novelty(metrics)
    fig_cold(cold)
    fig_explanations(explanations)

    from reco.engine import get_engine

    filt = fig_filters(get_engine())
    (config.RESULTS / "filter_counts.json").write_text(
        json.dumps(filt, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("figures:", sorted(p.name for p in config.FIGURES.glob("*.png")))


if __name__ == "__main__":
    main()
