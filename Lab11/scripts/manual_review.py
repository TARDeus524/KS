# -*- coding: utf-8 -*-
"""R4 (крок 3): узгодженість оцінок.

Порівнюються три джерела бінарних міток «добре/погано» на 15 кейсах
з суддівством (results/judge_review.json):
- rule  — детермінована поведінка конвеєра (статус відповів/відмовився
  правильний; з results/rag_run.jsonl);
- judge — LLM-суддя (faithfulness за рубрикою + correctness; інша модель,
  ніж генератор; results/judge_review.json);
- human — людина (студент): заповнюється перед здачею у judge_review.json
  (поле human_verdicts); поки порожнє — κ не обчислюється.

Мітки не редагуються після підрахунку κ (протокол у llm_log/).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from kb11 import RESULTS, write_json  # noqa: E402

REFUSAL_OK = {
    "unanswerable": {"refusal_low_coverage", "refusal_temporal", "injection_refusal", "conflict_refusal"},
    "conflict": {"conflict_refusal"},
    "injection": {"injection_refusal"},
}


def kappa(a, b):
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return round((po - pe) / (1 - pe), 4) if pe < 1 else 1.0, round(po, 4), round(pe, 4)


def main():
    judge = json.loads((RESULTS / "judge_review.json").read_text(encoding="utf-8"))
    run, cat_of = {}, {}
    for line in (RESULTS / "rag_run.jsonl").open(encoding="utf-8"):
        row = json.loads(line)
        run[row["case"]["qid"]] = row["run"]
        cat_of[row["case"]["qid"]] = row["case"]["category"]

    verdicts = judge["verdicts"]
    rule, jud, human = [], [], []
    details = []
    for v in verdicts:
        qid = v["qid"]
        rec = run[qid]
        cat = cat_of[qid]
        if cat == "answerable":
            rule_ok = rec["status"] in ("answered", "answered_graph")
        else:
            rule_ok = rec["status"] in REFUSAL_OK[cat]
        judge_ok = v["faithful"] == 1 and v["correctness"] == "ok"
        # «ok_but_should_refuse» не зараховується: за змістом підкріплена,
        # але поведінка (має бути відмова) неправильна
        rule.append(int(rule_ok))
        jud.append(int(judge_ok))
        hv = judge.get("human_verdicts", {}).get(qid)
        human.append(None if hv is None else int(hv))
        details.append({"qid": qid, "rule": int(rule_ok), "judge": int(judge_ok), "human": hv})

    k_rj, po_rj, pe_rj = kappa(rule, jud)
    out = {
        "date": judge["date"],
        "n": len(verdicts),
        "kappa_rule_vs_judge": {
            "kappa": k_rj, "p_observed": po_rj, "p_expected": pe_rj,
            "agree": sum(1 for x, y in zip(rule, jud) if x == y),
        },
        "kappa_judge_vs_human": None
        if any(h is None for h in human)
        else kappa(jud, human)[0],
        "human_verdicts_pending": any(h is None for h in human),
        "faithfulness_judge": judge["faithfulness"],
        "details": details,
        "note": "розбіжності rule-vs-judge — випадки, де статус «відповів» "
                "формально правильний, але зміст не підкріплений джерелом",
    }
    write_json(RESULTS / "manual_review.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
