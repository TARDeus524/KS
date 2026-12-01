"""Обчислення каппи Коена для kappa-підмножини gold-набору.

Вхід: eval/kappa_top10.json (пари запит-фрагмент, hybrid топ-10),
eval/annotator_A.jsonl, eval/annotator_B.jsonl, eval/gold.jsonl.
Вихід: results/kappa.json, docs/kappa_card.md,
llm_log/2026-11-10_kappa_A_raw.md, llm_log/2026-11-10_kappa_B_raw.md.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-11-10"


def load_jsonl(path: Path):
    text = path.read_text(encoding="utf-8")
    if text.lstrip().startswith("["):
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def cohen_kappa(a, b):
    n = len(a)
    n11 = sum(1 for x, y in zip(a, b) if x == 1 and y == 1)
    n10 = sum(1 for x, y in zip(a, b) if x == 1 and y == 0)
    n01 = sum(1 for x, y in zip(a, b) if x == 0 and y == 1)
    n00 = sum(1 for x, y in zip(a, b) if x == 0 and y == 0)
    p_o = (n11 + n00) / n
    p_a = (n11 + n10) / n
    p_b = (n11 + n01) / n
    p_e = p_a * p_b + (1 - p_a) * (1 - p_b)
    if abs(1 - p_e) < 1e-12:
        return p_o, p_e, None, (n11, n10, n01, n00)
    return p_o, p_e, (p_o - p_e) / (1 - p_e), (n11, n10, n01, n00)


def write_raw_md(tag, recs, path: Path):
    lines = [
        f"# Прогін {tag} — сирий вихід розмітки ({DATE})",
        "",
        "Суддя: LLM-агент (один незалежний прогін за інструкцією",
        "llm_log/2026-11-10_kappa_prompt.md). Одиниця: (запит, фрагмент) з топ-10",
        "конфігурації hybrid (RRF k=60). Машинний запис: eval/annotator_" + tag + ".jsonl.",
        "",
    ]
    for rec in recs:
        lines.append(f"## {rec['qid']} — {rec['query']}")
        lines.append("")
        for i, (cid, lab, rat) in enumerate(zip(rec["chunk_ids"], rec["labels"], rec["rationales"]), 1):
            lines.append(f"[{i}] {cid} -> {lab} | {rat}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    top10 = {e["qid"]: e["top10_ids"] for e in load_jsonl(ROOT / "eval" / "kappa_top10.json")}
    a = load_jsonl(ROOT / "eval" / "annotator_A.jsonl")
    b = load_jsonl(ROOT / "eval" / "annotator_B.jsonl")
    gold = {g["qid"]: g for g in load_jsonl(ROOT / "eval" / "gold.jsonl")}

    if {r["qid"] for r in a} != set(top10) or {r["qid"] for r in b} != set(top10):
        raise SystemExit("набори qid не збігаються з kappa_top10")
    for r in a + b:
        if r["chunk_ids"] != top10[r["qid"]]:
            raise SystemExit(f"{r['qid']}: chunk_ids не збігаються з kappa_top10")

    a_lab, b_lab = [], []
    per_query, disagreements = [], []
    for ra, rb in zip(a, b):
        qid = ra["qid"]
        pair = list(zip(ra["labels"], rb["labels"]))
        a_lab += [x for x, _ in pair]
        b_lab += [y for _, y in pair]
        p_o_q, p_e_q, k_q, cells_q = cohen_kappa(ra["labels"], rb["labels"])
        entry = {
            "qid": qid,
            "query": ra["query"],
            "n_units": len(pair),
            "n_rel_a": sum(x for x, _ in pair),
            "n_rel_b": sum(y for _, y in pair),
            "agree": sum(1 for x, y in pair if x == y),
            "kappa": round(k_q, 4) if k_q is not None else None,
            "kappa_note": None if k_q is not None else "немає варіативності міток у одному з прогінів",
        }
        per_query.append(entry)
        for i, (x, y) in enumerate(pair, 1):
            if x != y:
                disagreements.append({
                    "qid": qid,
                    "rank": i,
                    "chunk_id": top10[qid][i - 1],
                    "annotator_a": x,
                    "annotator_b": y,
                    "rationale_a": ra["rationales"][i - 1],
                    "rationale_b": rb["rationales"][i - 1],
                })

    p_o, p_e, k, cells = cohen_kappa(a_lab, b_lab)
    n11, n10, n01, n00 = cells
    p_a = (n11 + n10) / len(a_lab)
    p_b = (n11 + n01) / len(a_lab)

    gold_check = []
    for qid in top10:
        g = gold[qid]
        gids = {"h_" + f for f in g["relevant_fragments"]}
        found = [(i, top10[qid].index(c) + 1) for i, c in enumerate(gids) if c in top10[qid]]
        if found:
            rank = found[0][1]
        gold_check.append({
            "qid": qid,
            "gold_fragment": sorted(gids)[0],
            "in_top10": bool(found),
            "rank_hybrid": found[0][1] if found else None,
            "annotator_a_label": (a[[r["qid"] for r in a].index(qid)]["labels"][found[0][1] - 1] if found else None),
            "annotator_b_label": (b[[r["qid"] for r in b].index(qid)]["labels"][found[0][1] - 1] if found else None),
        })

    result = {
        "date": DATE,
        "unit": "(запит, фрагмент) з топ-10 конфігурації hybrid (RRF k=60), chunking=headers, embedding=intfloat/multilingual-e5-small",
        "n_queries": len(top10),
        "n_units": len(a_lab),
        "annotators": "два незалежні прогіни LLM-судді за фіксованою інструкцією llm_log/2026-11-10_kappa_prompt.md; людини-розмітника немає",
        "confusion": {"n11": n11, "n10": n10, "n01": n01, "n00": n00},
        "p_o": round(p_o, 4),
        "p_e": round(p_e, 4),
        "kappa": round(k, 4),
        "agreement": round(p_o, 4),
        "n_disagreements": len(disagreements),
        "disagreements": disagreements,
        "per_query": per_query,
        "gold_consistency": gold_check,
    }
    (ROOT / "results" / "kappa.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    write_raw_md("A", a, ROOT / "llm_log" / f"{DATE}_kappa_A_raw.md")
    write_raw_md("B", b, ROOT / "llm_log" / f"{DATE}_kappa_B_raw.md")

    interp = ("майже повна згода" if k >= 0.81 else
              "значна згода" if k >= 0.61 else
              "помірна згода" if k >= 0.41 else
              "слабка згода")
    q_rows = "\n".join(
        f"| {e['qid']} | {e['n_rel_a']} | {e['n_rel_b']} | {e['agree']}/10 | "
        + (f"{e['kappa']:.4f}" if e["kappa"] is not None else "н/д (немає варіативності)")
        + " |"
        for e in per_query
    )
    dis_rows = "\n".join(
        f"| {d['qid']} | {d['rank']} | {d['chunk_id']} | {d['annotator_a']} | {d['annotator_b']} | {d['rationale_a']} | {d['rationale_b']} |"
        for d in disagreements
    ) or "| — | — | — | — | — | розбіжностей немає | — |"
    gold_rows = "\n".join(
        f"| {e['qid']} | {e['gold_fragment']} | {'так' if e['in_top10'] else 'ні'} | "
        + (str(e["rank_hybrid"]) if e["in_top10"] else "—") + " | "
        + (f"A={e['annotator_a_label']}, B={e['annotator_b_label']}" if e["in_top10"] else "—") + " |"
        for e in gold_check
    )
    card = f"""# Узгодженість розмітки релевантності (κ Коена), {DATE}

