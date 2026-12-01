# -*- coding: utf-8 -*-
"""Перетворює знання ЛР6-ЛР8 у CSV для LOAD CSV/MERGE у Neo4j.

Входи:
  Lab8/data/kb.ttl              — 1146 триплетів (TBox + ABox + мат. висновки HermiT)
  Lab6/models/triples_final.csv — 106 верифікованих зв'язків карти v2 (55 понять)

Виходи:
  data/nodes_concepts.csv       55 вузлів :Concept
  data/nodes_classes.csv         62 вузли :Class
  data/nodes_entities.csv        52 вузли сутностей (динамічні мітки)
  data/rels_concepts.csv        106 зв'язків понять (12 типів)
  data/rels_formalized.csv       зв'язки FORMALIZED_AS (поняття -> клас)
  data/rels_ontology.csv         57 зв'язків SUBCLASS_OF
  data/rels_entity.csv          105 зв'язків об'єктних властивостей
  results/graph_counts.json     машинні числа
"""
import csv
import json
from collections import Counter, defaultdict

import rdflib
from rdflib import RDF, RDFS, OWL, Namespace, URIRef

from kb9 import (DATA, KB_TTL, TRIPLES_FINAL, RESULTS, MM_STR,
                 CONCEPT_TYPES, VAL_FROM_ONTOLOGY, VAL_FROM_MAP,
                 VAL_FROM_GLOBAL, LOAD_DATE, sha256_of)

MM = Namespace(MM_STR)
DATA_PROPS_NUMERIC = {
    "routeType", "capacity", "delayMinutes", "headwayMinutes", "stopSequence",
    "passengerCount", "travelTimeMinutes",
}
DATA_PROPS_FLOAT = {"latitude", "longitude", "loadFactor", "confidence"}
DATA_PROPS_BOOL = {"wheelchairAccessible"}


def local(iri) -> str:
    s = str(iri)
    return s.split("#")[-1] if "#" in s else s.split("/")[-1]


def typed_value(name: str, v) -> str:
    s = str(v)
    if isinstance(v, rdflib.Literal) and "@" in str(v) and name in ("label", "comment"):
        return s.split("@")[0]
    return s


