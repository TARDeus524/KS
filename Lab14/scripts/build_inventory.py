# -*- coding: utf-8 -*-
"""R1/R2: побудова єдиного інвентаря сутностей сховища (baseline).

Джерела: Lab8 (RDF-індивіди + класи), Lab12 (SCD-виміри), Lab13 (граф
витягу). Інвентар — вхід для метрик повноти/унікальності та дедуплікації.
Нічого не змінює у вихідних сховищах.
"""
from __future__ import annotations

import hashlib
import json

from common import (
    BASELINE_VERSION,
    DATA,
    L13,
    LAB12,
    LAB8,
    MM,
    TODAY,
    lab8_attr,
    lab8_individuals,
    lab8_label,
    lab12_current,
    lab13_entity_label,
    lab13_entity_type,
    lab13_statements,
    load_lab12_dims,
    load_lab13_graph,
    load_lab8_graph,
    local,
    norm_slug,
    norm_text,
    write_csv,
    write_json,
)
from rdflib import OWL, RDF, RDFS, Namespace

PKG = Namespace("https://knowledge.uni.lviv.ua/mobility#")


def stable_id(prefix: str, raw: str) -> str:
    return f"{prefix}:{raw}"


def infer_kind_from_types(types) -> str:
    names = {local(t) for t in types}
    rules = [
        ({"Stop", "AccessibleStop", "InterchangeStop"}, "stop"),
        ({"TransportRoute", "BusRoute", "TramRoute", "TrolleybusRoute"}, "route"),
        ({"Bus", "Tram", "Trolleybus", "Vehicle"}, "vehicle"),
        ({"TransportAgency"}, "agency"),
        ({"Trip", "DelayedTrip"}, "trip"),
        ({"Event", "Congestion", "Roadwork", "WeatherEvent", "VehicleFailure"}, "event"),
        ({"TransportState", "OnTimeState", "DelayedState", "CrowdedState"}, "state"),
        ({"Measurement", "Delay", "TravelTime", "LoadFactor", "PassengerFlow"}, "measurement"),
        ({"Passenger"}, "passenger"),
        ({"Driver", "Dispatcher"}, "driver"),
        ({"DataAsset", "GTFSDataset", "NeTExDataset", "SIRIFeed"}, "dataset"),
        ({"TransportNetwork", "MobilitySystem"}, "network"),
        ({"Frequency"}, "frequency"),
        ({"StopTime"}, "stop_time"),
        ({"Recommendation"}, "recommendation"),
        ({"DecisionSupport"}, "decision"),
        ({"Forecast"}, "forecast"),
        ({"Sensor", "TicketValidator", "GPSTracker", "PassengerCounter"}, "sensor"),
        ({"ServiceCalendar"}, "calendar"),
    ]
    for members, kind in rules:
        if names & members:
            return kind
    return "other"


def build_lab8(g):
    rows = []
    inds = lab8_individuals(g)
    for s, types in inds.items():
        kind = infer_kind_from_types(types)
        label = lab8_label(g, s)
        attrs = lab8_attr(g, s)
        if kind == "route":
            names = {local(t) for t in types}
            if "BusRoute" in names:
                attrs["mode"] = "bus"
            elif "TramRoute" in names:
                attrs["mode"] = "tram"
            elif "TrolleybusRoute" in names:
                attrs["mode"] = "trolleybus"
        if kind == "vehicle":
            names = {local(t) for t in types}
            for m, cls in (("bus", "Bus"), ("tram", "Tram"), ("trolleybus", "Trolleybus")):
                if cls in names:
                    attrs["mode"] = m
        rows.append(
            {
                "id": stable_id("lab8", local(s)),
                "source": "lab8",
                "source_id": local(s),
                "uri": str(s),
                "kind": kind,
                "types": sorted(local(t) for t in types),
                "label": label,
                "norm_label": norm_text(label or local(s)),
                "attrs": attrs,
                "date": attrs.get("validFrom") or attrs.get("eventTime") or "",
                "source_url": "",
                "provenance": bool(attrs.get("source")),
                "sensitivity": "public",
                "evidence_count": 0,
            }
        )
    # класи як окремі records (порівнюються з таксономією ЛР12)
    for s in set(g.subjects(RDF.type, OWL.Class)):
        if not str(s).startswith(str(MM)):
            continue
        label = None
        for o in g.objects(s, RDFS.label):
            label = str(o)
        rows.append(
            {
                "id": stable_id("lab8class", local(s)),
                "source": "lab8",
                "source_id": f"class:{local(s)}",
                "uri": str(s),
                "kind": "class",
                "types": ["owl:Class"],
                "label": label,
                "norm_label": norm_text(label or local(s)),
                "attrs": {},
                "date": "",
                "source_url": "",
                "provenance": bool(list(g.objects(s, Namespace("http://purl.org/dc/terms/").source))),
                "sensitivity": "public",
                "evidence_count": 0,
            }
        )
    return rows


