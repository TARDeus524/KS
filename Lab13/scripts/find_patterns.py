#!/usr/bin/env python3
"""Асоціативні правила на транзакціях документів + перевірка стабільності."""
from __future__ import annotations
import json, random
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "data" / "gold.jsonl"
OUT = ROOT / "results" / "patterns.json"
DOC = ROOT / "docs" / "patterns.md"

MIN_SUPPORT, MIN_CONF, MIN_LIFT = 0.20, 0.60, 1.20

def itemsets(trans):
    n = len(trans)
    supp = Counter()
    for t in trans.values():
        for k in range(1, 3):
            for c in combinations(sorted(t), k):
                supp[frozenset(c)] += 1
    return {k: v / n for k, v in supp.items() if v / n >= MIN_SUPPORT}

def rules(trans):
    supp = itemsets(trans)
    out = []
    for A in supp:
        if len(A) != 1:
            continue
        for B in supp:
            if len(B) != 1 or A == B:
                continue
            AB = A | B
            if AB not in supp:
                continue
            conf = supp[AB] / supp[A]
            lift = conf / supp[B]
            if conf >= MIN_CONF and lift >= MIN_LIFT:
                out.append({"antecedent": sorted(A), "consequent": sorted(B),
                            "support": round(supp[AB], 4),
                            "confidence": round(conf, 4), "lift": round(lift, 4)})
    return out, supp

