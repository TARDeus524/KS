#!/usr/bin/env python3
"""Тюнінг порогу на dev і запуск Методу А на всіх документах."""
from __future__ import annotations
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from extract_rules import build_nlp, extract_doc

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "data" / "docs.jsonl"
GOLD = ROOT / "data" / "gold.jsonl"
OUT = ROOT / "results" / "method_a.jsonl"
TUNING = ROOT / "results" / "method_a_tuning.json"


def prf(pred, gold):
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4),
            "f1": round(f, 4), "tp": tp, "pred": len(pred), "gold": len(gold)}


def main():
    docs = [json.loads(l) for l in DOCS.read_text(encoding="utf-8").splitlines()]
    gold = [json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines()]
    gold_set = {(g["doc_id"], g["subject"], g["relation"], g["object"]) for g in gold}
    dev_set = {(g["doc_id"], g["subject"], g["relation"], g["object"])
               for g in gold if g["split"] == "dev"}
    dev_docs = {g["doc_id"] for g in gold if g["split"] == "dev"}
    nlp = build_nlp()
    candidates, tuning = [], []
    for th in range(0, 9):
        pred = set()
        for d in docs:
            if d["doc_id"] not in dev_docs:
                continue
            for r in extract_doc(d, nlp, th):
                pred.add((r["doc_id"], r["subject"], r["relation"], r["object"]))
        m = prf(pred, dev_set)
        tuning.append({"threshold": th, **m})
    best = max(tuning, key=lambda x: (x["f1"], x["precision"]))
    chosen = best["threshold"]
    rows = []
    for d in docs:
        for r in extract_doc(d, nlp, chosen):
            r["split"] = "test" if any(g["doc_id"] == d["doc_id"] and g["split"] == "test" for g in gold) else "dev"
            rows.append(r)
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    TUNING.write_text(json.dumps({"chosen_threshold": chosen, "dev_tuning": tuning},
                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"chosen": chosen, "dev_best": best, "rows": len(rows),
                      "docs": len({r['doc_id'] for r in rows})}, ensure_ascii=False, indent=2))
    print("tuning", json.dumps(tuning, ensure_ascii=False))


if __name__ == "__main__":
    main()