def build_lab12():
    dims = load_lab12_dims()
    rows = []
    stops = dims.get("stop")
    if stops is not None:
        for _, r in stops.iterrows():
            sid = str(r["stop_id"])
            ver = int(r.get("scd_version", 1))
            rows.append(
                {
                    "id": f"lab12:stop:{sid}:v{ver}",
                    "source": "lab12",
                    "source_id": f"stop:{sid}:v{ver}",
                    "uri": "",
                    "kind": "stop",
                    "types": ["dim_stop"],
                    "label": str(r["stop_name"]),
                    "norm_label": norm_text(str(r["stop_name"])),
                    "attrs": {
                        "stopId": sid,
                        "district": str(r.get("district", "")),
                        "is_interchange": str(r.get("is_interchange", "")),
                        "wheelchairAccessible": str(r.get("wheelchair_accessible", "")),
                        "latitude": float(r.get("latitude", 0)),
                        "longitude": float(r.get("longitude", 0)),
                        "valid_from": str(r.get("valid_from", "")),
                        "valid_to": str(r.get("valid_to", "")),
                        "is_current": str(r.get("is_current", "")),
                    },
                    "date": str(r.get("valid_from", "")),
                    "source_url": "",
                    "provenance": True,
                    "sensitivity": "public",
                    "evidence_count": 0,
                }
            )
    routes = dims.get("route")
    if routes is not None:
        seen_agencies = set()
        for _, r in routes.iterrows():
            agency = str(r.get("agency", "")).strip()
            if not agency or agency in seen_agencies:
                continue
            seen_agencies.add(agency)
            rows.append(
                {
                    "id": f"lab12:agency:{agency}",
                    "source": "lab12",
                    "source_id": f"agency:{agency}",
                    "uri": "",
                    "kind": "agency",
                    "types": ["dim_route.agency"],
                    "label": agency,
                    "norm_label": norm_text(agency),
                    "attrs": {"agencyName": agency},
                    "date": str(r.get("valid_from", "")),
                    "source_url": "",
                    "provenance": True,
                    "sensitivity": "public",
                    "evidence_count": 0,
                }
            )
    if routes is not None:
        for _, r in routes.iterrows():
            rid = str(r["route_id"])
            rows.append(
                {
                    "id": f"lab12:route:{rid}",
                    "source": "lab12",
                    "source_id": f"route:{rid}",
                    "uri": "",
                    "kind": "route",
                    "types": ["dim_route"],
                    "label": str(r["route_label"]),
                    "norm_label": norm_text(str(r["route_label"])),
                    "attrs": {
                        "routeId": rid,
                        "route_type": str(r.get("route_type", "")),
                        "mode": str(r.get("mode", "")),
                        "agency": str(r.get("agency", "")),
                        "valid_from": str(r.get("valid_from", "")),
                        "valid_to": str(r.get("valid_to", "")),
                    },
                    "date": str(r.get("valid_from", "")),
                    "source_url": "",
                    "provenance": True,
                    "sensitivity": "public",
                    "evidence_count": 0,
                }
            )
    vehicles = dims.get("vehicle")
    if vehicles is not None:
        for _, r in vehicles.iterrows():
            vid = str(r["vehicle_id"])
            rows.append(
                {
                    "id": f"lab12:vehicle:{vid}",
                    "source": "lab12",
                    "source_id": f"vehicle:{vid}",
                    "uri": "",
                    "kind": "vehicle",
                    "types": ["dim_vehicle"],
                    "label": vid,
                    "norm_label": norm_text(vid),
                    "attrs": {
                        "vehicleId": vid,
                        "mode": str(r.get("mode", "")),
                        "capacity": int(r.get("capacity", 0)),
                        "operator": str(r.get("operator", "")),
                        "age_years": int(r.get("age_years", 0)),
                    },
                    "date": "",
                    "source_url": "",
                    "provenance": True,
                    "sensitivity": "public",
                    "evidence_count": 0,
                }
            )
    tax = dims.get("taxonomy")
    if tax is not None:
        for _, r in tax.iterrows():
            label = str(r["label_uk"])
            rows.append(
                {
                    "id": f"lab12:class:{r['taxonomy_id']}",
                    "source": "lab12",
                    "source_id": f"class:{r['taxonomy_id']}",
                    "uri": str(r.get("iri", "")),
                    "kind": "class",
                    "types": ["dim_taxonomy"],
                    "label": label,
                    "norm_label": norm_text(label),
                    "attrs": {
                        "taxonomy_id": str(r["taxonomy_id"]),
                        "parent_id": str(r.get("parent_id", "")),
                        "level": int(r.get("level", 0)),
                    },
                    "date": "",
                    "source_url": "",
                    "provenance": True,
                    "sensitivity": "public",
                    "evidence_count": 0,
                }
            )
    return rows


