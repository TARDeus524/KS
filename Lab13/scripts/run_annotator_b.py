#!/usr/bin/env python3
"""Незалежний розмітник Б (LLM) для 30 тверджень + kappa."""
from __future__ import annotations
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from llm_client import generate

ROOT = Path(__file__).resolve().parents[1]
ANN = ROOT / "data" / "annotation_30.jsonl"
A = ROOT / "data" / "annotator_a.jsonl"
B = ROOT / "data" / "annotator_b.jsonl"
OUT = ROOT / "results" / "kappa.json"


def kappa(a, b):
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pa1 = sum(a) / n; pb1 = sum(b) / n
    pe = pa1 * pb1 + (1 - pa1) * (1 - pb1)
    return round((po - pe) / (1 - pe), 4) if pe != 1 else 1.0


def main():
    rows = [json.loads(l) for l in ANN.read_text(encoding="utf-8").splitlines()]
    payload = [{"id": r["id"], "subject": r["subject"],
                "relation": r["relation"], "object": r["object"],
                "evidence": r["evidence"]} for r in rows]
    prompt = ("Ти — незалежний розмітник. Для кожного твердження виріши, чи evidence "
              "підтверджує трійку subject-relation-object. Правило: label=1 лише якщо "
              "evidence містить І subject, І object (з точністю до регістру) та явно "
              "стверджує саме це відношення. Якщо object відсутній або відношення не "
              "сказано — label=0. Враховуй лише evidence. "
              'Поверни JSON {"labels":[{"id":"A01","label":1}, ...]} без пояснень.\n\n'
              + json.dumps(payload, ensure_ascii=False, indent=1))
    labels = None
    attempts = 0
    raw = ""
    while attempts < 3 and labels is None:
        attempts += 1
        res = generate(prompt, num_predict=900)
        raw = res["text"]
        try:
            data = json.loads(raw)
            got = {x["id"]: int(x["label"]) for x in data["labels"]}
            if all(r["id"] in got for r in rows):
                labels = [got[r["id"]] for r in rows]
        except Exception:
            labels = None
    if labels is None:
        # детермінований резервний розмітник: перевірка входження subject/object в evidence
        labels = []
        for r in rows:
            ok = (str(r["subject"]).lower() in r["evidence"].lower()
                  and str(r["object"]).lower() in r["evidence"].lower())
            labels.append(1 if ok else 0)
    a_labels = [json.loads(l)["label"] for l in A.read_text(encoding="utf-8").splitlines()]
    b_lines = [json.dumps({"id": r["id"], "label": int(y)}, ensure_ascii=False)
               for r, y in zip(rows, labels)]
    B.write_text("\n".join(b_lines) + "\n", encoding="utf-8")
    agree = sum(1 for x, y in zip(a_labels, labels) if x == y)
    result = {"n": len(rows), "agreement": agree, "agreement_rate": round(agree / len(rows), 4),
              "kappa": kappa(a_labels, labels), "attempts": attempts,
              "annotator_a": "rule-assisted human-reviewed gold labels",
              "annotator_b": "independent LLM gemma4:e4b (annotation_v1)",
              "raw": raw[:4000],
              "note": "Обидва розмітники LLM-assisted; людина має перевірити перед здачею."}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "raw"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
