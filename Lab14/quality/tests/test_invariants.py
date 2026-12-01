# -*- coding: utf-8 -*-
"""pytest-перевірки якості сховища ЛР14 (4-й тип інструментів у CI)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from pyshacl import validate
from rdflib import Graph

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "quality"))
sys.path.insert(0, str(ROOT / "quality" / "tests"))

from common import DATA, ENRICHED, QUALITY, load_json  # noqa: E402
from sparql_invariants import INVARIANTS, PREFIXES  # noqa: E402


def test_gold_split():
    import csv

    rows = list(csv.DictReader((QUALITY / "pairs_gold.csv").open(encoding="utf-8")))
    assert len(rows) == 100
    assert sum(1 for r in rows if r["split"] == "dev") == 50
    assert sum(1 for r in rows if r["split"] == "test") == 50
    assert sum(1 for r in rows if r["gold_label"] == "1") == 56
    assert len({r["pair_id"] for r in rows}) == 100


def test_dedup_test_metrics():
    d = load_json(QUALITY / "dedup_results.json")
    assert d["test"]["precision"] >= 0.85
    assert d["test"]["recall"] >= 0.85
    assert d["test"]["f1"] >= 0.85
    assert d["blocking"]["blocking_recall"] >= 0.99


def test_profile_has_8_dimensions_and_metrics():
    p = load_json(QUALITY / "metrics.json")
    assert len(p["metrics"]) >= 8
    assert len(p["dimensions"]) >= 8
    assert p["failed"] > 0  # baseline має що покращувати


def test_after_profile_all_pass():
    p = load_json(QUALITY / "after_metrics.json")
    assert p["failed"] == 0
    assert p["raw_values"]["accuracy"] >= 0.90
    assert p["raw_values"]["statement_duplicate_rate"] <= 0.05
    assert p["raw_values"]["entity_duplicate_rate"] <= 0.10


def test_store_after_sparql_invariants():
    g = Graph().parse(ENRICHED / "store_after.ttl")
    for inv in INVARIANTS:
        rows = list(g.query(PREFIXES + inv["query"]))
        assert not rows, f"{inv['id']} → {len(rows)} violations"


def test_store_after_shacl():
    data = Graph().parse(ENRICHED / "store_after.ttl")
    shapes = Graph().parse(QUALITY / "shapes.ttl")
    conforms, _report, _text = validate(
        data, shacl_graph=shapes, inference="rdfs", advanced=True
    )
    assert conforms


def test_inventory_after_json_schema():
    rows = load_json(DATA / "inventory_after.json")
    schema = load_json(QUALITY / "tests" / "inventory.schema.json")
    v = Draft202012Validator(schema)
    errors = [(r["id"], list(v.iter_errors(r))[0].message)
              for r in rows if list(v.iter_errors(r))]
    assert not errors, errors[:5]


def test_three_defects_detected():
    path = QUALITY / "ci" / "defect_demo.json"
    if not path.exists():
        pytest.skip("defect_demo.json ще не згенеровано")
    d = load_json(path)
    assert len(d["defects"]) == 3
    assert all(x["detected"] for x in d["defects"])


def test_after_better_than_baseline():
    b = load_json(QUALITY / "metrics.json")
    a = load_json(QUALITY / "after_metrics.json")
    assert a["passed"] > b["passed"]
    assert a["raw_values"]["accuracy"] > b["raw_values"]["accuracy"]
    assert a["raw_values"]["statement_duplicate_rate"] < b["raw_values"]["statement_duplicate_rate"]
