# -*- coding: utf-8 -*-
"""Валідація та побудова золотої множини запитів ЛР10.

Вхід:  llm_log/2026-11-10_gold_raw_v1.jsonl — чернетка, згенерована LLM.
Вихід: eval/gold.jsonl (qid, query, type, anchors, relevant_fragments),
       results/gold_stats.json, docs/gold_card.md.

Модель релевантності: якір = дослівний фрагмент релевантного речення;
фрагмент корпусу релевантний запиту, якщо містить хоча б один якір
(після нормалізації пробілів). Скрипт ПОМИЛКУ, якщо якір не знайдено
дослівно в жодному фрагменті корпусу.
"""
import json
import random
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import kb10

RAW_GOLD = kb10.LLM_LOG / "2026-11-10_gold_raw_v1.jsonl"
OUT_GOLD = kb10.EVAL / "gold.jsonl"
OUT_STATS = kb10.RESULTS / "gold_stats.json"
OUT_CARD = kb10.DOCS / "gold_card.md"

MANDATORY_MIN = {"keyword": 15, "paraphrase": 10, "multi_step": 7, "unanswerable": 5}
# Вибірка для kappa: тільки запити з еталоном (answerable), 4+3+3 = 10 запитів.
KAPPA_COUNTS = {"keyword": 4, "paraphrase": 3, "multi_step": 3}
SEED = 42


