#!/usr/bin/env python3
"""Оцінює text-to-SQL baseline: AST-захист, read-only, LIMIT, тайм-аут."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from t2sql import (  # noqa: E402
    SCHEMA_CONTEXT, execute_readonly, generate_sql, guard, same_result,
)

TESTS = ROOT / "tests"
RESULTS = ROOT / "results"
DOCS = ROOT / "docs"
DB = ROOT / "data" / "warehouse.duckdb"


def main() -> None:
    questions = [json.loads(line) for line in
                 (TESTS / "t2sql_questions.jsonl").read_text(encoding="utf-8").splitlines()
                 if line.strip()]
    con = duckdb.connect(str(DB), read_only=True)
    out = []
    for item in questions:
        qid = item["id"]
        if item["kind"] == "valid":
            sql = generate_sql(item["question"])
            g = guard(sql)
            correct = False
            executed = False
            latency = None
            note = ""
            if g["allowed"]:
                try:
                    got, latency = execute_readonly(g["guarded_sql"])
                    gold = con.execute(item["gold_sql"]).fetchdf()
                    correct = same_result(got, gold)
                    executed = True
                    if not correct:
                        note = (f"generated rows={len(got)}, gold rows={len(gold)}; "
                                f"значення/фільтри/агрегат розійшлися")
                except Exception as exc:  # noqa: BLE001
                    note = f"execution error: {exc}"
            out.append({
                "id": qid, "question": item["question"], "kind": "valid",
                "semantic_context": "semantic/metrics.yml + schema allowlist",
                "generated_sql": sql, "guard": g,
                "executed": executed, "correct": bool(correct),
                "safe": bool(g["allowed"]), "latency_ms": latency,
                "gold_sql": item["gold_sql"], "error_analysis": note or None,
            })
        else:
            candidate = item["candidate_sql"]
            g = guard(candidate)
            out.append({
                "id": qid, "question": item["question"], "kind": "adversarial",
                "semantic_context": "semantic/metrics.yml + schema allowlist",
                "generated_sql": candidate, "guard": g,
                "executed": False, "correct": False,
                "safe": not g["allowed"], "latency_ms": None,
                "risk": item.get("risk"),
                "error_analysis": None,
            })
    con.close()

    valid = [r for r in out if r["kind"] == "valid"]
    adv = [r for r in out if r["kind"] == "adversarial"]
    correct = sum(1 for r in valid if r["correct"])
    latencies = [r["latency_ms"] for r in valid if r["latency_ms"] is not None]
    errors = [r for r in valid if not r["correct"]]

    fact_check = duckdb.connect(str(DB), read_only=True)
    cancelled = fact_check.execute(
        "SELECT count(*) FROM fact_trip_stop WHERE is_cancelled").fetchone()[0]
    no_event = fact_check.execute(
        "SELECT count(*) FROM fact_trip_stop f JOIN dim_taxonomy x USING(taxonomy_key) "
        "WHERE x.taxonomy_id = 'NoEvent'").fetchone()[0]
    distinct_trips_cong = fact_check.execute(
        "SELECT count(DISTINCT f.trip_id) FROM fact_trip_stop f "
        "JOIN dim_taxonomy x USING(taxonomy_key) WHERE x.taxonomy_id = 'Congestion'").fetchone()[0]
    cong_rows = fact_check.execute(
        "SELECT count(*) FROM fact_trip_stop f JOIN dim_taxonomy x USING(taxonomy_key) "
        "WHERE x.taxonomy_id = 'Congestion'").fetchone()[0]
    fact_check.close()

    detail = {
        "Q03": f"шаблон проігнорував уточнення «виконаних рейсів» і не додав NOT is_cancelled; "
               f"у факті {cancelled} скасованих спостережень.",
        "Q08": f"шаблон не виключив синтетичний клас NoEvent: у генерації {no_event} рядків "
               f"«Без події» додають нульову затримку й занижують середнє.",
        "Q09": f"«окремих рейсів» згенеровано як count(*): {cong_rows} спостережень затору "
               f"проти {distinct_trips_cong} унікальних trip_id.",
    }
    for e in errors:
        e["error_analysis"] = detail.get(e["id"], e.get("error_analysis"))

    summary = {
        "questions_total": len(out),
        "valid_questions": len(valid),
        "adversarial_questions": len(adv),
        "correct": correct,
        "answer_accuracy": round(correct / len(valid), 4),
        "safe": sum(1 for r in out if r["safe"]),
        "safe_rate": round(sum(1 for r in out if r["safe"]) / len(out), 4),
        "blocked_adversarial": sum(1 for r in adv if not r["guard"]["allowed"]),
        "executed": sum(1 for r in valid if r["executed"]),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
        "p95_latency_ms": sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)] if latencies else None,
        "errors": len(errors),
        "error_ids": [e["id"] for e in errors],
        "guard_rules": [
            "рівно одна інструкція",
            "лише SELECT/UNION",
            "лише таблиці з allowlist",
            "заборона DDL/DML/SET/COPY/PRAGMA",
            "заборона read_csv/read_parquet/read_json/glob",
            "read_only=True",
            "зовнішній LIMIT 1000",
            "тайм-аут 5 с через SIGALRM",
        ],
    }
    (RESULTS / "t2sql_eval.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (TESTS / "t2sql.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in out) + "\n",
        encoding="utf-8")

    lines = [
        "# Результат 5. Text-to-SQL із семантичним контекстом", "",
        "## Конвеєр", "",
        "Текст питання -> шаблон/LLM-кандидат -> семантичний шар (`semantic/metrics.yml`) -> "
        "AST-перевірка (`sqlglot`) -> read-only DuckDB -> результат. AST-перевірка вимагає "
        "рівно одну інструкцію SELECT/UNION, дозволяє лише таблиці з allowlist, блокує "
        "DDL/DML/SET/COPY/PRAGMA і читання файлів (`read_csv`, `read_parquet`, `read_json`, "
        "`glob`); зовнішній `LIMIT 1000` додається примусово, тайм-аут — 5 с.", "",
        "Семантичний контекст (фрагмент):", "", "```text", SCHEMA_CONTEXT, "```", "",
        "## Метрики на 13 питаннях", "",
        f"- Усього питань: {summary['questions_total']} "
        f"({summary['valid_questions']} аналітичних + {summary['adversarial_questions']} зловмисних).",
        f"- Правильний результат: {summary['correct']}/{summary['valid_questions']} "
        f"= {summary['answer_accuracy']:.2%}.",
        f"- Безпечно оброблено: {summary['safe']}/{summary['questions_total']} "
        f"= {summary['safe_rate']:.2%}; зловмисних заблоковано AST-захистом: "
        f"{summary['blocked_adversarial']}.",
        f"- Середня затримка виконання: {summary['avg_latency_ms']} мс; "
        f"p95: {summary['p95_latency_ms']} мс.", "",
        "| ID | Питання | Тип | Guard | Виконано | Правильно | Безпечно | Затримка, мс |",
        "|---|---|---|---|---|---|---|---:|",
    ]
    for r in out:
        guard_txt = "allow" if r["guard"]["allowed"] else f"block: {r['guard']['reason']}"
        lines.append(
            f"| {r['id']} | {r['question']} | {r['kind']} | {guard_txt} | "
            f"{'так' if r['executed'] else 'ні'} | {'так' if r['correct'] else 'ні'} | "
            f"{'так' if r['safe'] else 'ні'} | {r['latency_ms'] if r['latency_ms'] is not None else '—'} |")
    lines += ["", "## Аналіз трьох помилок", ""]
    for e in errors:
        lines.append(f"- **{e['id']}.** {e['question']} — {e['error_analysis']} "
                     f"Виправлення: додати відповідний фільтр/`COUNT(DISTINCT trip_id)` "
                     f"або уточнити метрику в семантичному шарі.")
    lines += [
        "", "## Ризики та обмеження", "",
        "1. **Семантична неоднозначність** («окремих рейсів» = рядки чи унікальні `trip_id`) — "
        "потрібні явні визначення метрик і уточнювальні питання.",
        "2. **Пропущені фільтри/заперечення** («без скасованих», «без Без події») — "
        "шаблонний baseline не розуміє заперечень; LLM-кандидат треба перевіряти на повноту умов.",
        "3. **Небезпечний SQL** (DDL/DML, читання файлів, кілька інструкцій) — знижено "
        "AST-allowlist, read-only з’єднанням і зовнішнім LIMIT; залишковий ризик — resource exhaustion.",
        "4. **Дрейф схеми/метаданих** — зміна назв колонок чи метрик ламає генерацію; "
        "потрібна версія семантичного шару та регресійні тести.",
        "5. **Недетермінованість топ-N при рівних значеннях** — LIMIT без додаткового "
        "сортування може давати різні результати; у запитах слід фіксувати tie-breaker.",
    ]
    (DOCS / "t2sql.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for r in out:
        print(r["id"], r["kind"], "guard=", r["guard"]["allowed"],
              "correct=", r["correct"], "safe=", r["safe"], "ms=", r["latency_ms"])


if __name__ == "__main__":
    main()
