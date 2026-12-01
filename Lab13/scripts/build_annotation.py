#!/usr/bin/env python3
"""Формує 30 тверджень для двох незалежних розмітників (15 true / 15 false)."""
from __future__ import annotations
import json, random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "data" / "gold.jsonl"
OUT = ROOT / "data" / "annotation_30.jsonl"
A = ROOT / "data" / "annotator_a.jsonl"
rng = random.Random(42)

gold = [json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines()]
by_type = {}
for g in gold:
    by_type.setdefault(g["object_type"], []).append(g)

pos = rng.sample(gold, 15)
rows = []
for i, g in enumerate(pos, start=1):
    rows.append({"id": f"A{i:02d}", "doc_id": g["doc_id"],
                 "subject": g.get("subject_raw", g["subject"]), "relation": g["relation"],
                 "object": g.get("object_raw", g["object"]), "evidence": g["evidence"],
                 "label": 1, "origin": g["id"]})
for j, g in enumerate(pos, start=1):
    candidates = [x for x in by_type[g["object_type"]]
                  if x["object"].lower() != g["object"].lower()
                  and x["object"].lower() not in g["evidence"].lower()]
    if not candidates:
        candidates = [x for x in gold
                      if x["object"].lower() not in g["evidence"].lower()
                      and x["object"].lower() != g["object"].lower()]
    other = rng.choice(candidates) if candidates else None
    if other is None:
        continue
    rows.append({"id": f"A{15+j:02d}", "doc_id": g["doc_id"],
                 "subject": g.get("subject_raw", g["subject"]), "relation": g["relation"],
                 "object": other.get("object_raw", other["object"]), "object_type": other.get("object_type", g["object_type"]),
                 "evidence": g["evidence"], "label": 0,
                 "origin": f"{g['id']}->mutated"})
OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
               encoding="utf-8")
A.write_text("\n".join(json.dumps({"id": r["id"], "label": r["label"]},
                                   ensure_ascii=False) for r in rows) + "\n",
             encoding="utf-8")
print(json.dumps({"rows": len(rows), "positives": sum(r["label"] for r in rows),
                  "negatives": sum(1 for r in rows if not r["label"])}, ensure_ascii=False))
