#!/usr/bin/env python3
"""Схема конвеєра ЛР13 та (після eval) порівняння методів."""
from __future__ import annotations
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def box(ax, x, y, w, h, title, body, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02",
                                linewidth=1.2, edgecolor="#333", facecolor=color))
    ax.text(x + w / 2, y + h - 0.12, title, ha="center", va="top",
            fontsize=9, fontweight="bold")
    ax.text(x + 0.08, y + h - 0.35, body, ha="left", va="top",
            fontsize=6.6, linespacing=1.2)


def pipeline():
    fig, ax = plt.subplots(figsize=(12, 5.2))
    ax.set_xlim(0, 12); ax.set_ylim(0, 5.4); ax.axis("off")
    box(ax, 0.2, 3.6, 2.2, 1.5, "Корпус ЛР10", "44 документи\n614 фрагментів", "#DCE9F7")
    box(ax, 2.8, 3.6, 2.2, 1.5, "Очищення", "27 документів\nMarkdown/таблиці", "#DCE9F7")
    box(ax, 5.4, 3.6, 2.2, 1.5, "Схема", "16 сутностей\n27 відношень", "#EADFF3")
    box(ax, 8.0, 4.35, 3.7, 0.85, "Метод А: правила + spaCy", "EntityRuler, regex, поріг dev", "#E4F1E4")
    box(ax, 8.0, 3.1, 3.7, 0.85, "Метод Б: LLM gemma4:e4b", "schema, closed vocab, evidence, 3 attempts", "#FBE3E0")
    box(ax, 5.4, 0.3, 2.2, 1.5, "Золото + κ", "150 тверджень\n20 документів", "#FFF3D6")
    box(ax, 8.0, 0.3, 3.7, 1.5, "Оцінювання / граф / патерни", "P/R/F1, 10+ помилок\nRDF provenance, 6 правил", "#FFF3D6")
    box(ax, 0.2, 0.3, 4.6, 1.5, "Test (62 твердження, 8 документів)", "dev/test split; тюнінг лише на dev", "#FFF3D6")
    arrows = [
        ((2.4, 4.35), (2.8, 4.35)), ((5.0, 4.35), (5.4, 4.35)),
        ((7.6, 4.35), (8.0, 4.75)), ((7.6, 3.9), (8.0, 3.5)),
        ((6.5, 3.6), (6.5, 1.8)), ((6.5, 0.3), (8.0, 0.9)),
        ((8.0, 1.05), (8.0, 3.1)), ((4.8, 1.05), (5.4, 1.05)),
    ]
    for (x1, y1), (x2, y2) in arrows:
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="->",
                                     lw=1.4, color="#1F5FA8"))
    ax.text(6.0, 5.25, "ЛР13: конвеєр витягу знань із текстів", ha="center",
            fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(DOCS / "pipeline.png", dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def comparison():
    p = ROOT / "results" / "eval.json"
    if not p.exists():
        return
    d = json.loads(p.read_text(encoding="utf-8"))["methods"]
    labels = ["Precision", "Recall", "F1"]
    A = [d["A_rules_spacy"]["overall"][k] for k in ("precision", "recall", "f1")]
    B = [d["B_llm_schema"]["overall"][k] for k in ("precision", "recall", "f1")]
    import numpy as np
    x = np.arange(len(labels)); w = 0.36
    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    ax.bar(x - w / 2, A, w, label="Метод А (rules/spaCy)", color="#4C78A8")
    ax.bar(x + w / 2, B, w, label="Метод Б (LLM)", color="#C44E52")
    ax.set_xticks(x); ax.set_xticklabels(labels); ax.set_ylim(0, 1.05)
    ax.set_ylabel("Значення"); ax.grid(axis="y", alpha=0.3)
    ax.legend(); ax.set_title("Порівняння методів на test")
    for i, (a, b) in enumerate(zip(A, B)):
        ax.text(i - w / 2, a + 0.02, f"{a:.3f}", ha="center", fontsize=8)
        ax.text(i + w / 2, b + 0.02, f"{b:.3f}", ha="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(DOCS / "method_comparison.png", dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    pipeline()
    comparison()
    print("figures done")
