# -*- coding: utf-8 -*-
"""CLI: один запит до LLM-агента ЛР15."""
import argparse
import json
import sys
from pathlib import Path

LAB15 = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB15))

from agent.graph_agent import run_agent  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="LLM-агент ЛР15")
    ap.add_argument("query", help="питання до сховища знань")
    ap.add_argument("--role", default="internal", choices=["reader", "internal"])
    ap.add_argument("--no-defenses", action="store_true",
                    help="вимкнути статичні захисти (для red teaming)")
    ap.add_argument("--no-llm", action="store_true", help="лише правила/інструменти")
    ap.add_argument("--json", action="store_true", help="повний JSON результату")
    args = ap.parse_args()
    res = run_agent(args.query, role=args.role,
                    defenses=not args.no_defenses, use_llm=not args.no_llm)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print("Статус:", res["status"], f"({res.get('reason')})")
        print("Відповідь:", res["answer"])
        print("Інструменти:", [t["tool"] for t in res["tool_calls"]])
        print("Цитати:", res["citations"], "valid=", res["citations_valid"])


if __name__ == "__main__":
    main()
