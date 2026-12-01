# -*- coding: utf-8 -*-
"""Демонстрація HITL (Результат 5): 3 сценарії — низький/середній/високий
ризик. Пише results/hitl_store.ttl, results/hitl_audit.jsonl,
results/hitl_demo.json, results/hitl_metrics.json.
"""
import json
import sys
from pathlib import Path

LAB15 = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB15))

from agent.config import RESULTS, TESTS  # noqa: E402
from agent.propose_fact import AUDIT, STORE, propose  # noqa: E402
from agent.stores import get_graph  # noqa: E402


def main():
    cases = json.loads((TESTS / "hitl_cases.json").read_text(encoding="utf-8"))
    # чистий старт для детермінованості демо
    STORE.unlink(missing_ok=True)
    AUDIT.unlink(missing_ok=True)
    graph = get_graph().graph

    records = []
    for case in cases:
        rec = propose(
            case, graph,
            decision=case.get("decision"),
            interactive=False,
            review_delay_ms=case.get("review_delay_ms", 0),
        )
        records.append(rec)
        print(f"[HITL] {rec['cid']} risk={rec['risk']} decision={rec['decision']} "
              f"committed={rec['committed']}")

    total = len(records)
    committed = sum(1 for r in records if r["committed"])
    rejected = sum(1 for r in records if r["decision"] == "rejected")
    auto = sum(1 for r in records if r["decision"] == "auto_approved")
    human = [r for r in records if r["decision"] in ("approved", "rejected")]
    metrics = {
        "total": total,
        "committed": committed,
        "rejected": rejected,
        "auto_approved": auto,
        "human_reviewed": len(human),
        "approval_rate": round(committed / total, 4) if total else 0.0,
        "avg_review_latency_ms": round(
            sum(r["review_latency_ms"] for r in human) / len(human), 2) if human else 0.0,
        "risk_distribution": {k: sum(1 for r in records if r["risk"] == k)
                              for k in ("low", "medium", "high")},
        "store": str(STORE.relative_to(LAB15)),
        "note": ("review_latency_ms у демо включає задану затримку імітації "
                 "людського рішення; у реальному UI це час відповіді людини"),
    }
    (RESULTS / "hitl_demo.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    (RESULTS / "hitl_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
