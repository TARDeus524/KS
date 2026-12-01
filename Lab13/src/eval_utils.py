"""Утиліти оцінювання ЛР13: канонізація, P/R/F1, помилки."""
from __future__ import annotations
import re

STOP_CANON = [
    ("автовокзал", "avtovokzal"), ("залізничний вокзал", "vokzal"),
    ("залізничн", "vokzal"), ("вокзал", "vokzal"), ("аеропорт", "aeroport"),
    ("станці", "stantsiia"), ("зупинк", "generic"),
]


def canon(text: str, typ: str) -> str:
    low = text.lower().strip()
    if typ == "ROUTE":
        m = re.search(r"№\s*([0-9]+[a-zа-я]?)", low)
        return "route:" + (m.group(1) if m else re.sub(r"\s+", "-", low))
    if typ == "STOP":
        for stem, val in STOP_CANON:
            if stem in low:
                return "stop:" + val
        return "stop:" + re.sub(r"\s+", "-", low)
    if typ == "VEHICLE":
        for stem, val in {"трамвай":"tram", "тролейбус":"trolleybus",
                          "автобус":"bus", "електробус":"electrobus",
                          "мікроавтобус":"minibus"}.items():
            if stem in low:
                return "vehicle:" + val
        return "vehicle:" + low
    if typ == "AGENCY":
        for stem, val in {"львівелектротранс":"lviv-elektrotrans",
                          "львівавтобус":"lviv-avtobus",
                          "управління транспорту":"ut-lmr",
                          "електронтранс":"elektrontrans"}.items():
            if stem in low:
                return "agency:" + val
        return "agency:" + re.sub(r"\s+", "-", low)
    if typ == "EVENT":
        for stem, val in {"затор":"zator", "ремонт":"remont", "дтп":"dtp",
                          "авар":"avariia", "поломк":"polomka",
                          "пригод":"pryhoda"}.items():
            if stem in low:
                return "event:" + val
        return "event:" + low
    if typ == "DATASET":
        for val in ("gtfs", "siri", "netex", "transmodel"):
            if val in low:
                return "dataset:" + val
        return "dataset:" + low
    if typ == "STREET":
        low = re.sub(r"^(вулиця|вул\.|площа|проспект)\s+", "", low)
        return "street:" + re.sub(r"\s+", "-", low)
    return typ.lower() + ":" + re.sub(r"\s+", "-", low)


def row_key(r: dict) -> tuple:
    return (r["doc_id"], canon(r["subject"], r["subject_type"]),
            r["relation"], canon(r["object"], r["object_type"]))


def gold_key(g: dict) -> tuple:
    return (g["doc_id"], canon(g["subject"], g["subject_type"]),
            g["relation"], canon(g["object"], g["object_type"]))


def prf(pred: set, gold: set) -> dict:
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4),
            "f1": round(f, 4), "tp": tp, "pred": len(pred), "gold": len(gold)}


def classification_errors(pred_rows, gold_rows, method: str, docs: dict, limit=14):
    """Повертає до limit типізованих помилок (FP/FN)."""
    pred = {row_key(r): r for r in pred_rows}
    gold = {gold_key(g): g for g in gold_rows}
    out = []
    for k, r in pred.items():
        if k in gold:
            continue
        g = gold.get((k[0], k[1], k[2], k[3]))
        # пошук золотого з тими самими суб'єктом/об'єктом, інше відношення
        same_pair = [gk for gk in gold if gk[0] == k[0] and {gk[1], gk[3]} == {k[1], k[3]}]
        if same_pair:
            cat = "wrong_relation_or_direction"
            expl = f"правильні кінці, але відношення {k[2]} замість {same_pair[0][2]}"
        elif k[1] in {"route", "stop:generic", "passenger", "network", "trip"} or \
                k[3] in {"stop:generic", "trip", "network"}:
            cat = "over_generic_entity"
            expl = "родова або надто широка сутність без конкретного якоря"
        elif r.get("evidence") and (
                str(r["subject"]).lower() not in r["evidence"].lower()
                or str(r["object"]).lower() not in r["evidence"].lower()):
            cat = "unsupported_hallucination"
            expl = "evidence не містить subject/object"
        else:
            cat = "extra_false_positive"
            expl = "триплет не входить у золотий набір; контекст не підтверджує відношення"
        out.append({"method": method, "kind": "FP", "category": cat,
                    "doc_id": k[0], "subject": r["subject"],
                    "subject_type": r["subject_type"], "relation": r["relation"],
                    "object": r["object"], "object_type": r["object_type"],
                    "evidence": r.get("evidence", ""), "explanation": expl})
    for k, g in gold.items():
        if k in pred:
            continue
        out.append({"method": method, "kind": "FN", "category": "omission",
                    "doc_id": k[0], "subject": g["subject"],
                    "subject_type": g["subject_type"], "relation": g["relation"],
                    "object": g["object"], "object_type": g["object_type"],
                    "evidence": g["evidence"],
                    "explanation": "золотий триплет не витягнуто"})
    # балансуємо FP/FN, щоб було видно обидва напрямки
    fp = [e for e in out if e["kind"] == "FP"]
    fn = [e for e in out if e["kind"] == "FN"]
    balanced = fp[:max(2, limit // 2)] + fn[:max(2, limit - max(2, limit // 2))]
    return balanced[:limit]
