# -*- coding: utf-8 -*-
"""R1/R5: вимірювання профілю якості сховища (baseline та after).

Метрики за 8 вимірами: повнота, узгодженість, точність, актуальність,
унікальність, походження, валідність, доступність. Числа беруться лише з
артефактів (inventory.json, store_*.ttl, dedup_results.json,
accuracy_sample.csv, pyshacl, jsonschema).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from jsonschema import Draft202012Validator
from pyshacl import validate
from rdflib import Graph, Namespace, OWL, RDF, RDFS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from common import (  # noqa: E402
    AFTER_VERSION,
    BASELINE_VERSION,
    CI,
    DATA,
    ENRICHED,
    QUALITY,
    TODAY,
    lab13_statements,
    load_json,
    load_lab12_dims,
    load_lab13_graph,
    load_lab8_graph,
    write_json,
)

MM = Namespace("https://knowledge.uni.lviv.ua/mobility#")
LAB13 = Namespace("https://knowledge.uni.lviv.ua/lab13/")

METRICS_OUT = QUALITY / "metrics.json"
PROFILE_OUT = QUALITY / "profile_baseline.md"
AFTER_METRICS = QUALITY / "after_metrics.json"
AFTER_PROFILE = QUALITY / "after_profile.md"


def ratio(n, d):
    return round(n / d, 4) if d else 0.0


def metric(mid, dimension, name, value, threshold, comparator, formula, source, details=""):
    if comparator == ">=":
        ok = value >= threshold
    else:
        ok = value <= threshold
    return {
        "id": mid,
        "dimension": dimension,
        "name": name,
        "value": round(float(value), 4),
        "threshold": threshold,
        "comparator": comparator,
        "status": "pass" if ok else "fail",
        "formula": formula,
        "source": source,
        "details": details,
    }


def required_ok(rec):
    if not rec.get("label"):
        return False
    if not rec.get("source_id") or not rec.get("provenance"):
        return False
    kind = rec["kind"]
    attrs = rec.get("attrs", {})
    if kind == "stop":
        return "latitude" in attrs or rec.get("evidence_count", 0) > 0
    if kind == "route":
        return bool(attrs.get("mode") or attrs.get("modes") or rec.get("evidence_count", 0) > 0)
    if kind == "vehicle":
        return bool(attrs.get("vehicleId") or rec.get("evidence_count", 0) > 0)
    if kind == "class":
        return True
    if kind in {"stop", "route", "vehicle"}:
        return bool(rec.get("evidence_count", 0) > 0)
    return True


def fresh(rec):
    if rec["kind"] == "class":
        return True
    d = str(rec.get("date") or "")
    attrs = rec.get("attrs", {})
    if d.startswith("2026"):
        return True
    for key in ("valid_to", "validTo"):
        if str(attrs.get(key, "")) >= "2026-11-30":
            return True
    if str(attrs.get("is_current", "")).lower() == "true":
        return True
    return False


def lab8_consistency(store_path=None):
    g = Graph()
    if store_path is not None:
        g.parse(store_path)
    else:
        g = load_lab8_graph()
    meta = {
        OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.FunctionalProperty,
        OWL.Restriction, OWL.AllDisjointClasses, OWL.Ontology, OWL.TransitiveProperty,
        OWL.SymmetricProperty,
    }

    def data_subject(s):
        types = set(g.objects(s, RDF.type))
        return str(s).startswith(str(MM)) and not (types & meta)

    total = 0
    missing = 0
    for p, q in g.subject_objects(OWL.inverseOf):
        for s, o in g.subject_objects(p):
            if not data_subject(s):
                continue
            total += 1
            if (o, q, s) not in g:
                missing += 1
    funcs = set(g.subjects(RDF.type, OWL.FunctionalProperty))
    viol = 0
    for p in funcs:
        vals = defaultdict(set)
        for s, o in g.subject_objects(p):
            if data_subject(s):
                vals[s].add(o)
        viol += sum(1 for v in vals.values() if len(v) > 1)
    return total, missing, viol


def shacl_result(store_path):
    data = Graph().parse(store_path)
    shapes = Graph().parse(QUALITY / "shapes.ttl")
    conforms, report, _text = validate(
        data, shacl_graph=shapes, inference="rdfs", advanced=True
    )
    SH = Namespace("http://www.w3.org/ns/shacl#")
    violations = len(list(report.subjects(None, SH.ValidationResult)))
    focus = {str(x) for x in report.objects(None, SH.focusNode)}
    return conforms, violations, focus


def json_schema_result(rows):
    schema = load_json(QUALITY / "tests" / "inventory.schema.json")
    v = Draft202012Validator(schema)
    bad = 0
    for r in rows:
        if list(v.iter_errors(r)):
            bad += 1
    return len(rows) - bad, bad, len(rows)


def compute(rows, store_path, version, accuracy_summary, dedup_data, after=False):
    n = len(rows)
    values = {}
    values["label_coverage"] = ratio(sum(1 for r in rows if r.get("label")), n)
    values["required_fields"] = ratio(sum(1 for r in rows if required_ok(r)), n)
    values["provenance_entities"] = ratio(sum(1 for r in rows if r.get("provenance")), n)
    values["fresh"] = ratio(sum(1 for r in rows if fresh(r)), n)
    values["accessible"] = ratio(
        sum(1 for r in rows if r.get("label") and r.get("provenance")
            and r.get("sensitivity") == "public"), n
    )
    inv_total, inv_missing, func_viol = lab8_consistency(store_path)
    values["inverse_closure"] = ratio(inv_total - inv_missing, inv_total)
    values["inverse_missing"] = inv_missing
    values["functional_violations"] = func_viol

    g13 = Graph()
    g13.parse(store_path)
    stmts = lab13_statements(g13)
    sigs = Counter(
        (s["subject"], s["predicate"], s["object"]) for s in stmts
    )
    extra = sum(v - 1 for v in sigs.values() if v > 1)
    values["statement_duplicate_rate"] = ratio(extra, len(stmts))
    values["statement_provenance"] = ratio(
        sum(1 for s in stmts if s["doc"] and s["evidence"]), len(stmts)
    )
    total_entities = n
    ent_extra = dedup_data["stats"]["entities_in_clusters"] - dedup_data["stats"]["clusters"]
    values["entity_duplicate_rate"] = ratio(ent_extra, total_entities)

    conforms, shacl_viol, focus = shacl_result(store_path)
    values["shacl_conformance"] = 1.0 if conforms else ratio(n - len(focus), n)
    values["shacl_violations"] = shacl_viol
    ok, bad, total = json_schema_result(rows)
    values["json_schema_valid"] = ratio(ok, total)
    values["json_schema_invalid"] = bad
    values["accuracy"] = accuracy_summary["accuracy"]

    smoke = load_json(ROOT.parent / "Lab11" / "results" / "api_smoke.json")
    values["api_smoke"] = ratio(smoke["passed"], smoke["total"])

    metrics = [
        metric("completeness.label_coverage", "повнота", "Частка сутностей із назвою/підписом",
               values["label_coverage"], 0.95, ">=", "labeled / all", "data/inventory.json"),
        metric("completeness.required_fields", "повнота", "Заповненість обов'язкових полів за типом",
               values["required_fields"], 0.95, ">=", "valid required / all", "data/inventory.json"),
        metric("consistency.inverse_closure", "узгодженість", "Явна взаємність обернених властивостей",
               values["inverse_closure"], 0.98, ">=",
               "(inverse_edges - missing) / inverse_edges", "Lab8/data/kb.ttl",
               f"missing={inv_missing}, total={inv_total}"),
        metric("consistency.functional_violations", "узгодженість", "Порушення функціональних властивостей",
               values["functional_violations"], 0, "<=", "count", "Lab8/data/kb.ttl"),
        metric("accuracy.expert_sample", "точність", "Точність на експертній вибірці 30 фактів",
               values["accuracy"], 0.90, ">=", "correct / 30", "quality/accuracy_sample.csv"),
        metric("timeliness.fresh_share", "актуальність", "Частка свіжих записів (2026 / чинні версії)",
               values["fresh"], 0.90, ">=", "fresh / all", "data/inventory.json"),
        metric("uniqueness.statement_duplicate_rate", "унікальність", "Частка дубльованих тверджень ЛР13",
               values["statement_duplicate_rate"], 0.05, "<=",
               "(statements - distinct) / statements", "Lab13/data/graph_load.ttl"),
        metric("uniqueness.entity_duplicate_rate", "унікальність", "Частка зайвих записів у кластерах дублікатів",
               values["entity_duplicate_rate"], 0.10, "<=",
               "(entities_in_clusters - clusters) / all", "quality/merge_demo.json"),
        metric("provenance.statement_provenance", "походження", "Частка тверджень із provenance та evidence",
               values["statement_provenance"], 1.0, ">=", "with prov / statements",
               "Lab13/data/graph_load.ttl"),
        metric("provenance.entity_provenance", "походження", "Частка сутностей із provenance",
               values["provenance_entities"], 0.95, ">=", "with source / all", "data/inventory.json"),
        metric("validity.shacl_conformance", "валідність", "Відповідність SHACL-формам",
               values["shacl_conformance"], 1.0, ">=", "conforms", "quality/shapes.ttl",
               f"violations={shacl_viol}"),
        metric("validity.json_schema", "валідність", "Валідність записів за JSON Schema",
               values["json_schema_valid"], 1.0, ">=", "valid / all",
               "quality/tests/inventory.schema.json", f"invalid={bad}"),
        metric("accessibility.public_labeled", "доступність", "Публічні підписані сутності з provenance",
               values["accessible"], 0.95, ">=", "public+label+prov / all", "data/inventory.json"),
        metric("availability.api_smoke", "доступність", "Успішність smoke-тестів RAG API",
               values["api_smoke"], 1.0, ">=", "passed / total", "Lab11/results/api_smoke.json"),
    ]
    return {
        "version": version,
        "date": TODAY,
        "store": str(store_path.relative_to(ROOT)),
        "n_records": n,
        "raw_values": {k: v for k, v in values.items() if isinstance(v, (int, float))},
        "dimensions": {
            d: [m for m in metrics if m["dimension"] == d]
            for d in sorted({m["dimension"] for m in metrics})
        },
        "metrics": metrics,
        "passed": sum(1 for m in metrics if m["status"] == "pass"),
        "failed": sum(1 for m in metrics if m["status"] == "fail"),
        "accuracy_sample": accuracy_summary,
    }


def priorities(profile):
    return [
        {
            "rank": 1,
            "improvement": "Дедуплікація тверджень і сутностей ЛР13 та між джерелами",
            "dimension": ["унікальність", "точність"],
            "baseline": {
                "statement_duplicate_rate": profile["raw_values"]["statement_duplicate_rate"],
                "entity_duplicate_rate": profile["raw_values"]["entity_duplicate_rate"],
            },
            "expected_rag_impact": "менше повторів у контексті → вища context recall і менше "
                                   "дублювання цитат; менший шум для генератора",
            "target": "statement_duplicate_rate ≤ 0.05; entity_duplicate_rate ≤ 0.10",
        },
        {
            "rank": 2,
            "improvement": "Розв'язання суперечностей значень/режимів і збереження альтернатив",
            "dimension": ["узгодженість", "точність"],
            "baseline": {
                "functional_violations": profile["raw_values"]["functional_violations"],
                "accuracy": profile["raw_values"]["accuracy"],
            },
            "expected_rag_impact": "усуває суперечливі факти в контексті; підвищує faithfulness "
                                   "і correct abstention на конфліктних кейсах",
            "target": "≥5 конфліктів розв'язано; accuracy ≥ 0.90",
        },
        {
            "rank": 3,
            "improvement": "Повнота підписів, provenance та актуальності для всіх сутностей",
            "dimension": ["повнота", "походження", "актуальність", "доступність"],
            "baseline": {
                "label_coverage": profile["raw_values"]["label_coverage"],
                "entity_provenance": profile["raw_values"]["provenance_entities"],
                "fresh_share": profile["raw_values"]["fresh"],
            },
            "expected_rag_impact": "кожен факт має джерело й підпис → краща цитованість "
                                   "та пояснюваність відповідей RAG",
            "target": "label ≥ 0.95; provenance ≥ 0.95; fresh ≥ 0.90",
        },
    ]


def write_profile(profile, priorities_list, path):
    lines = []
    lines.append(f"# Профіль якості сховища — {profile['version']}\n")
    lines.append(f"- Дата: {profile['date']}")
    lines.append(f"- Сховище: `{profile['store']}`")
    lines.append(f"- Записів в інвентарі: {profile['n_records']}")
    lines.append(f"- Метрик: {len(profile['metrics'])}; пройдено: {profile['passed']}; "
                 f"не пройдено: {profile['failed']}\n")
    lines.append("## Дашборд метрик\n")
    lines.append("| Вимір | Метрика | Значення | Поріг | Статус |")
    lines.append("|---|---|---:|---:|---|")
    for m in profile["metrics"]:
        comp = "≥" if m["comparator"] == ">=" else "≤"
        lines.append(
            f"| {m['dimension']} | {m['name']} | {m['value']} | {comp} {m['threshold']} | "
            f"{'PASS' if m['status'] == 'pass' else 'FAIL'} |"
        )
    lines.append("\n## Точність: експертна вибірка\n")
    a = profile["accuracy_sample"]
    lines.append(f"- n = {a['n']}, правильно = {a['correct']}, accuracy = {a['accuracy']}")
    lines.append(f"- Метод: {a['method']}")
    lines.append("- Вибірка: `quality/accuracy_sample.csv` (22 факти ЛР13 + 8 фактів RDF ЛР8)")
    lines.append("\n## Три пріоритети покращення\n")
    for p in priorities_list:
        lines.append(f"{p['rank']}. **{p['improvement']}**  ")
        lines.append(f"   - Виміри: {', '.join(p['dimension'])}")
        lines.append(f"   - Очікуваний вплив на RAG: {p['expected_rag_impact']}")
        lines.append(f"   - Ціль: {p['target']}")
    lines.append("\n## Обмеження baseline\n")
    lines.append("- Точність виміряна на 30 фактах (евристична перевірка evidence + "
                 "консенсус джерел), а не повним аудитом.")
    lines.append("- RAG-метрики взяті з ЛР11 (локальна gemma4:e4b, CPU); RAGAS не "
                 "використовувався, faithfulness — proxy/рубрика.")
    lines.append("- Дедуплікація оцінюється на 100 парах (dev 50 / test 50); "
                 "довірчі інтервали широкі.")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--after", action="store_true")
    args = ap.parse_args()
    if args.after:
        rows = load_json(DATA / "inventory_after.json")
        store = ENRICHED / "store_after.ttl"
        version = AFTER_VERSION
        acc = load_json(QUALITY / "accuracy_sample_after.json")
        dedup = load_json(QUALITY / "merge_demo_after.json")
        out = AFTER_METRICS
        profile_path = AFTER_PROFILE
    else:
        rows = load_json(DATA / "inventory.json")
        store = ENRICHED / "store_baseline.ttl"
        version = BASELINE_VERSION
        acc = load_json(QUALITY / "accuracy_sample.json")
        dedup = load_json(QUALITY / "merge_demo.json")
        out = METRICS_OUT
        profile_path = PROFILE_OUT
    profile = compute(rows, store, version, acc, dedup, after=args.after)
    pr = priorities(profile)
    profile["priorities"] = pr
    write_json(out, profile)
    write_profile(profile, pr, profile_path)
    print(json.dumps({
        "version": version,
        "n_records": profile["n_records"],
        "passed": profile["passed"],
        "failed": profile["failed"],
        "raw_values": profile["raw_values"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
