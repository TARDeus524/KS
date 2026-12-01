# -*- coding: utf-8 -*-
"""R5: звіт «до/після» для метрик якості та RAG."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from common import ENRICHED, QUALITY, ROOT as PROJECT_ROOT, load_json  # noqa: E402

OUT = QUALITY / "after_report.md"


def main():
    b = load_json(QUALITY / "metrics.json")
    a = load_json(QUALITY / "after_metrics.json")
    dedup = load_json(QUALITY / "dedup_results.json")
    stats = load_json(ENRICHED / "after_stats.json")
    rag_before = load_json(PROJECT_ROOT / "Lab11" / "results" / "rag_metrics.json")
    judge_before = load_json(PROJECT_ROOT / "Lab11" / "results" / "judge_review.json")
    rag_after_cmp = load_json(ROOT / "results" / "rag_compare_llm.json")
    rag_after = rag_after_cmp["after"]
    judge_after = load_json(ROOT / "results" / "judge_review_after.json")
    cards = load_json(ROOT / "data" / "rag_cards_after.json")

    bm = {m["id"]: m for m in b["metrics"]}
    am = {m["id"]: m for m in a["metrics"]}

    lines = []
    lines.append("# Після покращення та вплив на RAG (ЛР14)\n")
    lines.append(f"- Baseline: `{b['version']}`; after: `{a['version']}`")
    lines.append(f"- Записів інвентаря: {b['n_records']} → {a['n_records']}")
    lines.append(f"- Метрик якості: пройдено {b['passed']}/{len(b['metrics'])} → "
                 f"{a['passed']}/{len(a['metrics'])}\n")

    lines.append("## Якість сховища: до/після\n")
    lines.append("| Вимір | Метрика | До | Після | Поріг |")
    lines.append("|---|---|---:|---:|---:|")
    for mid, mb in bm.items():
        ma = am[mid]
        comp = "≥" if mb["comparator"] == ">=" else "≤"
        lines.append(
            f"| {mb['dimension']} | {mb['name']} | {mb['value']} | {ma['value']} | "
            f"{comp} {mb['threshold']} |"
        )
    lines.append("\n## RAG: до/після\n")
    lines.append("| Метрика | ЛР11 (до) | ЛР14 (після) | Δ |")
    lines.append("|---|---:|---:|---:|")
    rag_rows = [
        ("context recall", rag_before["context_recall"], rag_after["context_recall"]),
        ("citation accuracy", rag_before["citation_accuracy"], rag_after["citation_accuracy"]),
        ("citation ID validity", rag_before["citation_id_validity"],
         rag_after["citation_id_validity"]),
        ("faithfulness (рубрика)", judge_before["faithfulness"], judge_after["faithfulness"]),
        ("correct abstention", rag_before["correct_abstention_rate"],
         rag_after["correct_abstention_rate"]),
        ("decision accuracy", rag_before["decision_accuracy"], rag_after["decision_accuracy"]),
        ("p50 latency, с", round(rag_before["latency_ms"]["p50"] / 1000, 1),
         round(rag_after["latency_ms"]["p50"] / 1000, 1)),
    ]
    for name, x, y in rag_rows:
        lines.append(f"| {name} | {x} | {y} | {round(y - x, 4):+} |")
    lines.append(
        f"\nСуддя: до — n={judge_before['n_judged']} ({judge_before['faithful_n']} faithful); "
        f"після — n={judge_after['n_judged']} ({judge_after['faithful_n']} faithful). "
        "AS09/AS15 — хибні відмови, тому поза знаменником faithfulness."
    )
    lines.append(
        f"\nКонтрольований extractive-прогін (однаковий генератор, лише контекст): "
        f"context recall {load_json(ROOT/'results'/'rag_compare_extractive.json')['baseline']['context_recall']} → "
        f"{load_json(ROOT/'results'/'rag_compare_extractive.json')['after']['context_recall']}; "
        "тобто покращення сховища не змінило recall — провали пошуку AS07/AS09/AS14/AS15 "
        "лежать у запитах/покритті корпусу, а не в дублікатах."
    )

    lines.append("\n## Дедуплікація: до/після\n")
    lines.append(f"- Gold: {dedup['n_gold']} пар (dev {dedup['split']['dev']} / test {dedup['split']['test']})")
    lines.append(f"- Поріг (тюнінг лише на dev): {dedup['threshold']}")
    lines.append(f"- Test: P={dedup['test']['precision']}, R={dedup['test']['recall']}, "
                 f"F1={dedup['test']['f1']}; blocking recall={dedup['blocking']['blocking_recall']}")
    lines.append(f"- Після: {stats['merged_records_removed']} записів злито/прибрано; "
                 f"кластерів {stats['clusters_merged']}; дубльованих тверджень "
                 f"{stats['removed_duplicate_statements']}; generic-тверджень "
                 f"{stats['removed_generic_statements']}")
    lines.append(f"- Унікальних тверджень: 329 → {stats['after_unique_statements']} "
                 f"({stats['after_verified_statements']} verified, "
                 f"{stats['after_unverified_statements']} unverified); "
                 f"додано {stats['added_inverse_edges']} обернених ребер")

    lines.append("\n## Аналіз впливу (≥3 висновки)\n")
    lines.append(
        "1. **Дедуплікація й generic-cleanup прибрали шум, але не підняли context recall.** "
        f"Частка дубльованих тверджень {bm['uniqueness.statement_duplicate_rate']['value']} → "
        f"{am['uniqueness.statement_duplicate_rate']['value']}, зайвих сутностей "
        f"{bm['uniqueness.entity_duplicate_rate']['value']} → "
        f"{am['uniqueness.entity_duplicate_rate']['value']}; натомість recall лишився "
        f"{rag_after['context_recall']}, бо 4/15 answerable провалів — це нестача потрібного "
        "фрагмента в корпусі/запиті (велосипедні світлофори, GTFS ferry/route_type, "
        "обов'язкові файли GTFS), а не дублікати."
    )
    lines.append(
        "2. **Суперечності та provenance підвищили довіру до відповідей.** "
        f"Точність експертної вибірки {bm['accuracy.expert_sample']['value']} → "
        f"{am['accuracy.expert_sample']['value']}; citation ID validity "
        f"{rag_before['citation_id_validity']} → {rag_after['citation_id_validity']}; "
        f"faithfulness за рубрикою {judge_before['faithfulness']} → {judge_after['faithfulness']}. "
        "Причина — верифіковані картки з provenance та менше невалідних цитат у контексті."
    )
    lines.append(
        "3. **Повнота й актуальність підписів зробили сховище придатним для каталогу й аудиту.** "
        f"label coverage {bm['completeness.label_coverage']['value']} → "
        f"{am['completeness.label_coverage']['value']}; provenance "
        f"{bm['provenance.entity_provenance']['value']} → "
        f"{am['provenance.entity_provenance']['value']}; freshness "
        f"{bm['timeliness.fresh_share']['value']} → {am['timeliness.fresh_share']['value']}. "
        "Це не впливає прямо на recall, але дає пояснюваність і дозволяє CI-контроль."
    )
    lines.append(
        "4. **Ціна очищення — покриття.** Після злиття лишилося "
        f"{stats['after_unique_statements']} унікальних тверджень (з них "
        f"{stats['after_verified_statements']} verified). Це підвищило precision, але "
        "додаткова хибна відмова AS15 і decision accuracy 0.9333 → 0.9 показують, що "
        "наступний крок — не лише видаляти, а й додавати верифіковані факти з нових джерел."
    )

    lines.append("\n## Процес підтримки\n")
    lines.append("| Роль | Відповідальність |")
    lines.append("|---|---|")
    lines.append("| Власник сховища (студент) | щотижневий запуск quality gate; тріаж алертів; "
                 "оновлення `quality/metrics.json` |")
    lines.append("| Доменний експерт (перевізник/кафедра) | щомісячний аудит 30 фактів; "
                 "затвердження конфліктних рішень |")
    lines.append("| CI maintainer | підтримка `.github/workflows/quality.yml`, "
                 "порогів і тренду |")
    lines.append("")
    lines.append("- **Періодичність:** CI — на кожен push/PR; метрики — щотижня; "
                 "конфлікти — щомісяця; повний аудит — щокварталу.")
    lines.append("- **Пороги/алерти:** будь-який FAIL у `quality/ci/quality_report.md` блокує merge; "
                 "duplicate rate > 5%, unlabeled > 5%, accuracy < 0.90, faithfulness < 0.80 — "
                 "P1-алерт власнику.")
    lines.append("- **Відкат:** `quality/merge_demo.json` зберігає `merge_log` і `unmerge_demo`; "
                 "`quality/alternatives.ttl` — альтернативні значення з provenance.")
    lines.append("- **Оновлення знань:** нові факти проходять evidence-перевірку, "
                 "дедуплікацію, conflict-check і лише потім потрапляють у `store_after.ttl`.")
    lines.append("")
    lines.append("## Обмеження\n")
    lines.append("- RAG-метрики — локальна gemma4:e4b на CPU; RAGAS не запускався, "
                 "faithfulness — рубрика LLM-судді + proxy.")
    lines.append("- Суддя після — сесійна LLM, не незалежна розмітка; потрібна ручна перевірка.")
    lines.append("- Gold дедуплікації — 100 пар, curated; 1.0 на test не гарантує "
                 "продуктивність на довільних парах.")
    lines.append("- After-сховище містить 42 verified факти; це precision-oriented, "
                 "не повне покриття предметної області.")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(OUT), "lines": len(lines)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