def main():
    from collections import Counter, defaultdict

    corpus = kb10.load_corpus()
    frag_text = {r["fragment_id"]: kb10.normalize_whitespace(r["text"]) for r in corpus}

    raw = []
    for line in RAW_GOLD.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            raw.append(json.loads(line))

    type_counts = Counter(r["type"] for r in raw)
    errors, gold = [], []
    for row in raw:
        qid, qtype = row.get("qid"), row.get("type")
        anchors = row.get("anchors") or []
        if qtype not in MANDATORY_MIN:
            errors.append(f"{qid}: невідомий тип {qtype}")
            continue
        if qtype == "unanswerable" and anchors:
            errors.append(f"{qid}: unanswerable не може мати якорів")
            continue
        if qtype != "unanswerable" and not anchors:
            errors.append(f"{qid}: немає якорів для типу {qtype}")
            continue
        hits, miss, frag_ids = [], [], set()
        for a in anchors:
            na = kb10.normalize_whitespace(a)
            fids = sorted(fid for fid, t in frag_text.items() if na in t)
            if not fids:
                miss.append(a)
            else:
                hits.append({"anchor": a, "fragments": fids})
                frag_ids.update(fids)
        if miss:
            errors.append(f"{qid}: якір не знайдено в корпусі: {miss}")
        gold.append(
            {
                "qid": qid,
                "query": row["query"],
                "type": qtype,
                "anchors": [h["anchor"] for h in hits],
                "anchor_hits": hits,
                "relevant_fragments": sorted(frag_ids),
            }
        )

    if errors:
        print("ПОМИЛКИ ВАЛІДАЦІЇ:")
        for e in errors:
            print(" -", e)
        sys.exit(1)

    if type_counts["keyword"] < MANDATORY_MIN["keyword"]:
        errors.append(f"keyword: {type_counts['keyword']} < 15")
    if type_counts["paraphrase"] < MANDATORY_MIN["paraphrase"]:
        errors.append(f"paraphrase: {type_counts['paraphrase']} < 10")
    if type_counts["multi_step"] < MANDATORY_MIN["multi_step"]:
        errors.append(f"multi_step: {type_counts['multi_step']} < 7")
    if type_counts["unanswerable"] < MANDATORY_MIN["unanswerable"]:
        errors.append(f"unanswerable: {type_counts['unanswerable']} < 5")
    if type_counts["unanswerable"] + sum(type_counts.values()) < 40:
        pass  # перевірка нижче
    if sum(type_counts.values()) < 40:
        errors.append(f"усього {sum(type_counts.values())} < 40")
    if errors:
        print("ПОМИЛКИ БАЛАНСУ:")
        for e in errors:
            print(" -", e)
        sys.exit(1)

    OUT_GOLD.parent.mkdir(exist_ok=True)
    with OUT_GOLD.open("w", encoding="utf-8") as f:
        for row in gold:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # Стратифікована вибірка для kappa: тільки answerable, 4 keyword + 3 + 3
    rng = random.Random(SEED)
    by_type = defaultdict(list)
    for row in gold:
        if row["relevant_fragments"]:
            by_type[row["type"]].append(row)
    kappa_subset = []
    for t in ("keyword", "paraphrase", "multi_step"):
        items = sorted(by_type[t], key=lambda r: r["qid"])
        kappa_subset.extend(rng.sample(items, KAPPA_COUNTS[t]))

    n_frag_hit = sum(1 for r in gold if r["relevant_fragments"])
    avg_fragments = sum(len(r["relevant_fragments"]) for r in gold) / max(n_frag_hit, 1)
    docs_covered = sorted(
        {fid.split("_")[0] + "_" + fid.split("_")[1] for r in gold for fid in r["relevant_fragments"]}
    )

    stats = {
        "date": date.today().isoformat(),
        "source_raw": str(RAW_GOLD.relative_to(kb10.LAB10)),
        "total": len(gold),
        "by_type": dict(type_counts),
        "min_required": MANDATORY_MIN,
        "queries_with_relevant_fragments": n_frag_hit,
        "unanswerable_without_fragments": type_counts["unanswerable"],
        "avg_reference_fragments": round(avg_fragments, 2),
        "docs_covered_count": len(docs_covered),
        "kappa_subset": sorted(r["qid"] for r in kappa_subset),
        "kappa_subset_size": len(kappa_subset),
        "relevance_model": "фрагмент релевантний, якщо містить дослівний якір після нормалізації пробілів",
    }
    OUT_STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")

    card = [
        "# Gold set ЛР10 — людський огляд",
        "",
        f"- Джерело: `{stats['source_raw']}`; валідація: `scripts/build_gold.py`.",
        f"- Усього запитів: **{stats['total']}** "
        f"(keyword {type_counts['keyword']}, paraphrase {type_counts['paraphrase']}, "
        f"multi_step {type_counts['multi_step']}, unanswerable {type_counts['unanswerable']}).",
        f"- Запитів із релевантними фрагментами: {n_frag_hit}; "
        f"середня кількість еталонних фрагментів: {stats['avg_reference_fragments']}.",
        f"- Вибірка для kappa ({stats['kappa_subset_size']}): {', '.join(stats['kappa_subset'])}.",
        "",
        "## Модель релевантності",
        "",
        "Для кожного запиту типу keyword/paraphrase/multi_step людина (з участю LLM) "
        "вказує якорі — короткі дослівні фрагменти релевантних речень. Скрипт перевіряє, "
        "що кожен якір входить у текст якогось фрагмента корпусу, і фіксує перелік "
        "релевантних фрагментів. Релевантність фрагмента визначається тільки за якорями, "
        "повторного людського судження на кожному кроці евалюації немає.",
        "",
        "## Запити",
        "",
        "| qid | тип | запит | якорів | фрагментів |",
        "|---|---|---|---|---|",
    ]
    for r in gold:
        card.append(
            f"| {r['qid']} | {r['type']} | {kb10.normalize_whitespace(r['query'])} "
            f"| {len(r['anchors'])} | {len(r['relevant_fragments'])} |"
        )
    OUT_CARD.write_text("\n".join(card) + "\n", encoding="utf-8")

    print(f"OK: {len(gold)} запитів -> {OUT_GOLD.name}, {OUT_STATS.name}, {OUT_CARD.name}")
    print(json.dumps({k: stats[k] for k in ("total", "by_type", "avg_reference_fragments")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