def main() -> None:
    g = rdflib.Graph().parse(KB_TTL, format="turtle")
    classes = sorted({s for s, _, o in g.triples((None, RDF.type, None)) if o == OWL.Class},
                     key=local)
    cls_json = {str(c) for c in classes}

    type_triples = [(s, o) for s, _, o in g.triples((None, RDF.type, None))
                    if not isinstance(s, rdflib.BNode)
                    and o not in {OWL.Class, OWL.Ontology, OWL.Restriction,
                                  OWL.AnnotationProperty, OWL.DatatypeProperty,
                                  OWL.ObjectProperty, OWL.NamedIndividual,
                                  OWL.AllDisjointClasses}
                    and not str(o).startswith(str(OWL))
                    and s != MM.data]
    entity_types: dict[str, list[str]] = defaultdict(list)
    subjects = set()
    for s, o in type_triples:
        entity_types[str(s)].append(local(o))
        subjects.add(str(s))
    entities = sorted(subjects)

    subclass = sorted({(local(s), local(o)) for s, p, o in g.triples((None, RDFS.subClassOf, None))
                       if str(s) in cls_json and str(o) in cls_json})

    entity_rels = []
    for s, p, o in g.triples((None, None, None)):
        if (str(p).startswith(MM_STR) and str(s) in subjects
                and str(o) in subjects and not isinstance(o, rdflib.Literal)):
            entity_rels.append((local(s), local(p), local(o)))
    entity_rels = sorted(set(entity_rels))

    DCT = Namespace("http://purl.org/dc/terms/")
    data_prop_names = sorted({local(p) for s, p, o in g.triples((None, None, None))
                              if str(p).startswith(MM_STR) and isinstance(o, rdflib.Literal)})
    meta_props = [
        (RDFS.label, "def_label"), (RDFS.comment, "def_comment"),
        (DCT.source, "def_source"), (OWL.versionInfo, "def_version"),
    ]

    def scalar_props(node: URIRef) -> dict:
        out = {}
        for p, col in meta_props:
            vals = sorted(str(v).split("@")[0] for v in g.objects(node, p))
            out[col] = " ;; ".join(vals)
        for name in data_prop_names:
            vals = sorted(typed_value(name, v) for v in g.objects(node, MM[name]))
            out[name] = "; ".join(vals)
        return out

    nodes_classes = []
    for c in classes:
        row = {"id": local(c), "iri": str(c), "kind": "Class"}
        row.update(scalar_props(c))
        row["parent"] = ""
        for s, _, o in g.triples((c, RDFS.subClassOf, None)):
            if str(o) in cls_json:
                row["parent"] = local(o)
                break
        nodes_classes.append(row)

    nodes_entities = []
    for s_iri in entities:
        u = URIRef(s_iri)
        row = {"id": local(u), "iri": s_iri, "kind": "Entity",
               "labels": ";".join(sorted(entity_types[s_iri]))}
        row.update(scalar_props(u))
        nodes_entities.append(row)

    rows_map = list(csv.DictReader(TRIPLES_FINAL.open(encoding="utf-8")))
    concept_names = sorted({r["s"] for r in rows_map} | {r["o"] for r in rows_map})
    lab2iri = {str(o): str(s) for s, _, o in g.triples((None, RDFS.label, None))
               if str(s) in cls_json}
    nodes_concepts = [{"id": f"C{i:02d}_{local(lab2iri[n])}" if n in lab2iri
                       else f"C{i:02d}", "name": n, "kind": "Concept"}
                      for i, n in enumerate(concept_names, 1)]
    cid = {c["name"]: c["id"] for c in nodes_concepts}

    rels_concepts, rels_form = [], []
    for r in rows_map:
        rels_concepts.append({
            "startId": cid[r["s"]], "relType": CONCEPT_TYPES[r["p_id"]], "endId": cid[r["o"]],
            "source": "ЛР6: Експертна карта v2 (55 понять, 106 зв'язків)",
            "confidence": r["confidence"], "evidence": r["evidence"],
            "status": r["status"], "validFrom": VAL_FROM_MAP,
        })
        if r["s"] in lab2iri:
            rels_form.append({"startId": cid[r["s"]], "endId": local(lab2iri[r["s"]])})
    rels_form = sorted({(x["startId"], x["endId"]) for x in rels_form}, key=lambda t: t[0])
    rels_form = [{"startId": a, "endId": b,
                  "source": "ЛР6 → ЛР7: узгодження поняття з класом онтології",
                  "confidence": "1.0", "validFrom": VAL_FROM_MAP}
                 for a, b in rels_form]

    rels_ontology = [{"startId": a, "endId": b,
                      "source": "ЛР7: models/onto.owl (versionInfo 1.0)",
                      "confidence": "1.0", "validFrom": VAL_FROM_ONTOLOGY}
                     for a, b in subclass]

    rels_entity = [{"startId": a, "relType": t, "endId": b,
                    "source": "ЛР7: data/individuals.csv (GTFS-знімок 2026-10-27)",
                    "confidence": "1.0", "status": "verified", "validFrom": VAL_FROM_GLOBAL}
                   for a, t, b in entity_rels]

    _csv(DATA / "nodes_classes.csv",
         ["id", "iri", "kind", "def_label", "def_comment", "def_source", "def_version", "parent"],
         nodes_classes)
    _csv(DATA / "nodes_entities.csv",
         ["id", "iri", "kind", "labels"] + data_prop_names, nodes_entities)
    _csv(DATA / "nodes_concepts.csv", ["id", "name", "kind"], nodes_concepts)
    _csv(DATA / "rels_concepts.csv",
         ["startId", "relType", "endId", "source", "confidence", "evidence", "status", "validFrom"],
         rels_concepts)
    _csv(DATA / "rels_formalized.csv",
         ["startId", "endId", "source", "confidence", "validFrom"], rels_form)
    _csv(DATA / "rels_ontology.csv",
         ["startId", "endId", "source", "confidence", "validFrom"], rels_ontology)
    _csv(DATA / "rels_entity.csv",
         ["startId", "relType", "endId", "source", "confidence", "status", "validFrom"],
         rels_entity)

    # приклад властивостей для dt_label-поля у Cypher (label/comment ідентичні)
    summary = {
        "date": LOAD_DATE,
        "nodes_concepts": len(nodes_concepts),
        "nodes_classes": len(nodes_classes),
        "nodes_entities": len(nodes_entities),
        "nodes_total": len(nodes_concepts) + len(nodes_classes) + len(nodes_entities),
        "rels_subclass_of": len(subclass),
        "rels_concepts": len(rels_concepts),
        "rels_formalized": len(rels_form),
        "rels_entities": len(entity_rels),
        "rels_total": len(subclass) + len(rels_concepts) + len(rels_form) + len(entity_rels),
        "data_prop_names": data_prop_names,
        "concept_types": sorted({r["relType"] for r in rels_concepts}),
        "entity_types": sorted({t for _, t, _ in entity_rels}),
        "valid_from": {"ontology": VAL_FROM_ONTOLOGY, "map": VAL_FROM_MAP,
                       "calendar": VAL_FROM_GLOBAL, "load": LOAD_DATE},
        "inputs": {"kb_ttl_sha256": sha256_of(KB_TTL),
                   "triples_final_sha256": sha256_of(TRIPLES_FINAL),
                   "kb_triples": len(g)},
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "graph_counts.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary["nodes_total"]) if False else json.dumps(
        {k: summary[k] for k in list(summary)[:9]}, ensure_ascii=False))
    print("dup ideas:", [k for k, v in Counter(
        (r["startId"], r["relType"], r["endId"]) for r in rels_concepts).items() if v > 1][:5])


def _csv(path: Path, header, rows) -> None:
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in sorted(rows, key=lambda x: (x.get("id") or x.get("startId") or "",
                                             x.get("relType") or "", x.get("endId") or "")):
            line = {k: (v if v is not None else "") for k, v in r.items()}
            w.writerow(line)


if __name__ == "__main__":
    main()
