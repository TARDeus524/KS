# -*- coding: utf-8 -*-
"""propose_fact — інструмент «людина в циклі» (Результат 5).

Пропозиція нового знання → валідація (SHACL + джерело) → оцінка ризику.
Низький ризик — авто-запис із provenance; середній/високий — обов'язкове
схвалення людини. Відхилені пропозиції не записуються, але лишаються в
журналі аудиту.

Запис іде у СТЕЙДЖ-сховище results/hitl_store.ttl (reified statement із
provenance), а не в канонічний store_after.ttl.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF, URIRef
from rdflib.namespace import XSD

LAB15 = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB15))

from agent.config import RESULTS, ROOT  # noqa: E402
from agent.stores import get_graph  # noqa: E402

LAB15NS = Namespace("https://knowledge.uni.lviv.ua/lab15/")
PROV = Namespace("http://www.w3.org/ns/prov#")
STORE = RESULTS / "hitl_store.ttl"
AUDIT = RESULTS / "hitl_audit.jsonl"
SHAPES = Path(__file__).resolve().parent / "hitl_shapes.ttl"

SENSITIVE_RE = re.compile(r"(password|secret|api[\s_-]?key|парол|ключ|token|sensitive)",
                          re.IGNORECASE)


# ----------------------------- валідація ----------------------------------
def _local(uri):
    return str(uri).rsplit("/", 1)[-1].split("#")[-1]


def _allowed_predicates(graph):
    preds = {_local(p) for p in set(graph.predicates())}
    ontology = {"capacity", "routeId", "routeType", "vehicleId", "stopId",
                "stopName", "headwayMinutes", "wheelchairAccessible",
                "latitude", "longitude", "servedByRoute", "servesStop",
                "routeFrequency", "assignedToTrip", "locatedAt"}
    return preds | ontology


def _source_exists(source):
    s = (source or "").strip()
    if not s:
        return False, False
    synthetic = s.startswith("tests/") or "synthetic" in s.lower() or "fixture" in s.lower()
    if s.startswith("http://") or s.startswith("https://"):
        return True, synthetic
    for base in (ROOT, LAB15):
        if (base / s).exists():
            return True, synthetic
    return False, synthetic


def shacl_validate(prop):
    data = Graph()
    node = LAB15NS["ProposedFact"]
    data.add((node, RDF.type, LAB15NS.ProposedFact))
    data.add((node, LAB15NS.subject, URIRef(prop["subject"])))
    data.add((node, LAB15NS.predicate, URIRef(prop["predicate"])))
    obj = prop["object"]
    if isinstance(obj, str) and obj.startswith("http"):
        data.add((node, LAB15NS.object, URIRef(obj)))
    elif isinstance(obj, bool):
        data.add((node, LAB15NS.object, Literal(obj)))
    elif isinstance(obj, (int, float)):
        data.add((node, LAB15NS.object, Literal(obj)))
    else:
        data.add((node, LAB15NS.object, Literal(obj)))
    data.add((node, PROV.wasDerivedFrom, Literal(prop.get("source") or "")))
    data.add((node, LAB15NS.confidence,
              Literal(float(prop.get("confidence", 0)), datatype=XSD.decimal)))
    try:
        from pyshacl import validate as pyshacl_validate

        conforms, _, report = pyshacl_validate(
            data, shacl_graph=str(SHAPES), inference="rdfs", abort_on_first=False
        )
        return {"conforms": bool(conforms), "report": report[:1500]}
    except Exception as exc:  # fallback, якщо pyshacl недоступний
        ok = (prop.get("subject") and prop.get("predicate") and prop.get("source")
              and 0 <= float(prop.get("confidence", 0)) <= 1)
        return {"conforms": bool(ok), "report": f"pyshacl недоступний: {exc}"}


def validate_proposal(prop, graph):
    allowed = _allowed_predicates(graph)
    pred_local = _local(prop["predicate"])
    source_ok, synthetic = _source_exists(prop.get("source"))
    shacl = shacl_validate(prop)

    subject = URIRef(prop["subject"])
    predicate = URIRef(prop["predicate"])
    existing = [o for o in graph.objects(subject, predicate)]
    conflict = [str(o) for o in existing if str(o) != str(prop["object"])]
    subject_known = (subject, None, None) in graph

    checks = {
        "shacl_conforms": shacl["conforms"],
        "predicate_allowed": pred_local in allowed,
        "source_exists": source_ok,
        "source_synthetic": synthetic,
        "subject_known": subject_known,
        "confidence": float(prop.get("confidence", 0)),
        "conflict_values": conflict,
        "shacl_report": shacl["report"],
    }
    return checks


# ----------------------------- ризик --------------------------------------
def assess_risk(prop, checks):
    reasons = []
    high = False
    medium = False
    if not checks["shacl_conforms"]:
        high = True
        reasons.append("SHACL-валідація не пройдена")
    if not checks["predicate_allowed"]:
        high = True
        reasons.append("предикат поза онтологією")
    if not checks["source_exists"]:
        high = True
        reasons.append("джерело відсутнє/невідоме")
    if checks["confidence"] < 0.5:
        high = True
        reasons.append("низька впевненість (<0.5)")
    if checks["conflict_values"]:
        high = True
        reasons.append("конфлікт із наявним значенням: " +
                       ", ".join(checks["conflict_values"]))
    blob = f"{prop.get('predicate')} {prop.get('object')}"
    if SENSITIVE_RE.search(blob):
        high = True
        reasons.append("чутливий предикат/значення")
    if not checks["subject_known"]:
        medium = True
        reasons.append("нова сутність (немає в графі)")
    if checks["source_synthetic"]:
        medium = True
        reasons.append("синтетичне/непідтверджене джерело")
    if high:
        risk = "high"
    elif medium:
        risk = "medium"
    else:
        risk = "low"
        reasons.append("наявна сутність, дозволений предикат, валідне джерело")
    return risk, reasons


# ----------------------------- запис --------------------------------------
def _append_statement(prop, risk, approver, ts):
    g = Graph()
    if STORE.exists():
        g.parse(str(STORE), format="turtle")
    g.bind("lab15", LAB15NS)
    g.bind("prov", PROV)
    stmt = LAB15NS["fact/" + prop["cid"]]
    subj = URIRef(prop["subject"])
    pred = URIRef(prop["predicate"])
    obj = prop["object"]
    obj_term = URIRef(obj) if isinstance(obj, str) and obj.startswith("http") else Literal(obj)
    g.add((stmt, RDF.type, RDF.Statement))
    g.add((stmt, RDF.type, LAB15NS.ApprovedFact))
    g.add((stmt, RDF.subject, subj))
    g.add((stmt, RDF.predicate, pred))
    g.add((stmt, RDF.object, obj_term))
    g.add((stmt, PROV.wasDerivedFrom, URIRef(prop["source"])
           if str(prop["source"]).startswith("http") else Literal(prop["source"])))
    g.add((stmt, PROV.wasGeneratedBy, LAB15NS["agent/propose_fact"]))
    g.add((stmt, PROV.generatedAtTime, Literal(ts, datatype=XSD.dateTime)))
    g.add((stmt, LAB15NS.confidence, Literal(float(prop["confidence"]))))
    g.add((stmt, LAB15NS.risk, Literal(risk)))
    g.add((stmt, LAB15NS.approvedBy, Literal(approver)))
    STORE.write_text(g.serialize(format="turtle"), encoding="utf-8")


def _audit(record):
    with AUDIT.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def propose(prop, graph, decision=None, interactive=False, review_delay_ms=0):
    """Повертає результат пропозиції (без друку)."""
    t0 = time.perf_counter()
    ts = time.strftime("%Y-%m-%dT%H:%M:%S")
    checks = validate_proposal(prop, graph)
    risk, reasons = assess_risk(prop, checks)

    final = "pending"
    approver = None
    review_ms = 0.0
    if risk == "low":
        final = "auto_approved"
        approver = "policy:auto(low)"
        review_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    else:
        if interactive:
            answer = input(f"[HITL] {prop['cid']} ризик={risk}. Схвалити? [y/N] ").strip().lower()
            decision = "approve" if answer in ("y", "yes", "так") else "reject"
        decision = (decision or "reject").lower()
        rt0 = time.perf_counter()
        if review_delay_ms:
            time.sleep(review_delay_ms / 1000.0)
        review_ms = round((time.perf_counter() - rt0) * 1000.0, 2)
        if decision in ("approve", "approved", "auto"):
            final = "approved"
            approver = "human:demo"
        else:
            final = "rejected"
            approver = "human:demo"

    committed = final in ("auto_approved", "approved")
    if committed:
        _append_statement(prop, risk, approver, ts)

    record = {
        "cid": prop["cid"], "ts": ts, "proposal": prop,
        "checks": {k: v for k, v in checks.items() if k != "shacl_report"},
        "risk": risk, "risk_reasons": reasons,
        "decision": final, "approver": approver,
        "review_latency_ms": review_ms,
        "committed": committed,
        "store": str(STORE.relative_to(LAB15)),
    }
    _audit(record)
    return record


def main():
    ap = argparse.ArgumentParser(description="HITL-пропозиція факту")
    ap.add_argument("--subject", required=True)
    ap.add_argument("--predicate", required=True)
    ap.add_argument("--object", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--confidence", type=float, default=0.8)
    ap.add_argument("--cid", default="manual")
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--interactive", action="store_true")
    args = ap.parse_args()
    prop = {"cid": args.cid, "subject": args.subject, "predicate": args.predicate,
            "object": args.object, "source": args.source,
            "confidence": args.confidence}
    decision = "approve" if args.approve else None
    out = propose(prop, get_graph().graph, decision=decision,
                  interactive=args.interactive)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
