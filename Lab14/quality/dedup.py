# -*- coding: utf-8 -*-
"""R2: entity resolution для сховища ЛР14.

Конвеєр: нормалізація → blocking → порівняння (рядки + char-embedding +
атрибути) → рішення → злиття з provenance та unmerge.

Запуск:
    python quality/dedup.py            # кандидати + тюнінг + test + merge demo
    python quality/dedup.py candidates # лише кандидати
    python quality/dedup.py eval       # тюнінг/оцінювання на pairs_gold.csv

Детермінованість: seed=42, жодних мережевих викликів.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from common import (  # noqa: E402
    DATA,
    QUALITY,
    SEED,
    load_json,
    norm_text,
    norm_variants,
    translit_uk,
    write_json,
)

INVENTORY = DATA / "inventory.json"
GOLD = QUALITY / "pairs_gold.csv"
CANDIDATES = DATA / "pairs_candidates.json"
RESULTS = QUALITY / "dedup_results.json"
MERGE_DEMO = QUALITY / "merge_demo.json"
THRESHOLD = 0.72

MODE_WORDS = {
    "bus": {"bus", "автобус", "автобусний", "а"},
    "tram": {"tram", "трамвай", "трамвайний", "т"},
    "trolleybus": {"trolleybus", "тролейбус", "тролейбусний", "тр"},
    "electrobus": {"electrobus", "електробус"},
}
DISAMBIGUATORS = {"avto", "aeroport", "stantsiia", "pivdennyi", "zakhidnyi"}


def record_forms(rec: dict) -> dict:
    """Нормалізовані форми назви для порівняння між кирилицею та латиницею."""
    label = rec.get("label") or ""
    sid = rec.get("source_id") or ""
    raw = f"{label} {sid.replace('_', ' ').replace(':', ' ').replace('-', ' ')}"
    forms = norm_variants(raw)
    label_forms = norm_variants(label) if label else []
    return {"forms": forms, "label_forms": label_forms}


def primary_number(rec: dict) -> str | None:
    """Головний номер сутності (маршрут/зупинка/ТЗ), без років і версій."""
    if rec["kind"] not in {"route", "stop", "vehicle"}:
        return None
    attrs = rec.get("attrs", {})
    for key in ("routeId", "stopId", "vehicleId"):
        if key in attrs:
            m = re.search(r"\d+", str(attrs[key]))
            if m:
                return str(int(m.group()))
    sid = str(rec.get("source_id", ""))
    if rec["kind"] == "route":
        m = re.search(r"(?:route|trolley|tram)[-_ ]*(\d+)", sid)
        if m:
            return str(int(m.group(1)))
        m = re.search(r"(\d+)$", sid)
        if m:
            return str(int(m.group(1)))
    if rec["kind"] == "vehicle":
        m = re.search(r"([a-z]{1,3})(\d{3,})", sid, re.I)
        if m:
            return f"{m.group(1).upper()}{int(m.group(2))}"
    if rec["kind"] == "stop":
        m = re.search(r"S(\d+)", sid, re.I)
        if m:
            return str(int(m.group(1)))
    return None


def mode_set(rec: dict) -> set[str] | None:
    attrs = rec.get("attrs", {})
    if attrs.get("modes"):
        modes = set(attrs["modes"])
    elif attrs.get("mode"):
        modes = {str(attrs["mode"])}
    else:
        modes = set()
    # злиті маршрути з кількома режимами — неоднозначні
    if len(modes) > 1:
        return None
    return modes or None


def coords(rec: dict):
    a = rec.get("attrs", {})
    try:
        return float(a["latitude"]), float(a["longitude"])
    except (KeyError, TypeError, ValueError):
        return None


def blocking_keys(rec: dict) -> set[str]:
    kind = rec["kind"]
    keys = set()
    sid = str(rec.get("source_id", ""))
    base = re.sub(r":v\d+$", "", sid)
    keys.add(f"{kind}|base|{base}")
    num = primary_number(rec)
    if num:
        keys.add(f"{kind}|num|{num}")
    for form in record_forms(rec)["forms"]:
        compact = re.sub(r"[^0-9a-zа-яіїєґ]", "", form)
        if len(compact) >= 3:
            keys.add(f"{kind}|prefix|{compact[:4]}")
        for tok in re.findall(r"[0-9a-zа-яіїєґ']{4,}", form):
            keys.add(f"{kind}|token|{tok}")
    if kind == "class":
        local = str(rec.get("uri", "")).rstrip("/").rsplit("#", 1)[-1]
        keys.add(f"class|local|{local}")
    return keys


def same_base_id(a: dict, b: dict) -> bool:
    def base(r):
        return re.sub(r":v\d+$", "", str(r.get("source_id", "")))

    return base(a) == base(b)


def candidate_pairs(rows: list[dict]) -> list[tuple[int, int]]:
    blocks = defaultdict(list)
    for i, rec in enumerate(rows):
        for key in blocking_keys(rec):
            blocks[key].append(i)
    pairs = set()
    for key, ids in blocks.items():
        if len(ids) < 2:
            continue
        # захист від вибуху блоків: обмежуємо надто загальні блоки
        if len(ids) > 60:
            ids = ids[:60]
        for i, j in itertools.combinations(sorted(set(ids)), 2):
            a, b = rows[i], rows[j]
            if a["id"] == b["id"] or a["kind"] != b["kind"]:
                continue
            if a["source"] == b["source"] and not same_base_id(a, b) and a["source"] != "lab13":
                continue
            pairs.add((i, j))
    return sorted(pairs)


class Embedder:
    """char n-gram TF-IDF як дешевий офлайн-embedding для коротких назв."""

    def __init__(self, rows: list[dict]):
        texts = []
        for r in rows:
            labels = record_forms(r)["label_forms"] or [""]
            texts.append(" ".join(labels))
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=1)
        self.matrix = self.vec.fit_transform(texts)

    def sim(self, i: int, j: int) -> float:
        a = self.matrix[i]
        b = self.matrix[j]
        denom = math.sqrt(a.multiply(a).sum()) * math.sqrt(b.multiply(b).sum())
        if denom == 0:
            return 0.0
        return float(a.multiply(b).sum() / denom)


def string_score(a: dict, b: dict) -> float:
    fa = record_forms(a)["forms"]
    fb = record_forms(b)["forms"]
    best = 0.0
    for x in fa:
        for y in fb:
            s1 = fuzz.token_set_ratio(x, y) / 100.0
            s2 = fuzz.partial_ratio(x, y) / 100.0
            s3 = JaroWinkler.normalized_similarity(x, y)
            best = max(best, 0.55 * s1 + 0.25 * s2 + 0.20 * s3)
    return round(best, 4)


def type_overlap(a: dict, b: dict) -> float:
    ta = {t.lower() for t in a.get("types", [])}
    tb = {t.lower() for t in b.get("types", [])}
    if not ta or not tb:
        return 0.5
    return 1.0 if ta & tb else 0.5


def attr_score(a: dict, b: dict):
    """Повертає (score, gate, reason). gate=False — жорстка заборона злиття."""
    parts = []
    # режим транспорту
    ma, mb = mode_set(a), mode_set(b)
    if ma and mb and ma != mb:
        return 0.0, False, "mode_conflict"
    if ma and mb and ma == mb:
        parts.append((1.0, 0.40))
    else:
        parts.append((0.5, 0.40))
    if a["kind"] == "route" and ((ma and not mb) or (mb and not ma)):
        return 0.0, False, "route_mode_unconfirmed"
    # номер
    na, nb = primary_number(a), primary_number(b)
    if na and nb and na != nb and a["kind"] in {"route", "vehicle"}:
        return 0.0, False, "number_conflict"
    if na and nb and na != nb:
        parts.append((0.3, 0.30))
        na = nb = None
    parts.append((1.0 if (na and nb and na == nb) else 0.5, 0.30))
    # координати для зупинок
    ca, cb = coords(a), coords(b)
    if ca and cb:
        dist = math.hypot(ca[0] - cb[0], ca[1] - cb[1])
        parts.append((1.0 if dist < 0.002 else 0.5 if dist < 0.02 else 0.2, 0.20))
    else:
        parts.append((type_overlap(a, b), 0.20))
    # provenance / спільні документи
    da = set(a.get("attrs", {}).get("docs", []) or [])
    db = set(b.get("attrs", {}).get("docs", []) or [])
    if da and db:
        parts.append((1.0 if da & db else 0.3, 0.10))
    else:
        parts.append((0.5, 0.10))
    score = sum(s * w for s, w in parts)
    # жорсткі евристики
    if a["kind"] == "class" and b["kind"] == "class":
        la = str(a.get("uri", "")).rstrip("/").rsplit("#", 1)[-1]
        lb = str(b.get("uri", "")).rstrip("/").rsplit("#", 1)[-1]
        if la != lb:
            return 0.0, False, "class_name_conflict"
    if a["kind"] == "stop":
        ta = set(re.findall(r"[a-zа-яіїєґ']+", translit_uk(a.get("label") or "")))
        tb = set(re.findall(r"[a-zа-яіїєґ']+", translit_uk(b.get("label") or "")))
        da_ = (ta & DISAMBIGUATORS) - tb
        db_ = (tb & DISAMBIGUATORS) - ta
        if da_ or db_:
            return 0.0, False, "stop_qualifier_conflict"
    for r in (a, b):
        if "generic" in str(r.get("source_id", "")):
            other = b if r is a else a
            if "generic" not in str(other.get("source_id", "")):
                return 0.0, False, "generic_vs_specific"
    return score, True, "ok"


def pair_features(rows, i, j, emb: Embedder) -> dict:
    a, b = rows[i], rows[j]
    ss = string_score(a, b)
    es = round(emb.sim(i, j), 4)
    at, gate, reason = attr_score(a, b)
    score = 0.0 if not gate else round(0.40 * ss + 0.30 * es + 0.30 * at, 4)
    return {
        "left_id": a["id"],
        "right_id": b["id"],
        "kind": a["kind"],
        "left_source": a["source"],
        "right_source": b["source"],
        "string_score": ss,
        "embedding_score": es,
        "attr_score": round(at, 4),
        "score": score,
        "gate": gate,
        "gate_reason": reason,
    }


def load_rows():
    return load_json(INVENTORY)


def build_candidates(rows=None):
    rows = rows or load_rows()
    pairs = candidate_pairs(rows)
    emb = Embedder(rows)
    out = [pair_features(rows, i, j, emb) for i, j in pairs]
    out.sort(key=lambda r: (-r["score"], r["left_id"], r["right_id"]))
    write_json(CANDIDATES, out)
    return out


def load_gold():
    rows = []
    with GOLD.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            row["gold_label"] = int(row["gold_label"])
            rows.append(row)
    return rows


def metrics_from_preds(labels, preds):
    tp = sum(1 for y, p in zip(labels, preds) if y == 1 and p == 1)
    fp = sum(1 for y, p in zip(labels, preds) if y == 0 and p == 1)
    fn = sum(1 for y, p in zip(labels, preds) if y == 1 and p == 0)
    tn = sum(1 for y, p in zip(labels, preds) if y == 0 and p == 0)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "accuracy": round((tp + tn) / max(1, len(labels)), 4),
    }


def predict_for_gold(cand_by_pair, gold):
    out = []
    for g in gold:
        key = tuple(sorted((g["left_id"], g["right_id"])))
        feat = cand_by_pair.get(key)
        if feat is None:
            out.append(
                {
                    **g,
                    "score": 0.0,
                    "pred_label": 0,
                    "blocked_out": True,
                    "gate_reason": "not_in_candidates",
                }
            )
        else:
            out.append(
                {
                    **g,
                    "score": feat["score"],
                    "pred_label": int(feat["score"] >= THRESHOLD and feat["gate"]),
                    "blocked_out": False,
                    "gate_reason": feat["gate_reason"],
                    "features": feat,
                }
            )
    return out


def tune_and_eval():
    rows = load_rows()
    cand = build_candidates(rows)
    cand_by_pair = {
        tuple(sorted((c["left_id"], c["right_id"]))): c for c in cand
    }
    gold = load_gold()
    dev = [g for g in gold if g["split"] == "dev"]
    test = [g for g in gold if g["split"] == "test"]

    def evaluate(threshold, subset):
        preds = predict_for_gold(cand_by_pair, subset)
        labels = [g["gold_label"] for g in preds]
        ps = []
        for g in preds:
            feat = cand_by_pair.get(tuple(sorted((g["left_id"], g["right_id"]))))
            ok = bool(feat and feat["gate"] and g["score"] >= threshold)
            g["pred_label"] = int(ok)
            ps.append(int(ok))
        return metrics_from_preds(labels, ps), preds

    grid = [round(x / 100, 2) for x in range(40, 96)]
    dev_scores = []
    for t in grid:
        m, _ = evaluate(t, dev)
        dev_scores.append({"threshold": t, **m})
    best = max(dev_scores, key=lambda r: (r["f1"], r["precision"], r["recall"]))
    threshold = best["threshold"]
    dev_m, dev_pred = evaluate(threshold, dev)
    test_m, test_pred = evaluate(threshold, test)
    all_m, _ = evaluate(threshold, gold)

    # кандидатний recall (чи blocking не загубив пари)
    positives = [g for g in gold if g["gold_label"] == 1]
    covered = [
        g for g in positives
        if tuple(sorted((g["left_id"], g["right_id"]))) in cand_by_pair
    ]
    blocking_recall = round(len(covered) / max(1, len(positives)), 4)

    out = {
        "date": "2026-11-30",
        "n_gold": len(gold),
        "split": {"dev": len(dev), "test": len(test)},
        "blocking": {
            "candidate_pairs": len(cand),
            "positive_gold_pairs": len(positives),
            "positive_covered": len(covered),
            "blocking_recall": blocking_recall,
        },
        "threshold": threshold,
        "dev": dev_m,
        "test": test_m,
        "all": all_m,
        "dev_grid": dev_scores,
        "test_predictions": [
            {
                "pair_id": g["pair_id"],
                "left_id": g["left_id"],
                "right_id": g["right_id"],
                "gold_label": g["gold_label"],
                "score": g["score"],
                "pred_label": g["pred_label"],
                "gate_reason": g["gate_reason"],
                "subtype": g.get("subtype", ""),
            }
            for g in test_pred
        ],
        "notes": "Поріг підібрано лише на dev; test не використовувався для тюнінгу.",
    }
    write_json(RESULTS, out)
    return out


def merge_and_unmerge(threshold=THRESHOLD):
    """Демонстрація злиття з provenance та unmerge (union-find + журнал)."""
    rows = load_rows()
    cand = build_candidates(rows)
    by_id = {r["id"]: r for r in rows}
    parent = {r["id"]: r["id"] for r in rows}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    merges = []
    for c in cand:
        if c["gate"] and c["score"] >= threshold:
            union(c["left_id"], c["right_id"])
            merges.append(c)
    clusters = defaultdict(list)
    for rid in parent:
        clusters[find(rid)].append(rid)
    clusters = {k: v for k, v in clusters.items() if len(v) > 1}
    # provenance кожного злиття + історія для unmerge
    merge_log = []
    for c in merges:
        merge_log.append(
            {
                "left": c["left_id"],
                "right": c["right_id"],
                "score": c["score"],
                "provenance": {
                    "left_source": by_id[c["left_id"]]["source"],
                    "left_source_id": by_id[c["left_id"]]["source_id"],
                    "right_source": by_id[c["right_id"]]["source"],
                    "right_source_id": by_id[c["right_id"]]["source_id"],
                },
            }
        )
    # unmerge: відкат одного конкретного злиття (демонстрація)
    target = None
    for c in merges:
        if c["kind"] == "stop" and "vokzal" in (c["left_id"] + c["right_id"]).lower():
            target = c
            break
    unmerge_demo = None
    if target:
        rolled = [m for m in merges if m is not target]
        parent2 = {r["id"]: r["id"] for r in rows}

        def find2(x):
            while parent2[x] != x:
                parent2[x] = parent2[parent2[x]]
                x = parent2[x]
            return x

        for m in rolled:
            ra, rb = find2(m["left_id"]), find2(m["right_id"])
            if ra != rb:
                parent2[rb] = ra
        unmerge_demo = {
            "rolled_back": {
                "left": target["left_id"],
                "right": target["right_id"],
                "score": target["score"],
            },
            "cluster_after_rollback": sorted(
                clusters.get(find(target["right_id"]), [])
            ),
        }
    out = {
        "date": "2026-11-30",
        "threshold": threshold,
        "clusters": {
            k: sorted(v) for k, v in sorted(clusters.items(), key=lambda kv: kv[0])
        },
        "merge_log": merge_log,
        "stats": {
            "merged_pairs": len(merge_log),
            "clusters": len(clusters),
            "entities_in_clusters": sum(len(v) for v in clusters.values()),
        },
        "unmerge_demo": unmerge_demo,
        "provenance_note": "Кожне злиття зберігає source/source_id обох записів; "
                           "unmerge відновлює окремі вузли з журналу merge_log.",
    }
    write_json(MERGE_DEMO, out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", nargs="?", default="all",
                    choices=["all", "candidates", "eval", "merge"])
    args = ap.parse_args()
    if args.command in ("all", "candidates"):
        build_candidates()
        print(f"candidates → {CANDIDATES}")
    if args.command in ("all", "eval"):
        res = tune_and_eval()
        print(json.dumps({
            "threshold": res["threshold"],
            "dev": res["dev"],
            "test": res["test"],
            "blocking": res["blocking"],
        }, ensure_ascii=False, indent=2))
    if args.command in ("all", "merge"):
        res = merge_and_unmerge()
        print(json.dumps(res["stats"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