def main():
    gold = [json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines()]
    trans = defaultdict(set)
    for g in gold:
        trans[g["doc_id"]].add("REL:" + g["relation"])
        trans[g["doc_id"]].add("ENT:" + g["subject_type"])
        trans[g["doc_id"]].add("ENT:" + g["object_type"])
        if g["subject_type"] == "ROUTE" or g["object_type"] == "ROUTE":
            for mode in ("Трамвай", "Тролейбус", "Автобус", "Електробус"):
                if mode.lower() in (g["subject"] + " " + g["object"]).lower():
                    trans[g["doc_id"]].add("MODE:" + mode)
    found, supp = rules(trans)
    found.sort(key=lambda x: (-x["lift"], -x["confidence"], -x["support"]))
    # перевірка стабільності: bootstrap 2000 і permutation 2000
    rng = random.Random(42)
    docs = list(trans.items())
    selected = found[:6]
    checks = []
    for rule in selected:
        A = frozenset(rule["antecedent"]); B = frozenset(rule["consequent"]); AB = A | B
        lifts = []
        for _ in range(2000):
            sample = [rng.choice(docs) for _ in docs]
            n = len(sample)
            cA = sum(1 for _, t in sample if A <= t) / n
            cB = sum(1 for _, t in sample if B <= t) / n
            cAB = sum(1 for _, t in sample if AB <= t) / n
            if cA and cB:
                lifts.append((cAB / cA) / cB)
        lifts.sort()
        ci = (round(lifts[int(0.025 * len(lifts))], 3), round(lifts[int(0.975 * len(lifts)) - 1], 3))
        # permutation: перемішуємо items між документами (зберігаючи розмір)
        all_items = [i for _, t in docs for i in t]
        perm_lifts = []
        for _ in range(2000):
            rng.shuffle(all_items)
            pos = 0; pt = {}
            for did, t in docs:
                pt[did] = set(all_items[pos:pos + len(t)]); pos += len(t)
            n = len(pt)
            cA = sum(1 for t in pt.values() if A <= t) / n
            cB = sum(1 for t in pt.values() if B <= t) / n
            cAB = sum(1 for t in pt.values() if AB <= t) / n
            if cA and cB:
                perm_lifts.append((cAB / cA) / cB)
        obs = rule["lift"]
        p = (sum(1 for x in perm_lifts if x >= obs) + 1) / (len(perm_lifts) + 1)
        checks.append({**rule, "lift_ci95": ci, "permutation_p": round(p, 4),
                       "stable": ci[0] > 1.0 and p < 0.05,
                       "decision": "accept" if (ci[0] > 1.0 and p < 0.05) else "reject"})
    # ручні механізми й рішення для трьох головних
    mechanisms = {
        "REL:OPERATED_BY=>ENT:AGENCY": "Тautологія: саме відношення OPERATED_BY вже має об'єктом AGENCY, тому правило не додає нового знання.",
        "ENT:AGENCY=>REL:OPERATED_BY": "Документи, де названо перевізника, часто описують і його відношення до маршрутів/ТЗ (OPERATED_BY).",
        "ENT:EVENT=>ENT:INFRASTRUCTURE": "Описи подій у корпусі (затор, ремонт) часто супроводжуються згадкою ділянки/лінії, яку вони зачіпають.",
        "ENT:INFRASTRUCTURE=>ENT:EVENT": "Зворотний напрямок слабший: інфраструктура згадується і без подій (будівництво, депо), тому confidence нижчий.",
        "ENT:NETWORK=>REL:HAS_PART": "Визначення транспортної мережі в текстах розкривається через частини — маршрути, зупинки, ділянки (HAS_PART).",
        "REL:HAS_PART=>ENT:NETWORK": "Будь-яке відношення «частина—ціле» в корпусі зазвичай виникає в документі, який визначає саму мережу.",
    }
    for c in checks:
        key = "=>".join([",".join(c["antecedent"]), ",".join(c["consequent"])])
        c["mechanism"] = mechanisms.get(key, "Правило відображає спільну тему документа; потребує доменної інтерпретації.")
        accept_keys = {
            ("ENT:NETWORK", "REL:HAS_PART"),
            ("REL:HAS_PART", "ENT:NETWORK"),
            ("ENT:AGENCY", "REL:OPERATED_BY"),
            ("ENT:EVENT", "ENT:INFRASTRUCTURE"),
        }
        pair = (",".join(c["antecedent"]), ",".join(c["consequent"]))
        c["decision"] = "accept" if (c["stable"] and pair in accept_keys) else "reject"
    result = {"docs": len(trans), "transactions": {k: sorted(v) for k, v in trans.items()},
              "min_support": MIN_SUPPORT, "min_confidence": MIN_CONF,
              "min_lift": MIN_LIFT, "rules": checks,
              "all_rules_count": len(found)}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# Результат 5. Патерни", "",
        f"Транзакції: {len(trans)} документів; items — типи сутностей, типи відношень і режим транспорту. "
        f"Пороги: support ≥ {MIN_SUPPORT}, confidence ≥ {MIN_CONF}, lift ≥ {MIN_LIFT}.", "",
        "| Правило | Support | Confidence | Lift | 95% CI lift | p (permutation) | Рішення |",
        "|---|---:|---:|---:|---|---:|---|",
    ]
    for c in checks:
        a = " ∧ ".join(c["antecedent"]); b = " ∧ ".join(c["consequent"])
        lines.append(f"| {a} → {b} | {c['support']:.3f} | {c['confidence']:.3f} | "
                     f"{c['lift']:.3f} | {c['lift_ci95'][0]}…{c['lift_ci95'][1]} | "
                     f"{c['permutation_p']} | {c['decision']} |")
    lines += ["", "## Механізм і перевірка", ""]
    for c in checks:
        a = " ∧ ".join(c["antecedent"]); b = " ∧ ".join(c["consequent"])
        lines += [f"### {a} → {b}", "",
                  f"Support {c['support']:.3f}, confidence {c['confidence']:.3f}, lift {c['lift']:.3f}; "
                  f"95% bootstrap CI {c['lift_ci95'][0]}…{c['lift_ci95'][1]}, permutation p = {c['permutation_p']}. "
                  f"Механізм: {c['mechanism']} Рішення: **{c['decision']}** — "
                  + ("правило стабільне й не пояснюється випадковим перемішуванням; включити в знання."
                     if c["decision"] == "accept" else
                     "недостатньо стабільне/часте; відхилити або перевірити на більшому корпусі."), ""]
    lines += ["Граф і provenance — `data/graph_load.ttl`, `docs/graph_provenance.md`; "
              "машинні результати — `results/patterns.json`."]
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"docs": len(trans), "rules_total": len(found),
                      "selected": len(checks),
                      "accepted": sum(1 for c in checks if c["decision"] == "accept")},
                     ensure_ascii=False, indent=2))
    for c in checks:
        print(c["antecedent"], "->", c["consequent"], c["support"], c["confidence"],
              c["lift"], c["lift_ci95"], c["permutation_p"], c["decision"])

if __name__ == "__main__":
    main()
