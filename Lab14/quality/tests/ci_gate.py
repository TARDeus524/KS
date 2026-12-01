# -*- coding: utf-8 -*-
"""Quality gate ЛР14: SHACL + SPARQL + JSON Schema + pytest + метрики.

Локальний «CI»: будь-яке порушення → exit code 1. Звіт і тренд —
quality/ci/quality_report.{json,md}, quality/ci/trend.csv.

Приклади:
  python quality/tests/ci_gate.py --store quality/enriched/store_after.ttl \
      --inventory data/inventory_after.json --label after
  python quality/tests/ci_gate.py --store /tmp/defect.ttl --no-pytest --no-trend
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from pathlib import Path

from jsonschema import Draft202012Validator
from pyshacl import validate
from rdflib import Graph, Namespace

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "quality" / "tests"))

from common import CI, QUALITY, load_json, write_json  # noqa: E402
from sparql_invariants import INVARIANTS, PREFIXES  # noqa: E402

SH = Namespace("http://www.w3.org/ns/shacl#")
REPORT_JSON = CI / "quality_report.json"
REPORT_MD = CI / "quality_report.md"
TREND = CI / "trend.csv"


def run_shacl(store):
    data = Graph().parse(store)
    shapes = Graph().parse(QUALITY / "shapes.ttl")
    conforms, report, text = validate(
        data, shacl_graph=shapes, inference="rdfs", advanced=True
    )
    violations = []
    for v in report.subjects(None, SH.ValidationResult):
        violations.append(
            {
                "focus": str(report.value(v, SH.focusNode)),
                "message": str(report.value(v, SH.resultMessage)),
                "severity": str(report.value(v, SH.resultSeverity)),
            }
        )
    return conforms, violations


def run_sparql(store):
    g = Graph().parse(store)
    results = []
    for inv in INVARIANTS:
        try:
            rows = list(g.query(PREFIXES + inv["query"]))
            results.append(
                {
                    "id": inv["id"],
                    "description": inv["description"],
                    "violations": len(rows),
                    "ok": len(rows) == 0,
                    "sample": [str(x) for x in rows[0]] if rows else [],
                }
            )
        except Exception as e:  # noqa: BLE001
            results.append(
                {
                    "id": inv["id"],
                    "description": inv["description"],
                    "violations": -1,
                    "ok": False,
                    "error": str(e),
                }
            )
    return results


def run_json_schema(inventory):
    rows = load_json(inventory)
    schema = load_json(QUALITY / "tests" / "inventory.schema.json")
    validator = Draft202012Validator(schema)
    bad = []
    for r in rows:
        errs = list(validator.iter_errors(r))
        if errs:
            bad.append({"id": r.get("id"), "error": errs[0].message})
    return len(rows) - len(bad), len(rows), bad


def run_metrics(store, inventory):
    use_after = "after" in str(store) or "after" in str(inventory)
    path = QUALITY / "after_metrics.json" if use_after else QUALITY / "metrics.json"
    if not path.exists():
        return None
    data = load_json(path)
    failed = [m for m in data["metrics"] if m["status"] == "fail"]
    return {
        "source": str(path.relative_to(ROOT)),
        "passed": data["passed"],
        "failed": data["failed"],
        "failed_metrics": [m["id"] for m in failed],
    }


def run_dedup():
    path = QUALITY / "dedup_results.json"
    if not path.exists():
        return None
    d = load_json(path)
    test = d["test"]
    checks = {
        "precision": test["precision"] >= 0.85,
        "recall": test["recall"] >= 0.85,
        "f1": test["f1"] >= 0.85,
        "blocking_recall": d["blocking"]["blocking_recall"] >= 0.99,
    }
    return {
        "threshold": d["threshold"],
        "test": test,
        "blocking_recall": d["blocking"]["blocking_recall"],
        "checks": checks,
        "ok": all(checks.values()),
    }


def run_pytest():
    try:
        p = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", str(QUALITY / "tests" / "test_invariants.py")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=300,
        )
        return {"ok": p.returncode == 0, "returncode": p.returncode,
                "stdout": p.stdout[-4000:], "stderr": p.stderr[-2000:]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "returncode": -1, "error": str(e)}


def write_report(label, store, inventory, checks):
    failed = [c for c in checks if not c["ok"]]
    report = {
        "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "label": label,
        "store": str(store),
        "inventory": str(inventory),
        "checks_total": len(checks),
        "checks_passed": len(checks) - len(failed),
        "checks_failed": len(failed),
        "ok": not failed,
        "checks": checks,
        "tool_types": sorted({c["tool"] for c in checks}),
    }
    write_json(REPORT_JSON, report)
    lines = [
        f"# Quality gate — {label}",
        "",
        f"- Дата: {report['date']}",
        f"- Store: `{report['store']}`",
        f"- Перевірок: {report['checks_total']}; пройдено: {report['checks_passed']}; "
        f"провалено: {report['checks_failed']}",
        f"- Інструменти: {', '.join(report['tool_types'])}",
        "",
        "| Інструмент | Перевірка | Статус | Деталі |",
        "|---|---|---|---|",
    ]
    for c in checks:
        lines.append(
            f"| {c['tool']} | {c['id']} | {'PASS' if c['ok'] else 'FAIL'} | "
            f"{c.get('detail', '')} |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # тренд
    if not TREND.exists():
        with TREND.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["date", "label", "checks_total", "checks_passed",
                        "checks_failed", "shacl_violations", "sparql_violations",
                        "json_schema_invalid"])
    shacl = next((c for c in checks if c["id"] == "shacl.conformance"), {})
    sparql = [c for c in checks if c["tool"] == "sparql"]
    js = next((c for c in checks if c["id"] == "json_schema.inventory"), {})
    with TREND.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow([
            report["date"], label, report["checks_total"],
            report["checks_passed"], report["checks_failed"],
            shacl.get("violations", ""),
            sum(c.get("violations", 0) for c in sparql),
            js.get("violations", ""),
        ])
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", default=str(QUALITY / "enriched" / "store_after.ttl"))
    ap.add_argument("--inventory", default=str(ROOT / "data" / "inventory_after.json"))
    ap.add_argument("--label", default="local")
    ap.add_argument("--no-pytest", action="store_true")
    ap.add_argument("--no-trend", action="store_true")
    args = ap.parse_args()
    store = Path(args.store)
    inventory = Path(args.inventory)
    checks = []

    conforms, violations = run_shacl(store)
    checks.append(
        {
            "tool": "shacl",
            "id": "shacl.conformance",
            "ok": conforms,
            "violations": len(violations),
            "detail": f"violations={len(violations)}",
        }
    )
    for v in violations[:5]:
        checks.append(
            {
                "tool": "shacl",
                "id": "shacl.violation",
                "ok": False,
                "violations": 1,
                "detail": f"{v['focus'].split('#')[-1]}: {v['message'][:80]}",
            }
        )

    sparql = run_sparql(store)
    for r in sparql:
        checks.append(
            {
                "tool": "sparql",
                "id": r["id"],
                "ok": r["ok"],
                "violations": r["violations"],
                "detail": r["description"],
            }
        )

    valid, total, bad = run_json_schema(inventory)
    checks.append(
        {
            "tool": "json_schema",
            "id": "json_schema.inventory",
            "ok": not bad,
            "violations": len(bad),
            "detail": f"valid={valid}/{total}",
        }
    )

    metrics = run_metrics(store, inventory)
    if metrics:
        checks.append(
            {
                "tool": "metrics",
                "id": "metrics.thresholds",
                "ok": metrics["failed"] == 0,
                "violations": metrics["failed"],
                "detail": f"failed={metrics['failed']}/{metrics['passed'] + metrics['failed']}"
                          + (f" ({', '.join(metrics['failed_metrics'])})" if metrics["failed_metrics"] else ""),
            }
        )
    dedup = run_dedup()
    if dedup:
        checks.append(
            {
                "tool": "metrics",
                "id": "dedup.test_quality",
                "ok": dedup["ok"],
                "violations": sum(1 for v in dedup["checks"].values() if not v),
                "detail": f"P={dedup['test']['precision']} R={dedup['test']['recall']} "
                          f"F1={dedup['test']['f1']} blocking={dedup['blocking_recall']}",
            }
        )
    if not args.no_pytest:
        pt = run_pytest()
        checks.append(
            {
                "tool": "pytest",
                "id": "pytest.tests",
                "ok": pt["ok"],
                "violations": 0 if pt["ok"] else 1,
                "detail": f"returncode={pt['returncode']}",
            }
        )
    if args.no_trend:
        failed = [c for c in checks if not c["ok"]]
        print(json.dumps({"ok": not failed, "checks": len(checks),
                          "failed": [c["id"] for c in failed]}, ensure_ascii=False))
        return 0 if not failed else 1
    report = write_report(args.label, store, inventory, checks)
    print(json.dumps({
        "ok": report["ok"],
        "checks": report["checks_total"],
        "passed": report["checks_passed"],
        "failed": report["checks_failed"],
        "failed_ids": [c["id"] for c in checks if not c["ok"]],
    }, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
