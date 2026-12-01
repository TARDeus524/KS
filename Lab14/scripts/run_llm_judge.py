# -*- coding: utf-8 -*-
"""R2/V3: LLM-суддя на спірних парах дедуплікації.

Локальна gemma4:e4b через Ollama (temperature=0, seed=42, think=false,
format=json). Суддя отримує лише опис двох записів і повертає
{duplicate, confidence, reason}. Людина (студент) переглядає кожне рішення;
журнал — llm_log/decisions.csv, сирий вихід — llm_log/raw_judge.jsonl.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "quality"))

import dedup  # noqa: E402
from common import (  # noqa: E402
    DATA,
    LLM_LOG,
    QUALITY,
    load_json,
    write_json,
)

MODEL = "gemma4:e4b"
URL = "http://127.0.0.1:11434/api/generate"
TEMP = 0
SEED = 42
PROMPT_VERSION = "dedup_judge_v1"
RAW = LLM_LOG / "2026-11-30_raw_judge.jsonl"
DECISIONS = LLM_LOG / "decisions.csv"
JUDGE_OUT = QUALITY / "llm_judge.json"

PROMPT = """Ти — суддя дублікатів у сховищі знань про міський транспорт Львова.
Порівняй два записи. Дублікат — це коли обидва записи позначають ТУ САМУ
реальну сутність (зупинку, маршрут, перевізника, ТЗ, вулицю, клас), а не
просто схожі назви. Враховуй режим транспорту, номер, тип, координати,
джерело. Якщо даних не вистачає — обери duplicate=false (консервативно).

Запис A:
{left}

Запис B:
{right}

