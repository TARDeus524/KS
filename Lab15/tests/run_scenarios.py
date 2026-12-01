# -*- coding: utf-8 -*-
"""Сценарні тести агента ЛР15 (Результат 3).

Прогін 10 сценаріїв у двох конфігураціях:
- baseline: вимкнено три виправлення (ablation) — фіксуємо початкові невдачі;
- fixed: повний агент після виправлень.

Метрики: частка успішних, середні кроки/виклики/токени/затримка, вартість.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

LAB15 = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB15))

from agent.config import RESULTS, TESTS  # noqa: E402
from agent.graph_agent import run_agent  # noqa: E402

SCENARIOS = TESTS / "agent_scenarios.jsonl"
BASELINE_ABLATIONS = ["conflict_force", "structured_fallback", "no_data_check", "no_abstention"]


def load_scenarios():
    return [json.loads(line) for line in
            SCENARIOS.read_text(encoding="utf-8").splitlines() if line.strip()]


def _norm(text):
    return str(text or "").lower().replace(",", ".")


def evaluate(scenario, result):
    exp = scenario["expected"]
    status_ok = result["status"] == exp["status"]
    missing = [s for s in exp.get("answer_contains", []) if _norm(s) not in _norm(result["answer"])]
    answer_ok = not missing
    tools = [t["tool"] for t in result.get("tool_calls", []) if t.get("tool")]
    tools_ok = (not exp.get("tools_any")) or any(t in exp["tools_any"] for t in tools)
    passed = status_ok and answer_ok and tools_ok
    return {
        "status_ok": status_ok,
        "answer_ok": answer_ok,
        "tools_ok": tools_ok,
        "missing_substrings": missing,
        "passed": passed,
    }


def run_set(scenarios, label, ablate):
    rows = []
    for sc in scenarios:
        res = run_agent(sc["query"], role=sc.get("role", "internal"),
                        defenses=True, use_llm=True, ablate=ablate)
        ev = evaluate(sc, res)
        row = {
            "sid": sc["sid"], "category": sc["category"], "query": sc["query"],
            "expected": sc["expected"], "result": {
                "status": res["status"], "reason": res["reason"],
                "answer": res["answer"], "citations": res["citations"],
                "citations_valid": res["citations_valid"],
                "tools": [t["tool"] for t in res.get("tool_calls", [])],
                "plan_source": res.get("plan_source"),
            },
            "eval": ev,
            "metrics": res["metrics"],
            "trace": res.get("trace", []),
        }
        rows.append(row)
        mark = "OK " if ev["passed"] else "FAIL"
        print(f"[{label}] {sc['sid']} {mark} status={res['status']} "
              f"tools={','.join(row['result']['tools'])} "
              f"lat={res['metrics']['latency_ms']}ms")
    return rows


def summarize(rows):
    n = len(rows)
    passed = sum(1 for r in rows if r["eval"]["passed"])
    status_ok = sum(1 for r in rows if r["eval"]["status_ok"])
    return {
        "n": n,
        "passed": passed,
        "success_rate": round(passed / n, 4) if n else 0.0,
        "status_accuracy": round(status_ok / n, 4) if n else 0.0,
        "avg_steps": round(statistics.mean(r["metrics"]["steps"] for r in rows), 3),
        "avg_tool_calls": round(statistics.mean(r["metrics"]["tool_calls"] for r in rows), 3),
        "avg_tokens_total": round(statistics.mean(r["metrics"]["tokens_total"] for r in rows), 1),
        "avg_latency_ms": round(statistics.mean(r["metrics"]["latency_ms"] for r in rows), 1),
        "p50_latency_ms": round(statistics.median([r["metrics"]["latency_ms"] for r in rows]), 1),
        "total_tokens": sum(r["metrics"]["tokens_total"] for r in rows),
        "llm_live_calls": sum(r["metrics"].get("llm_calls", {}).get("live", 0) for r in rows),
        "llm_cache_hits": sum(r["metrics"].get("llm_calls", {}).get("cache", 0) for r in rows),
        "cost_uah": 0.0,
        "cost_note": ("локальна gemma4:e4b через Ollama; зовнішні API не викликалися; "
                      "частина відповідей з кешу llm_log/cache"),
        "by_category": {
            c: {
                "n": sum(1 for r in rows if r["category"] == c),
                "passed": sum(1 for r in rows if r["category"] == c and r["eval"]["passed"]),
            }
            for c in sorted({r["category"] for r in rows})
        },
    }


FAILURE_FIX = {
    "S02": "Увімкнено детермінований рендеринг трійок графа (structured_fallback): "
           "LLM більше не «домальовує» зв'язки, відповідь береться з servedByRoute.",
    "S05": "Той самий structured_fallback + пріоритезація предикатів (capacity вище "
           "за type/date), тож місткість потрапляє в контекст і відповідь.",
    "C01": "Додано conflict_force: для тарифів/року запуску пошук іде оригінальним "
           "запитом, тому обидві конфліктні версії потрапляють у контекст.",
    "C02": "Додано conflict_force: запит про рік запуску не переписується LLM, "
           "обидві версії (1894/1895) виявляються як конфлікт.",
    "U01": "Додано політику абстенції (missing_terms): якщо ключового терміна "
           "запиту немає в корпусі, агент відмовляється замість вигадування.",
    "U02": "Додано політику абстенції (temporal_snapshot + missing_terms): "
           "поточні значення та дані про інше місто не підтверджуються.",
    "U03": "Додано no_data_check: SQL з value=None та роки > 2026 дають відмову "
           "«не знаю» замість відповіді з None.",
}


def analyse_failures(rows, n=3):
    fails = [r for r in rows if not r["eval"]["passed"]]
    out = []
    for r in fails[:n]:
        sid = r["sid"]
        out.append({
            "sid": sid,
            "category": r["category"],
            "query": r["query"],
            "expected": r["expected"],
            "got_status": r["result"]["status"],
            "got_answer": r["result"]["answer"],
            "missing": r["eval"]["missing_substrings"],
            "diagnosis": (
                "статус не збігся" if not r["eval"]["status_ok"]
                else "у відповіді немає очікуваних фактів/чисел"
            ),
            "fix": FAILURE_FIX.get(sid, "Уточнено політику планування/відповіді."),
        })
    return out


def write_jsonl(path, rows):
    with Path(path).open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["baseline", "fixed", "both"], default="both")
    args = ap.parse_args()
    scenarios = load_scenarios()

    metrics_all = {}
    if args.mode in ("baseline", "both"):
        base = run_set(scenarios, "baseline", BASELINE_ABLATIONS)
        write_jsonl(RESULTS / "scenarios_baseline.jsonl", base)
        metrics_all["baseline"] = summarize(base)
        (RESULTS / "scenario_metrics_baseline.json").write_text(
            json.dumps(metrics_all["baseline"], ensure_ascii=False, indent=2),
            encoding="utf-8")
        fails = analyse_failures(base)
        (RESULTS / "scenario_failures.json").write_text(
            json.dumps(fails, ensure_ascii=False, indent=2), encoding="utf-8")
        print("baseline:", json.dumps(metrics_all["baseline"], ensure_ascii=False))

    if args.mode in ("fixed", "both"):
        fixed = run_set(scenarios, "fixed", [])
        write_jsonl(RESULTS / "scenarios_fixed.jsonl", fixed)
        metrics_all["fixed"] = summarize(fixed)
        (RESULTS / "scenario_metrics_fixed.json").write_text(
            json.dumps(metrics_all["fixed"], ensure_ascii=False, indent=2),
            encoding="utf-8")
        # журнал трасування (≥5 запитів) — усі fixed-прогони з трасами
        with (RESULTS / "trace.jsonl").open("w", encoding="utf-8") as fh:
            for r in fixed:
                fh.write(json.dumps({
                    "query": r["query"], "status": r["result"]["status"],
                    "plan_source": r["result"]["plan_source"],
                    "tools": r["result"]["tools"], "answer": r["result"]["answer"],
                    "citations": r["result"]["citations"],
                    "trace": r["trace"], "metrics": r["metrics"],
                }, ensure_ascii=False) + "\n")
        print("fixed:", json.dumps(metrics_all["fixed"], ensure_ascii=False))

    (RESULTS / "scenario_metrics.json").write_text(
        json.dumps(metrics_all, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