def build_lab13(g):
    stmts = lab13_statements(g)
    by_entity = {}
    for st in stmts:
        for side in ("subject", "object"):
            iri = st[side]
            if not iri.startswith(str(EX_IRI)):
                continue
            name = iri.rsplit("/", 1)[-1]
            rec = by_entity.setdefault(
                name,
                {
                    "mentions": 0,
                    "relations": set(),
                    "docs": set(),
                    "evidence": [],
                    "validated": 0,
                    "modes": set(),
                },
            )
            rec["mentions"] += 1
            rec["relations"].add(st["predicate"].rsplit("/", 1)[-1])
            if st["doc"]:
                rec["docs"].add(st["doc"].rsplit("/", 1)[-1])
            if st["evidence"] and len(rec["evidence"]) < 3:
                rec["evidence"].append(st["evidence"][:240])
            rec["validated"] += int(st["validated"])
            if st["predicate"].endswith("USES_VEHICLE") or st["predicate"].endswith("STOP_SERVED_BY_VEHICLE"):
                obj = st["object"].rsplit("/", 1)[-1]
                for mode in ("trolleybus", "electrobus", "tram", "bus"):
                    if obj.endswith(mode):
                        rec["modes"].add(mode)
                        break
    rows = []
    for name, rec in sorted(by_entity.items()):
        kind = lab13_entity_type(name)
        label = lab13_entity_label(name)
        rows.append(
            {
                "id": f"lab13:{name}",
                "source": "lab13",
                "source_id": name,
                "uri": str(EX_IRI + name),
                "kind": kind,
                "types": [f"lab13:{kind}"],
                "label": label,
                "norm_label": norm_text(label),
                "attrs": {
                    "mentions": rec["mentions"],
                    "relations": sorted(rec["relations"]),
                    "docs": sorted(rec["docs"]),
                    "validated_statements": rec["validated"],
                    **({"mode": sorted(rec["modes"])[0], "modes": sorted(rec["modes"])}
                       if len(rec["modes"]) == 1 else
                       ({"modes": sorted(rec["modes"])} if rec["modes"] else {})),
                },
                "date": "2026-11-23",
                "source_url": "",
                "provenance": True,
                "sensitivity": "public",
                "evidence_count": rec["mentions"],
                "evidence": rec["evidence"],
            }
        )
    return rows


EX_IRI = "https://knowledge.uni.lviv.ua/lab13/entity/"


def main():
    g8 = load_lab8_graph()
    g13 = load_lab13_graph()
    rows = build_lab8(g8) + build_lab12() + build_lab13(g13)
    rows.sort(key=lambda r: r["id"])
    write_json(DATA / "inventory.json", rows)
    fields = [
        "id",
        "source",
        "source_id",
        "kind",
        "label",
        "norm_label",
        "date",
        "provenance",
        "evidence_count",
    ]
    write_csv(
        DATA / "inventory.csv",
        [{k: r.get(k, "") for k in fields} for r in rows],
        fields,
    )
    stmts = lab13_statements(g13)
    version = {
        "baseline_version": BASELINE_VERSION,
        "generated_at": TODAY,
        "sources": {
            "lab8_triples": len(g8),
            "lab8_individuals": len(lab8_individuals(g8)),
            "lab8_classes": len(set(g8.subjects(RDF.type, OWL.Class))),
            "lab13_statements": len(stmts),
            "lab13_entities": len({s["subject"] for s in stmts} | {s["object"] for s in stmts}),
            "lab12_dims": {k: int(len(v)) for k, v in load_lab12_dims().items()},
        },
        "inventory_records": len(rows),
        "by_source": {
            s: sum(1 for r in rows if r["source"] == s)
            for s in sorted({r["source"] for r in rows})
        },
        "by_kind": {
            k: sum(1 for r in rows if r["kind"] == k)
            for k in sorted({r["kind"] for r in rows})
        },
        "inventory_sha256": hashlib.sha256(
            json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()[:16],
        "notes": "Baseline не змінює джерела; інвентар — знімок для вимірювань ЛР14.",
    }
    write_json(DATA / "_VERSION.json", version)
    print(json.dumps(version, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