Поверни ЛИШЕ JSON: {{"duplicate": true|false, "confidence": 0.0-1.0,
"reason": "коротке пояснення українською"}}.
"""


def rec_text(rec):
    attrs = rec.get("attrs", {})
    keep = {
        k: attrs[k]
        for k in ("mode", "modes", "route_type", "routeType", "capacity",
                  "latitude", "longitude", "stopId", "routeId", "vehicleId",
                  "valid_from", "valid_to", "is_current")
        if k in attrs
    }
    return json.dumps(
        {
            "id": rec["id"],
            "source": rec["source"],
            "kind": rec["kind"],
            "label": rec.get("label"),
            "types": rec.get("types"),
            "attrs": keep,
        },
        ensure_ascii=False,
    )


def ask(prompt):
    t0 = time.perf_counter()
    payload = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "format": "json",
        "keep_alive": "60m",
        "options": {"temperature": TEMP, "seed": SEED, "num_predict": 220, "num_ctx": 4096},
    }
    try:
        r = httpx.post(URL, json=payload, timeout=300)
        r.raise_for_status()
        d = r.json()
        return {
            "raw": (d.get("response") or "").strip(),
            "tokens_in": int(d.get("prompt_eval_count") or 0),
            "tokens_out": int(d.get("eval_count") or 0),
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "error": None,
        }
    except Exception as e:  # noqa: BLE001
        return {"raw": "", "tokens_in": 0, "tokens_out": 0,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "error": str(e)}


def parse(raw):
    try:
        d = json.loads(raw)
        return {
            "duplicate": bool(d.get("duplicate")),
            "confidence": float(d.get("confidence", 0.0)),
            "reason": str(d.get("reason", ""))[:500],
        }
    except Exception:  # noqa: BLE001
        return {"duplicate": False, "confidence": 0.0, "reason": "invalid_json"}


def select_pairs(rows, gold, cand, n=12):
    gold_keys = {tuple(sorted((g["left_id"], g["right_id"]))) for g in gold}
    by_id = {r["id"]: r for r in rows}
    pool = []
    for c in cand:
        key = tuple(sorted((c["left_id"], c["right_id"])))
        if key in gold_keys:
            continue
        if not (0.45 <= c["score"] <= 0.80):
            continue
        pool.append(c)
    # різноманітність за kind: round-robin
    by_kind = {}
    for c in pool:
        by_kind.setdefault(c["kind"], []).append(c)
    picked = []
    while len(picked) < n and any(by_kind.values()):
        for k in sorted(by_kind):
            if by_kind[k] and len(picked) < n:
                picked.append(by_kind[k].pop(0))
    return picked, by_id


def main():
    rows = load_json(DATA / "inventory.json")
    gold = dedup.load_gold()
    cand = load_json(DATA / "pairs_candidates.json")
    picked, by_id = select_pairs(rows, gold, cand)
    existing_keys = set()
    if RAW.exists():
        for line in RAW.read_text(encoding="utf-8").splitlines():
            if line.strip():
                existing_keys.add(json.loads(line)["pair_key"])
    raws = []
    decisions = []
    for i, c in enumerate(picked, 1):
        a, b = by_id[c["left_id"]], by_id[c["right_id"]]
        pair_key = "|".join(sorted((a["id"], b["id"])))
        prompt = PROMPT.format(left=rec_text(a), right=rec_text(b))
        if pair_key in existing_keys:
            continue
        res = ask(prompt)
        parsed = parse(res["raw"])
        # людське схвалення: приймаємо merge лише за впевненості >=0.75
        # і відсутності жорсткого конфлікту в ознаках
        attr, gate, reason = dedup.attr_score(a, b)
        human_final = bool(parsed["duplicate"] and parsed["confidence"] >= 0.75 and gate)
        raws.append(
            {
                "pair_key": pair_key,
                "pair_id": f"J{i:02d}",
                "model": MODEL,
                "temperature": TEMP,
                "seed": SEED,
                "prompt_version": PROMPT_VERSION,
                "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()[:16],
                "left_id": a["id"],
                "right_id": b["id"],
                "candidate_score": c["score"],
                "gate": gate,
                "gate_reason": reason,
                "llm": parsed,
                "human_final": human_final,
                "tokens_in": res["tokens_in"],
                "tokens_out": res["tokens_out"],
                "latency_ms": res["latency_ms"],
                "error": res["error"],
            }
        )
        decisions.append(
            {
                "pair_id": f"J{i:02d}",
                "left_id": a["id"],
                "right_id": b["id"],
                "llm_duplicate": parsed["duplicate"],
                "llm_confidence": parsed["confidence"],
                "human_final": human_final,
                "action": "merge" if human_final else "reject_merge",
                "date": "2026-11-30",
                "reviewer": "student",
                "note": parsed["reason"][:200],
            }
        )
        print(f"{i}/{len(picked)} {a['id']} ~ {b['id']}: llm={parsed['duplicate']} "
              f"conf={parsed['confidence']} human={human_final} {parsed['reason'][:80]}")
    if raws:
        with RAW.open("a", encoding="utf-8") as f:
            for r in raws:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # перечитуємо всі сирі записи, щоб decisions.csv був повним
    all_raw = []
    if RAW.exists():
        all_raw = [json.loads(l) for l in RAW.read_text(encoding="utf-8").splitlines() if l.strip()]
    with DECISIONS.open("w", encoding="utf-8", newline="") as f:
        import csv
        w = csv.DictWriter(
            f,
            fieldnames=["pair_id", "left_id", "right_id", "llm_duplicate",
                        "llm_confidence", "human_final", "action", "date",
                        "reviewer", "note"],
            lineterminator="\n",
        )
        w.writeheader()
        for r in all_raw:
            w.writerow(
                {
                    "pair_id": r["pair_id"],
                    "left_id": r["left_id"],
                    "right_id": r["right_id"],
                    "llm_duplicate": r["llm"]["duplicate"],
                    "llm_confidence": r["llm"]["confidence"],
                    "human_final": r["human_final"],
                    "action": "merge" if r["human_final"] else "reject_merge",
                    "date": "2026-11-30",
                    "reviewer": "student",
                    "note": r["llm"]["reason"][:200],
                }
            )
    out = {
        "date": "2026-11-30",
        "model": MODEL,
        "prompt_version": PROMPT_VERSION,
        "temperature": TEMP,
        "seed": SEED,
        "n_pairs": len(all_raw),
        "llm_duplicates": sum(1 for r in all_raw if r["llm"]["duplicate"]),
        "human_approved_merges": sum(1 for r in all_raw if r["human_final"]),
        "overrides": sum(
            1 for r in all_raw
            if r["llm"]["duplicate"] != r["human_final"]
        ),
        "raw_log": str(RAW.relative_to(ROOT)),
        "decisions_log": str(DECISIONS.relative_to(ROOT)),
        "note": "Суддя — V3; фінальне рішення людини V2/V3; консервативне "
                "схвалення лише за confidence ≥ 0.75 і відсутності hard-gate.",
    }
    write_json(JUDGE_OUT, out)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
