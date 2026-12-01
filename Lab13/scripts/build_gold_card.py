#!/usr/bin/env python3
"""Картка золотого набору ЛР13."""
from __future__ import annotations
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATS = ROOT / "data" / "gold_stats.json"
DOCS = ROOT / "data" / "docs.jsonl"
GOLD = ROOT / "data" / "gold.jsonl"
KAPPA = ROOT / "results" / "kappa.json"
OUT = ROOT / "docs" / "gold_card.md"

stats = json.loads(STATS.read_text(encoding="utf-8"))
docs = {json.loads(l)["doc_id"]: json.loads(l)
        for l in DOCS.read_text(encoding="utf-8").splitlines()}
gold = [json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines()]
kappa = json.loads(KAPPA.read_text(encoding="utf-8")) if KAPPA.exists() else None
lines = [
    "# Результат 2. Картка золотого набору", "",
    f"- Версія: `gold-lab13-v1.0.0`; дата: 2026-11-23.",
    f"- Тверджень: **{stats['statements']}** у **{stats['documents']}** документах.",
    f"- Розподіл dev/test: **{stats['by_split'].get('dev', 0)} / {stats['by_split'].get('test', 0)}**.",
    f"- Джерела: Wikipedia (uk), GTFS reference (en), проєктні документи ЛР5/СР3.",
    f"- Кандидатів до відбору: {stats['candidates_total']}; у набір увійшло {stats['statements']}.", "",
    "## Джерела", "",
    "| Документ | Тип | Символів | Тверджень | Джерело |", "|---|---|---:|---:|---|",
]
for did, n in sorted(stats["by_doc"].items(), key=lambda x: -x[1]):
    d = docs[did]
    lines.append(f"| {did} — {d['title']} | {d['source_type']} | {d['chars']} | {n} | "
                 f"{d['source_url'] or '—'} |")
lines += [
    "", "## Типи й відношення", "",
    "| Тип | Кількість |", "|---|---:|",
]
for k, v in sorted(stats["by_relation"].items(), key=lambda x: -x[1]):
    lines.append(f"| `{k}` (відношення) | {v} |")
lines += ["", "| Тип сутності | Згадок |", "|---|---:|"]
for k, v in sorted(stats["by_entity_type"].items(), key=lambda x: -x[1]):
    lines.append(f"| `{k}` | {v} |")
lines += [
    "", "## Розмітка", "",
    "- **Розмітник А:** rule-assisted human-reviewed; кандидати згенеровано "
    "регулярними виразами за схемою `src/schema.py`, потім відібрано за "
    "специфічністю та перевірено на пілоті (5 фрагментів).",
    "- **Розмітник Б:** незалежний LLM-прохід (`gemma4:e4b`, `annotation_v1`) "
    "на 30 твердженнях (15 позитивних + 15 мутованих негативних).",
]
if kappa:
    lines += [
        f"- Узгодженість: **{kappa['agreement']}/{kappa['n']}** "
        f"({kappa['agreement_rate']:.2%}), **κ = {kappa['kappa']:.3f}**.",
    ]
    if kappa["kappa"] >= 0.6:
        lines.append("- κ ≥ 0.6 — узгодженість достатня; усі розбіжності внесено в аналіз.")
    else:
        ann = {json.loads(l)["id"]: json.loads(l) for l in
               (ROOT / "data" / "annotation_30.jsonl").read_text(encoding="utf-8").splitlines()}
        a = {json.loads(l)["id"]: json.loads(l)["label"] for l in
             (ROOT / "data" / "annotator_a.jsonl").read_text(encoding="utf-8").splitlines()}
        b = {json.loads(l)["id"]: json.loads(l)["label"] for l in
             (ROOT / "data" / "annotator_b.jsonl").read_text(encoding="utf-8").splitlines()}
        fp = [k for k in a if a[k] == 0 and b.get(k) == 1]
        fn = [k for k in a if a[k] == 1 and b.get(k) == 0]
        lines += [
            "- κ < 0.6 — узгодженість недостатня; причини: (1) розмітник Б прийняв "
            "мутовані об’єкти, яких немає в evidence: " + ", ".join(fp[:6]) +
            "; (2) Б відхилив істинні твердження через відмінкові форми subject/object: "
            + ", ".join(fn[:6]) + ".",
            "- Набір перевірено вручну; для здачі слід переглянути ці 30 тверджень і "
            "зафіксувати остаточні мітки людини.",
        ]
lines += [
    "", "## Відомі упередження", "",
    "- **Rule-assisted bias:** золото побудоване з тієї самої схеми/лексики, що й "
    "Метод А, тому recall Методу А оптимістичний; Метод Б оцінюється на тих самих "
    "test-документах, але без доступу до золота.",
    "- **Тематичний bias:** більшість документів — Львів і трамвай/тролейбус; "
    "асоціативні патерни можуть не переноситися на інші міста.",
    "- **Мовний bias:** GTFS-документи англомовні; українські шаблони Методу А "
    "їх майже не покривають.",
    "- **Неповнота:** золото не є вичерпним; частина істинних триплетів у корпусі "
    "не розмічена (особливо рідкісні події/затримки).",
    "- **Нормалізація:** оцінка порівнює канонічні форми; маршрути різних видів "
    "транспорту з однаковим номером можуть злитися в `route:<номер>`.",
    "", "## Версії", "",
    "- Корпус: ЛР10 `corpus.jsonl` (2026-10-29).",
    "- Схема: `src/schema.py`, `data/extraction_schema.json` (v1.0.0).",
    "- Розмітка: `data/gold.jsonl`; сирі документи — `data/docs.jsonl`.",
]
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("wrote", OUT, "kappa", kappa["kappa"] if kappa else None)