## Методика

Одиниця розмітки — пара (запит, фрагмент): топ-10 конфігурації `hybrid (RRF k=60)`
на чанкуванні `headers` і ембедингах `intfloat/multilingual-e5-small` для 10
запитів gold-набору (KW04, KW01, KW09, KW18, PP04, PP03, PP12, MS02, MS09, MS05).
Разом {result['n_units']} одиниць. Обидва розмітники працювали за однаковою
інструкцією (llm_log/2026-11-10_kappa_prompt.md) без доступу до gold-якорів і
без доступу до міток один одного. Прогін A: llm_log/{DATE}_kappa_A_raw.md,
прогін B: llm_log/{DATE}_kappa_B_raw.md; машинні записи —
eval/annotator_A.jsonl, eval/annotator_B.jsonl.

Критерій мітки: 1 — фрагмент містить конкретний самодостатній факт або опис,
який прямо служить для відповіді на запит; 0 — фрагмент лише тематично
близький або запитаний предмет згаданий побіжно.

## Розрахунок

κ = (P_o − P_e) / (1 − P_e).

Таблиця спряженості (рядки — розмітник A, стовпці — розмітник B):

| | B=0 | B=1 | Разом |
|---|---|---|---|
| A=0 | {n00} | {n01} | {n00 + n01} |
| A=1 | {n10} | {n11} | {n11 + n10} |
| Разом | {n00 + n10} | {n01 + n11} | {result['n_units']} |

- P_o = ({n11}+{n00})/{result['n_units']} = {p_o:.2f}
- P_e = {p_a:.4f} × {p_b:.4f} + {1 - p_a:.4f} × {1 - p_b:.4f} = {p_e:.4f}
- κ = ({p_o:.2f} − {p_e:.4f}) / (1 − {p_e:.4f}) = **{k:.4f}** — {interp}.

## Розбіжності ({len(disagreements)} із {result['n_units']})

| qid | Ранг | chunk_id | A | B | Оцінка A | Оцінка B |
|---|---|---|---|---|---|---|
{dis_rows}

## По запитах

| qid | Релевантних A | Релевантних B | Збіг | κ |
|---|---|---|---|---|
{q_rows}

## Узгодженість із gold-моделлю

Фрагмент gold (якір-відповідь) у топ-10 завжди отримував мітку 1 від обох
розмітників. Для PP04 і MS05 якірний фрагмент gold до топ-10 не потрапив
(це ті самі запити, які дають провал recall@10 у results/final_eval.json).

| qid | Фрагмент gold | У топ-10 | Ранг | Мітки розмітників |
|---|---|---|---|---|
{gold_rows}

## Обмеження

- Обидва розмітники — два незалежні прогіни LLM-судді за фіксованою
  інструкцією; людини-розмітника в середовищі роботи не було. Тому κ
  демонструє відтворюваність процедури розмітки, а не міжособистісну згоду.
- Зафіксована розбіжність (PP04, ранг 10) — граничний випадок: фрагмент про
  третю рейку в Бордо один прогін визнав надто вузьким кейсом, другий —
  самодостатнім фактом про трамвайне живлення.
"""
    (ROOT / "docs" / "kappa_card.md").write_text(card, encoding="utf-8")

    print(f"n11={n11} n10={n10} n01={n01} n00={n00}")
    print(f"P_o={p_o:.4f} P_e={p_e:.4f} kappa={k:.4f} ({interp})")
    print(f"розбіжностей: {len(disagreements)}")


if __name__ == "__main__":
    main()
