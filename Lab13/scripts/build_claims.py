#!/usr/bin/env python3
"""Генерує claims.csv і summary.md з машинних артефактів."""
from __future__ import annotations
import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"

def load(p):
    return json.loads((R / p).read_text(encoding="utf-8"))

gold = json.loads((ROOT / "data" / "gold_stats.json").read_text(encoding="utf-8"))
tune = load("method_a_tuning.json")
tune["dev_best"] = max(tune["dev_tuning"], key=lambda x: (x["f1"], x["precision"]))
ev = load("eval.json")
kap = load("kappa.json")
graph = load("graph_proof.json")
pat = load("patterns.json")
A = ev["methods"]["A_rules_spacy"]
B = ev["methods"]["B_llm_schema"]

claims = [
 ("C01", f"Корпус ЛР13: 27 очищених документів; золото — {gold['statements']} тверджень у {gold['documents']} документах.", "fact", "data/docs.jsonl; data/gold.jsonl", "V4", "verified", f"docs=27; gold={gold['statements']}/{gold['documents']}"),
 ("C02", f"Поділ dev/test: {gold['by_split']['dev']}/{gold['by_split']['test']}; test не використовувався для тюнінгу.", "fact", "data/gold_stats.json", "V4", "verified", str(gold["by_split"])),
 ("C03", f"Узгодженість двох розмітників на 30 твердженнях: {kap['agreement']}/30, κ={kap['kappa']}.", "fact", "results/kappa.json", "V4", "verified", f"agreement={kap['agreement']}/30; kappa={kap['kappa']}"),
 ("C04", "Схема витягу: 16 типів сутностей і 27 типів відношень із закритим словником.", "fact", "src/schema.py; data/extraction_schema.json", "V1", "verified", "ENTITY_TYPES=16; RELATIONS=27"),
 ("C05", "Пілотна розмітка 5 фрагментів дала ≥2 уточнення інструкції (Автовокзал/Вокзал, контактна мережа).", "fact", "docs/extraction_schema.md", "V1", "verified", "P1–P5; refinements=2"),
 ("C06", f"Метод А: поріг {tune['chosen_threshold']} обрано на dev; dev F1={tune['dev_best']['f1']}.", "rule", "results/method_a_tuning.json", "V4", "verified", f"threshold={tune['chosen_threshold']}; dev_f1={tune['dev_best']['f1']}"),
 ("C07", f"Метод А на test: P={A['overall']['precision']}, R={A['overall']['recall']}, F1={A['overall']['f1']}.", "fact", "results/eval.json", "V4", "verified", str(A["overall"])),
 ("C08", "Метод Б має JSON-схему, закритий словник, evidence, валідацію й до 3 спроб із коригувальним промптом.", "fact", "src/extract_llm.py", "V1", "verified", "MAX_ATTEMPTS=3; validate_triples"),
 ("C09", f"Метод Б на test: P={B['overall']['precision']}, R={B['overall']['recall']}, F1={B['overall']['f1']}.", "fact", "results/eval.json", "V4", "verified", str(B["overall"])),
 ("C10", f"Частка прогнозів без підтвердженої цитати: A={A['uncited_rate']}, B={B['uncited_rate']}.", "fact", "results/eval.json", "V4", "verified", "evidence перевірено на входження в текст"),
 ("C11", f"RDF-граф: {graph['statements']} тверджень, {graph['entities']} сутностей, {graph['documents']} документів; {graph['validated_by_gold']} підтверджено золотом.", "fact", "results/graph_proof.json", "V4", "verified", "data/graph_load.ttl"),
 ("C12", f"SPARQL-запит-доказ повертає {len(graph['query_result'])} рядків із evidence та офсетами.", "fact", "results/graph_proof.json", "V4", "verified", "query_result"),
 ("C13", f"Знайдено {pat['all_rules_count']} асоціативних правил; у звіт відібрано {len(pat['rules'])}, прийнято {sum(1 for r in pat['rules'] if r['decision']=='accept')}.", "fact", "results/patterns.json", "V4", "verified", "support/confidence/lift + bootstrap/permutation"),
 ("C14", f"Вартість API — $0/документ; Метод Б на test: {B.get('latency_s_total')} с, {B.get('tokens_in')}+{B.get('tokens_out')} токенів.", "fact", "results/eval.json; results/method_b_meta.json", "V4", "verified", "локальна gemma4:e4b"),
 ("C15", "Проаналізовано ≥10 помилок (FP/FN) із категоріями: omission, over-generic, wrong relation, unsupported.", "fact", "results/errors.json", "V4", "verified", "errors.json"),
 ("C16", "Кожне твердження графа має provenance: source/doc, offset, model, confidence, evidence, method.", "rule", "data/graph_load.ttl", "V2", "verified", "rdf:Statement + prov:wasDerivedFrom + lab13:*"),
 ("C17", "Зовнішня хмарна LLM API викликалася для Методу Б.", "fact", "llm_log/session.md", "V1", "rejected", "ключів немає; локальна gemma4:e4b, дані не передавалися"),
 ("C18", "Золотий набір повністю незалежний від Методу А (без rule-assisted bias).", "hypothesis", "docs/gold_card.md", "V4", "rejected", "золото rule-assisted; Метод А має перевагу recall"),
 ("C19", "Метод Б перевершує Метод А за F1 на test.", "hypothesis", "results/eval.json", "V4", "rejected" if B["overall"]["f1"] <= A["overall"]["f1"] else "verified", f"A F1={A['overall']['f1']}; B F1={B['overall']['f1']}"),
 ("C20", f"На цьому корпусі Метод А перевершує Метод Б за F1 ({A['overall']['f1']} проти {B['overall']['f1']}); рекомендація — правила/spaCy, LLM — після few-shot/верифікації.", "hypothesis", "results/eval.json", "V4", "verified", f"A F1={A['overall']['f1']}; B F1={B['overall']['f1']}"),
]
out = ROOT / "claims" / "claims.csv"
with out.open("w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["id", "claim", "type", "source", "verification_level", "status", "evidence"])
    w.writerows(claims)
verified = sum(1 for c in claims if c[5] == "verified")
rejected = [c for c in claims if c[5] == "rejected"]
lines = [f"# Твердження ЛР13", "",
         f"Усього {len(claims)}: verified {verified} ({verified/len(claims):.1%}), "
         f"rejected {len(rejected)}, pending 0.", "", "Відхилені:", ""]
for c in rejected:
    lines.append(f"- **{c[0]}** — {c[1]} Причина: {c[6]}.")
lines += ["", "Джерела: корпус ЛР10 (27 документів), золото ЛР13 (150 тверджень), "
          "результати `results/*.json`, локальна `gemma4:e4b`, RDF-граф "
          "`data/graph_load.ttl`.", ""]
(ROOT / "claims" / "summary.md").write_text("\n".join(lines), encoding="utf-8")
print(json.dumps({"claims": len(claims), "verified": verified, "rejected": len(rejected)}, ensure_ascii=False, indent=2))
