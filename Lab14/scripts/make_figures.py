# -*- coding: utf-8 -*-
"""Рисунки для звіту ЛР14 (без зовнішніх шрифтів)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from common import FIGURES, QUALITY, ROOT as PROJECT_ROOT, load_json  # noqa: E402

FIGURES.mkdir(parents=True, exist_ok=True)

SHORT = {
    "completeness.label_coverage": "label",
    "completeness.required_fields": "required",
    "consistency.inverse_closure": "inverse",
    "consistency.functional_violations": "func.viol.",
    "accuracy.expert_sample": "accuracy",
    "timeliness.fresh_share": "fresh",
    "uniqueness.statement_duplicate_rate": "dup.stmt",
    "uniqueness.entity_duplicate_rate": "dup.entity",
    "provenance.statement_provenance": "prov.stmt",
    "provenance.entity_provenance": "prov.entity",
    "validity.shacl_conformance": "SHACL",
    "validity.json_schema": "JSON Schema",
    "accessibility.public_labeled": "access",
    "availability.api_smoke": "API smoke",
}


def profile():
    b = load_json(QUALITY / "metrics.json")
    a = load_json(QUALITY / "after_metrics.json")
    bm = {m["id"]: m for m in b["metrics"]}
    am = {m["id"]: m for m in a["metrics"]}
    ids = list(bm)
    labels = [SHORT.get(i, i) for i in ids]
    x = np.arange(len(ids))
    w = 0.38
    fig, ax = plt.subplots(figsize=(14, 6.5), dpi=160)
    ax.bar(x - w / 2, [bm[i]["value"] for i in ids], w, label="baseline", color="#b23a48")
    ax.bar(x + w / 2, [am[i]["value"] for i in ids], w, label="after", color="#2a7f62")
    for i, mid in enumerate(ids):
        ax.hlines(bm[mid]["threshold"], x[i] - w, x[i] + w, colors="#333333",
                  linestyles="--", linewidth=1.2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=35, ha="right", fontsize=9)
    ax.set_ylabel("значення")
    ax.set_ylim(0, 1.08)
    ax.set_title("Профіль якості: baseline vs after (пунктир — поріг)")
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGURES / "profile_dashboard.png")
    plt.close(fig)


def dedup_threshold():
    d = load_json(QUALITY / "dedup_results.json")
    grid = d["dev_grid"]
    xs = [g["threshold"] for g in grid]
    fig, ax = plt.subplots(figsize=(9, 5), dpi=160)
    for k, color in (("precision", "#2a7f62"), ("recall", "#b23a48"), ("f1", "#1f4e79")):
        ax.plot(xs, [g[k] for g in grid], label=k, color=color, linewidth=2)
    ax.axvline(d["threshold"], color="#333333", linestyle="--",
               label=f"обраний поріг {d['threshold']}")
    ax.set_xlabel("поріг")
    ax.set_ylabel("метрика на dev")
    ax.set_title("Тюнінг порогу дедуплікації (лише dev)")
    ax.set_ylim(0, 1.05)
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGURES / "dedup_threshold.png")
    plt.close(fig)


def ci_trend():
    report = load_json(QUALITY / "ci" / "quality_report.json")
    # читаємо trend.csv
    import csv
    rows = list(csv.DictReader((QUALITY / "ci" / "trend.csv").open(encoding="utf-8")))
    labels = [r["label"] for r in rows]
    passed = [int(r["checks_passed"]) for r in rows]
    failed = [int(r["checks_failed"]) for r in rows]
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(9, 5), dpi=160)
    ax.bar(x, passed, color="#2a7f62", label="PASS")
    ax.bar(x, failed, bottom=passed, color="#b23a48", label="FAIL")
    for i, r in enumerate(rows):
        ax.text(i, passed[i] + failed[i] + 0.3,
                f"SPARQL={r['sparql_violations']}, JSON={r['json_schema_invalid']}",
                ha="center", fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("кількість перевірок")
    ax.set_title("Quality gate: baseline → after")
    ax.legend(loc="lower right")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGURES / "ci_trend.png")
    plt.close(fig)


def rag():
    b = load_json(PROJECT_ROOT / "Lab11" / "results" / "rag_metrics.json")
    jb = load_json(PROJECT_ROOT / "Lab11" / "results" / "judge_review.json")
    a = load_json(ROOT / "results" / "rag_compare_llm.json")["after"]
    ja = load_json(ROOT / "results" / "judge_review_after.json")
    names = ["context recall", "citation acc.", "citation valid.",
             "faithfulness", "abstention", "decision acc."]
    before = [b["context_recall"], b["citation_accuracy"], b["citation_id_validity"],
              jb["faithfulness"], b["correct_abstention_rate"], b["decision_accuracy"]]
    after = [a["context_recall"], a["citation_accuracy"], a["citation_id_validity"],
             ja["faithfulness"], a["correct_abstention_rate"], a["decision_accuracy"]]
    x = np.arange(len(names))
    w = 0.38
    fig, ax = plt.subplots(figsize=(10, 5), dpi=160)
    ax.bar(x - w / 2, before, w, label="ЛР11 (до)", color="#b23a48")
    ax.bar(x + w / 2, after, w, label="ЛР14 (після)", color="#2a7f62")
    for i in range(len(names)):
        ax.text(x[i] - w / 2, before[i] + 0.01, f"{before[i]:.3f}", ha="center", fontsize=8)
        ax.text(x[i] + w / 2, after[i] + 0.01, f"{after[i]:.3f}", ha="center", fontsize=8)
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=9)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("значення")
    ax.set_title("Вплив якості сховища на RAG")
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIGURES / "rag_before_after.png")
    plt.close(fig)


def main():
    profile()
    dedup_threshold()
    ci_trend()
    rag()
    print(json.dumps({"figures": [str(p.relative_to(ROOT)) for p in sorted(FIGURES.glob("*.png"))]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
