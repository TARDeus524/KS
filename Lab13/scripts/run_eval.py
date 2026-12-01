#!/usr/bin/env python3
"""Оцінює Метод А і Метод Б на test: P/R/F1, помилки, вартість."""
from __future__ import annotations
import json, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from eval_utils import row_key, gold_key, prf, classification_errors

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "data" / "gold.jsonl"
DOCS = ROOT / "data" / "docs.jsonl"
A = ROOT / "results" / "method_a.jsonl"
B = ROOT / "results" / "method_b.jsonl"
META_B = ROOT / "results" / "method_b_meta.json"
OUT = ROOT / "results" / "eval.json"
ERRORS = ROOT / "results" / "errors.json"


def load_jsonl(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]


def main():
    gold = load_jsonl(GOLD)
    docs = {d["doc_id"]: d for d in load_jsonl(DOCS)}
    gold_test = [g for g in gold if g["split"] == "test"]
    G = {gold_key(g) for g in gold_test}
    test_docs = {g["doc_id"] for g in gold_test}
    a_all = load_jsonl(A)
    b_all = load_jsonl(B)
    a_test = [r for r in a_all if r["doc_id"] in test_docs]
    b_test = [r for r in b_all if r["doc_id"] in test_docs]
    results = {}
    for name, rows in (("A_rules_spacy", a_test), ("B_llm_schema", b_test)):
        pred = {row_key(r) for r in rows}
        results[name] = {"overall": prf(pred, G), "by_relation": {}, "by_entity_type": {}}
        by_rel_pred = defaultdict(set); by_rel_gold = defaultdict(set)
        for r in rows:
            by_rel_pred[r["relation"]].add(row_key(r))
        for g in gold_test:
            by_rel_gold[g["relation"]].add(gold_key(g))
        for rel in sorted(set(by_rel_pred) | set(by_rel_gold)):
            results[name]["by_relation"][rel] = prf(by_rel_pred[rel], by_rel_gold[rel])
        by_type_pred = defaultdict(set); by_type_gold = defaultdict(set)
        for r in rows:
            by_type_pred[r["subject_type"]].add(row_key(r))
        for g in gold_test:
            by_type_gold[g["subject_type"]].add(gold_key(g))
        for typ in sorted(set(by_type_pred) | set(by_type_gold)):
            results[name]["by_entity_type"][typ] = prf(by_type_pred[typ], by_type_gold[typ])
        # частка без підтвердженої цитати
        uncited = 0
        for r in rows:
            text = docs[r["doc_id"]]["text"]
            if not r.get("evidence") or str(r["evidence"]) not in text:
                uncited += 1
        results[name]["uncited"] = uncited
        results[name]["uncited_rate"] = round(uncited / len(rows), 4) if rows else 0.0
        results[name]["predictions"] = len(rows)
        results[name]["cost_usd_per_doc"] = 0.0

    meta = json.loads(META_B.read_text(encoding="utf-8"))
    b_meta = [d for d in meta["docs"] if d["doc_id"] in test_docs]
    results["B_llm_schema"]["test_docs"] = len(b_meta)
    results["B_llm_schema"]["tokens_in"] = sum(c["tokens_in"] for d in b_meta for c in d["chunks"])
    results["B_llm_schema"]["tokens_out"] = sum(c["tokens_out"] for d in b_meta for c in d["chunks"])
    results["B_llm_schema"]["latency_s_total"] = round(sum(d["latency_s"] for d in b_meta), 1)
    results["B_llm_schema"]["latency_s_per_doc"] = round(
        sum(d["latency_s"] for d in b_meta) / len(b_meta), 1) if b_meta else None
    results["A_rules_spacy"]["test_docs"] = len({r["doc_id"] for r in a_test})

    errors = (classification_errors(a_test, gold_test, "A_rules_spacy", docs, limit=10)
              + classification_errors(b_test, gold_test, "B_llm_schema", docs, limit=10))
    ERRORS.write_text(json.dumps(errors, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {"gold_test_statements": len(gold_test), "test_docs": sorted(test_docs),
               "methods": results, "error_categories": {
                   k: sum(1 for e in errors if e["category"] == k)
                   for k in sorted({e["category"] for e in errors})}}
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # markdown
    lines = [
        "# Результат 4. Оцінювання та аналіз помилок", "",
        f"Test: {len(gold_test)} золотих тверджень у {len(test_docs)} документах. "
        "Метод А налаштовано лише на dev (поріг обрано за dev F1); test не використовувався для налаштування.", "",
        "## Загальні метрики", "",
        "| Метод | Precision | Recall | F1 | TP | Прогнозів | Документів | Без цитати | Вартість/док |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, r in results.items():
        o = r["overall"]
        lines.append(f"| {name} | {o['precision']:.3f} | {o['recall']:.3f} | {o['f1']:.3f} | "
                     f"{o['tp']} | {r.get('predictions', 0)} | {r.get('test_docs', 0)} | "
                     f"{r.get('uncited', 0)} | ${r.get('cost_usd_per_doc', 0):.2f} |")
    lines += ["", "## За типами відношень", "",
              "| Відношення | A P | A R | A F1 | B P | B R | B F1 |", "|---|---:|---:|---:|---:|---:|---:|"]
    rels = sorted(set(results["A_rules_spacy"]["by_relation"]) |
                  set(results["B_llm_schema"]["by_relation"]))
    for rel in rels:
        a = results["A_rules_spacy"]["by_relation"].get(rel, {})
        b = results["B_llm_schema"]["by_relation"].get(rel, {})
        lines.append(f"| {rel} | {a.get('precision',0):.3f} | {a.get('recall',0):.3f} | "
                     f"{a.get('f1',0):.3f} | {b.get('precision',0):.3f} | "
                     f"{b.get('recall',0):.3f} | {b.get('f1',0):.3f} |")
    lines += ["", "## Аналіз помилок (≥10)", "",
              "| Метод | Тип | Категорія | Документ | Триплет | Пояснення |",
              "|---|---|---|---|---|---|"]
    for e in errors:
        lines.append(f"| {e['method']} | {e['kind']} | {e['category']} | {e['doc_id']} | "
                     f"{e['subject']} → {e['relation']} → {e['object']} | {e['explanation']} |")
    best = max(results, key=lambda x: results[x]["overall"]["f1"])
    a = results["A_rules_spacy"]["overall"]; b = results["B_llm_schema"]["overall"]
    if b["f1"] <= a["f1"]:
        rec = (f"На test кращий **{best}** (F1 {results[best]['overall']['f1']:.3f}). "
               f"Метод Б дав лише {b['tp']} правильних трійок (P/R/F1 = "
               f"{b['precision']:.3f}/{b['recall']:.3f}/{b['f1']:.3f}) і обробив "
               f"{results['B_llm_schema'].get('test_docs', 0)}/8 test-документів; "
               "валідатор відхилив більшість сирих відповідей через типи/напрямки. "
               "Рекомендація — **правила/spaCy** для цього корпусу; LLM варто застосовувати "
               "як верифікатор або після few-shot-покращення промпту, а не як основний екстрактор.")
    else:
        rec = (f"На test кращий **{best}** (F1 {results[best]['overall']['f1']:.3f}). "
               "Рекомендація — **гібрид**: кандидати Методу А + LLM-верифікація/доповнення "
               "з обов'язковою перевіркою evidence і закритого словника.")
    lines += ["", "## Рекомендація", "", rec, "",
              "Машинні результати — `results/eval.json`, помилки — `results/errors.json`.", ""]
    (ROOT / "docs" / "extraction_eval.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: v["overall"] for k, v in results.items()}, ensure_ascii=False, indent=2))
    print("errors", len(errors), "best", best)


if __name__ == "__main__":
    main()
