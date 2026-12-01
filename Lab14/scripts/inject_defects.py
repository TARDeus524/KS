# -*- coding: utf-8 -*-
"""R4: навмисні 3 дефекти й демонстрація, що quality gate їх ловить."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import rdflib
from rdflib import Graph, Literal, Namespace, RDF

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from common import CI, ENRICHED, MM, QUALITY, write_json  # noqa: E402

DEFECT_DIR = CI / "defects"
DEFECT_DIR.mkdir(parents=True, exist_ok=True)
OUT = CI / "defect_demo.json"


def gate(store_path):
    cmd = [
        sys.executable,
        str(QUALITY / "tests" / "ci_gate.py"),
        "--store", str(store_path),
        "--inventory", str(ROOT / "data" / "inventory_after.json"),
        "--label", "defect",
        "--no-pytest",
        "--no-trend",
    ]
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=300)
    try:
        out = json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        out = {"ok": False, "failed": [], "raw": p.stdout + p.stderr}
    return p.returncode, out


def copy_graph():
    g = Graph()
    g.parse(ENRICHED / "store_after.ttl")
    return g


def main():
    defects = []

    # 1) дубль твердження
    g = copy_graph()
    stmts = list(g.subjects(RDF.type, rdflib.URIRef("http://www.w3.org/1999/02/22-rdf-syntax-ns#Statement")))
    if stmts:
        src = stmts[0]
        dup = rdflib.URIRef(str(src) + "-DUPLICATE")
        for p, o in list(g.predicate_objects(src)):
            g.add((dup, p, o))
    path = DEFECT_DIR / "defect1_duplicate_statement.ttl"
    g.serialize(destination=str(path), format="turtle")
    rc, out = gate(path)
    defects.append({
        "id": "D1",
        "defect": "Дубльоване твердження (той самий s,p,o)",
        "expected_check": "sparql.no_duplicate_statements",
        "detected": "sparql.no_duplicate_statements" in out.get("failed", []),
        "exit_code": rc,
        "failed_checks": out.get("failed", []),
        "store": str(path.relative_to(ROOT)),
    })

    # 2) сутність без підпису
    g = copy_graph()
    target = MM.Trip_9_0800
    for p, o in list(g.predicate_objects(target)):
        if p in (rdflib.RDFS.label, rdflib.URIRef("http://www.w3.org/2004/02/skos/core#prefLabel")):
            g.remove((target, p, o))
    path = DEFECT_DIR / "defect2_unlabeled_entity.ttl"
    g.serialize(destination=str(path), format="turtle")
    rc, out = gate(path)
    defects.append({
        "id": "D2",
        "defect": "Сутність без rdfs:label (Trip_9_0800, без name-властивості)",
        "expected_check": "sparql.no_unlabeled_domain_entities",
        "detected": "sparql.no_unlabeled_domain_entities" in out.get("failed", []),
        "exit_code": rc,
        "failed_checks": out.get("failed", []),
        "store": str(path.relative_to(ROOT)),
    })

    # 3) невалідний stopId (SHACL)
    g = copy_graph()
    for o in list(g.objects(MM.Stop_Rynok, MM.stopId)):
        g.remove((MM.Stop_Rynok, MM.stopId, o))
    g.add((MM.Stop_Rynok, MM.stopId, Literal("BAD-ID")))
    path = DEFECT_DIR / "defect3_invalid_stop_id.ttl"
    g.serialize(destination=str(path), format="turtle")
    rc, out = gate(path)
    defects.append({
        "id": "D3",
        "defect": "Невалідний stopId=BAD-ID (порушує SHACL ^S[0-9]{3}$)",
        "expected_check": "shacl.conformance",
        "detected": "shacl.conformance" in out.get("failed", []),
        "exit_code": rc,
        "failed_checks": out.get("failed", []),
        "store": str(path.relative_to(ROOT)),
    })

    result = {
        "date": "2026-11-30",
        "defects": defects,
        "all_detected": all(d["detected"] for d in defects),
        "gate": "quality/tests/ci_gate.py (SHACL + SPARQL + JSON Schema + metrics)",
    }
    write_json(OUT, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["all_detected"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
