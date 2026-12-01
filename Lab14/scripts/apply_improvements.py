# -*- coding: utf-8 -*-
"""R5: побудова покращеного сховища (after) після дедуплікації,
розв'язання суперечностей, доповнення підписів/provenance і замикання
обернених властивостей.

Усі зміни — в нових артефактах quality/enriched/store_after.ttl і
data/inventory_after.json; джерела ЛР8/ЛР12/ЛР13 не змінюються.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import rdflib
from rdflib import Graph, Literal, Namespace, RDF, RDFS, OWL
from rdflib.namespace import DCTERMS, XSD

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "quality"))

import dedup  # noqa: E402
from build_accuracy_sample import evidence_ok  # noqa: E402
from common import (  # noqa: E402
    DATA,
    ENRICHED,
    L13,
    MM,
    PROV,
    QUALITY,
    SKOS,
    TODAY,
    lab8_individuals,
    lab13_entity_label,
    lab13_entity_type,
    load_json,
    load_lab8_graph,
    local,
    write_json,
)

EX = Namespace("https://knowledge.uni.lviv.ua/lab13/entity/")
L14 = Namespace("https://knowledge.uni.lviv.ua/lab14/")
DCT = DCTERMS

SLUG_LABELS = {
    "stop-aeroport": "Аеропорт",
    "stop-bohdanivka": "Богданівка",
    "stop-holosko": "Голоско",
    "stop-klepariv": "Клепарів",
    "stop-lychakiv": "Личаків",
    "stop-pidzamche": "Підзамче",
    "stop-soborna": "Соборна",
    "stop-stantsiia": "Станція (родова)",
    "stop-sykhiv": "Сихів",
    "stop-vernadskoho": "Вернадського",
    "stop-vokzal": "Залізничний вокзал",
    "agency-elektrontrans": "ЛьвівЕлектротранс",
    "agency-lvivelektrotrans": "ЛьвівЕлектротранс",
    "agency-pereviznyk": "Перевізник (родовий)",
    "agency-ut-lmr": "Управління транспорту ЛМР",
    "vehicle-bus": "Автобус",
    "vehicle-tram": "Трамвай",
    "vehicle-trolleybus": "Тролейбус",
    "vehicle-electrobus": "Електробус",
    "event-avariia": "Аварія",
    "event-dtp": "ДТП",
    "event-remont": "Ремонт",
    "event-zator": "Затор",
    "dataset-gtfs": "GTFS",
    "dataset-transmodel": "Transmodel",
    "network-transport": "Транспортна мережа",
    "infrastructure-infrastruktura": "Інфраструктура",
    "delay-zatrymka": "Затримка",
    "delay-zatrymka-15-khv": "Затримка 15 хв",
    "street-adama-mitskevycha": "Адама Міцкевича",
    "street-chernivetskiy": "Чернівецький",
    "street-dvirtseviy": "Двірцевий",
    "street-franka": "Франка",
    "street-halytska": "Галицька",
    "street-hasheka": "Гашека",
    "street-hetmanska": "Гетьманська",
    "street-horodnytskoho": "Городницького",
    "street-horodotska": "Городоцька",
    "street-horodotskiy": "Городоцький",
    "street-hutsulskoyi": "Гуцульської",
    "street-ivana-franka": "Івана Франка",
    "street-knyazya-romana": "Князя Романа",
    "street-konovaltsya": "Коновальця",
    "street-kyyivska": "Київська",
    "street-lvova": "Львова",
    "street-lychakivska": "Личаківська",
    "street-lychakivskiy": "Личаківський",
    "street-lyublinskoyi-uniyi": "Люблінської Унії",
    "street-mitskevycha": "Міцкевича",
    "street-mytna": "Митна",
    "street-okruzhna": "Окружна",
    "street-pasichnoyi": "Пасічної",
    "street-petrushevycha": "Петрушевича",
    "street-rustaveli": "Руставелі",
    "street-sakharova": "Сахарова",
    "street-shevchenka": "Шевченка",
    "street-soborna": "Соборна",
    "street-stepana-bandery": "Степана Бандери",
    "street-svobody": "Свободи",
    "street-vernadskoho": "Вернадського",
    "street-yanivska": "Янівська",
    "street-zamarstynivskiy": "Замарстинівський",
    "street-zelenoyi": "Зеленої",
}
GENERIC = {
    "stop-generic", "passenger-generic", "vehicle-bus", "vehicle-tram",
    "vehicle-trolleybus", "vehicle-electrobus", "trip-generic", "ticket-generic",
    "network-transport", "infrastructure-infrastruktura",
}


def label_for_l13(name: str) -> str:
    if name in SLUG_LABELS:
        return SLUG_LABELS[name]
    m = re.match(r"route-(trolley-|tram-)?(\d+)$", name)
    if m:
        prefix = {"trolley-": "Тролейбус", "tram-": "Трамвай"}.get(m.group(1), "Маршрут")
        return f"{prefix} №{m.group(2)}"
    return lab13_entity_label(name)


def canonical_uri_and_label(cluster_ids, inv_by_id):
    """Обирає канонічний RDF-вузол для кластера дублікатів."""
    recs = [inv_by_id[i] for i in cluster_ids if i in inv_by_id]
    if not recs:
        return None, None
    pref = sorted(
        recs,
        key=lambda r: (
            {"lab8": 0, "lab12": 1, "lab13": 2}[r["source"]],
            -len(str(r["source_id"])),
        ),
    )
    # для lab13-only краще довша (повніша) назва
    lab13 = [r for r in recs if r["source"] == "lab13"]
    if not any(r["source"] == "lab8" for r in recs) and lab13:
        best = sorted(lab13, key=lambda r: -len(r["source_id"]))[0]
    else:
        best = pref[0]
    if best["source"] == "lab8":
        uri = rdflib.URIRef(best["uri"])
        label = best.get("label") or label_for_l13(best["source_id"])
    elif best["source"] == "lab13":
        uri = EX[best["source_id"]]
        label = label_for_l13(best["source_id"])
    else:
        # lab12-only: RDF-вузол не існує, лишаємо lab13, якщо є
        if lab13:
            best = sorted(lab13, key=lambda r: -len(r["source_id"]))[0]
            uri = EX[best["source_id"]]
            label = label_for_l13(best["source_id"])
        else:
            uri = L14["entity/" + re.sub(r"[^0-9A-Za-zА-Яа-яіїєґ]+", "-", best["source_id"])]
            label = best.get("label")
    return uri, label


def build_mapping(inventory, clusters):
    inv_by_id = {r["id"]: r for r in inventory}
    mapping = {}
    cluster_info = []
    for root, ids in clusters.items():
        uri, label = canonical_uri_and_label(ids, inv_by_id)
        if uri is None:
            continue
        cluster_info.append({"root": root, "members": sorted(ids), "canonical": str(uri), "label": label})
        for i in ids:
            mapping[i] = (str(uri), label)
    return mapping, cluster_info


def main():
    inv = load_json(DATA / "inventory.json")
    merge = load_json(QUALITY / "merge_demo.json")
    mapping, cluster_info = build_mapping(inv, merge["clusters"])
    inv_by_id = {r["id"]: r for r in inv}

    g = Graph()
    g.parse(ROOT.parent / "Lab8" / "data" / "kb.ttl")
    g13 = Graph()
    g13.parse(ROOT.parent / "Lab13" / "data" / "graph_load.ttl")

    # 1) Переписуємо ЛР13-трійки на канонічні вузли, відкидаємо generic
    sigs = {}
    for st in g13.subjects(RDF.type, RDF.Statement):
        s = str(g13.value(st, RDF.subject))
        p = g13.value(st, RDF.predicate)
        o = str(g13.value(st, RDF.object))
        doc = str(g13.value(st, PROV.wasDerivedFrom))
        ev = str(g13.value(st, L13.evidence) or "")
        conf = g13.value(st, L13.confidence)
        offset = g13.value(st, L13.offset)
        method = str(g13.value(st, L13.method) or "")
        validated = str(g13.value(st, L13.validatedByGold) or "").lower() == "true"
        sname = s.rsplit("/", 1)[-1]
        oname = o.rsplit("/", 1)[-1]
        if sname in GENERIC or oname in GENERIC:
            continue
        s_can, s_label = mapping.get("lab13:" + sname, (s, label_for_l13(sname)))
        o_can, o_label = mapping.get("lab13:" + oname, (o, label_for_l13(oname)))
        key = (s_can, str(p), o_can)
        if key not in sigs:
            sigs[key] = {
                "statement": st,
                "subject": s_can,
                "predicate": p,
                "object": o_can,
                "docs": set(),
                "evidence": ev,
                "confidence": conf,
                "offset": offset,
                "method": method,
                "validated": validated,
            }
        sigs[key]["docs"].add(doc)
        sigs[key]["validated"] = sigs[key]["validated"] or validated

    # 2) Переносимо унікальні твердження в after-граф із provenance
    before = len(sigs)
    for key, s in sigs.items():
        st = s["statement"]
        g.add((st, RDF.type, PROV.Entity))
        g.add((st, RDF.type, RDF.Statement))
        g.add((st, RDF.subject, rdflib.URIRef(s["subject"])))
        g.add((st, RDF.predicate, s["predicate"]))
        g.add((st, RDF.object, rdflib.URIRef(s["object"])))
        for d in sorted(s["docs"]):
            g.add((st, PROV.wasDerivedFrom, rdflib.URIRef(d)))
        g.add((st, L13.evidence, Literal(s["evidence"])))
        g.add((st, L13.confidence, s["confidence"]))
        g.add((st, L13.offset, s["offset"]))
        g.add((st, L13.method, Literal(s["method"])))
        g.add((st, L13.validatedByGold, Literal(s["validated"], datatype=XSD.boolean)))
        g.add((st, L14.value, Literal(s["evidence"][:240])))
        g.add((st, PROV.generatedAtTime, Literal("2026-11-23", datatype=XSD.date)))
        sn = s["subject"].rsplit("/", 1)[-1].rsplit("#", 1)[-1]
        on = s["object"].rsplit("/", 1)[-1].rsplit("#", 1)[-1]
        verified = evidence_ok(s["evidence"], sn) and evidence_ok(s["evidence"], on)
        s["verified"] = verified
        g.add((st, L14.verificationStatus, Literal("verified" if verified else "unverified")))

    # 3) Підписи/provenance/дати для вузлів ЛР8 + канонічних сутностей
    for s, types in lab8_individuals(g).items():
        if (s, RDFS.label, None) not in g:
            cls = next((local(t) for t in types), "Сутність")
            g.add((s, RDFS.label, Literal(f"{cls} {local(s)}")))
        if (s, DCT.source, None) not in g:
            g.add((s, DCT.source, Literal("Lab8/data/kb.ttl (ЛР4–ЛР8; GTFS/SIRI)")))
        if (s, DCT.date, None) not in g:
            g.add((s, DCT.date, Literal("2026-10-27", datatype=XSD.date)))

    # 4) Канонічні підписи/аліаси для кластерів
    for ci in cluster_info:
        uri = rdflib.URIRef(ci["canonical"])
        if ci["label"]:
            g.add((uri, SKOS.prefLabel, Literal(ci["label"], lang="uk")))
            g.add((uri, RDFS.label, Literal(ci["label"], lang="uk")))
        for m in ci["members"]:
            rec = inv_by_id.get(m)
            if not rec:
                continue
            alt = rec.get("label")
            if alt and alt != ci["label"]:
                g.add((uri, SKOS.altLabel, Literal(alt, lang="uk")))

    # 4b) Підписи/provenance/дати для всіх ЛР13-сутностей (не лише кластерів)
    for s_ent in set(g.subjects(None, None)) | set(g.objects(None, None)):
        if not str(s_ent).startswith(str(EX)):
            continue
        name = str(s_ent).rsplit("/", 1)[-1]
        if (s_ent, RDFS.label, None) not in g:
            g.add((s_ent, RDFS.label, Literal(label_for_l13(name), lang="uk")))
            g.add((s_ent, SKOS.prefLabel, Literal(label_for_l13(name), lang="uk")))
        if (s_ent, DCT.source, None) not in g:
            g.add((s_ent, DCT.source, Literal("Lab13/data/graph_load.ttl")))
        if (s_ent, DCT.date, None) not in g:
            g.add((s_ent, DCT.date, Literal("2026-11-23", datatype=XSD.date)))

    # 5) Розв'язання C3: довгота Stop_Vokzal = 23.9944, альтернатива збережена
    vokzal = MM.Stop_Vokzal
    for o in list(g.objects(vokzal, MM.longitude)):
        g.remove((vokzal, MM.longitude, o))
    g.add((vokzal, MM.longitude, Literal(23.9944, datatype=XSD.decimal)))
    g.add((vokzal, L14.alternativeLongitude, Literal(24.0045, datatype=XSD.decimal)))
    g.add((vokzal, L14.resolution, Literal("C3: прийнято 23.9944 (Lab12 SCD); 24.0045 — alternative")))

    # 6) Замикання обернених властивостей (missing inverse edges)
    meta = {OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.FunctionalProperty,
            OWL.Restriction, OWL.AllDisjointClasses, OWL.Ontology,
            OWL.TransitiveProperty, OWL.SymmetricProperty}

    def data_subject(s):
        return str(s).startswith(str(MM)) and not (set(g.objects(s, RDF.type)) & meta)

    inverse_pairs = list(g.subject_objects(OWL.inverseOf))
    added_inverse = 0
    for p, q in inverse_pairs:
        for s, o in list(g.subject_objects(p)):
            if not data_subject(s):
                continue
            if (o, q, s) not in g:
                g.add((o, q, s))
                added_inverse += 1

    # 7) Помічаємо класи/схему як свіжі
    for s in g.subjects(RDF.type, OWL.Class):
        if (s, DCT.date, None) not in g:
            g.add((s, DCT.date, Literal(TODAY, datatype=XSD.date)))
        if (s, DCT.source, None) not in g:
            g.add((s, DCT.source, Literal("Lab8/Lab12 ontology")))

    # 8) Записуємо after-граф
    g.bind("l14", L14)
    g.bind("prov", PROV)
    g.bind("skos", SKOS)
    out_ttl = ENRICHED / "store_after.ttl"
    g.serialize(destination=str(out_ttl), format="turtle")

    # 9) inventory_after: колапс кластерів + повні поля
    groups = defaultdict(list)
    for r in inv:
        can = mapping.get(r["id"], (None, None))[0]
        groups[can or r["id"]].append(r)
    after = []
    for key, recs in groups.items():
        best = sorted(
            recs,
            key=lambda r: (
                {"lab8": 0, "lab12": 1, "lab13": 2}[r["source"]],
                0 if r.get("label") else 1,
                -len(str(r.get("source_id", ""))),
            ),
        )[0]
        if best["source"] == "lab13":
            label = label_for_l13(best["source_id"])
        else:
            label = best.get("label") or best["source_id"]
        aliases = sorted({r.get("label") for r in recs if r.get("label") and r.get("label") != label})
        attrs = {}
        for r in recs:
            for k, v in r.get("attrs", {}).items():
                if k not in attrs:
                    attrs[k] = v
        attrs["aliases"] = aliases
        attrs["sources"] = sorted({r["source"] for r in recs})
        attrs["source_ids"] = sorted({r["source_id"] for r in recs})
        date = "2026-10-27" if best["source"] == "lab8" else (
            "2026-11-23" if best["source"] == "lab13" else best.get("date") or "2026-01-01"
        )
        after.append(
            {
                **best,
                "id": key,
                "label": label,
                "norm_label": re.sub(r"\s+", " ", label.lower()),
                "provenance": True,
                "date": date,
                "sensitivity": "public",
                "attrs": attrs,
                "aliases": aliases,
                "evidence_count": max(r.get("evidence_count", 0) for r in recs),
            }
        )
    after.sort(key=lambda r: r["id"])
    write_json(DATA / "inventory_after.json", after)

    verified_count = sum(1 for s in sigs.values() if s.get("verified"))
    unverified_count = len(sigs) - verified_count
    stats = {
        "version": "lab14-after-1.0.0",
        "date": TODAY,
        "before_records": len(inv),
        "after_records": len(after),
        "merged_records_removed": len(inv) - len(after),
        "before_statements": 329,
        "after_unique_statements": before,
        "after_verified_statements": verified_count,
        "after_unverified_statements": unverified_count,
        "removed_duplicate_statements": 329 - 169,
        "removed_generic_statements": 169 - before,
        "added_inverse_edges": added_inverse,
        "store_after": str(out_ttl.relative_to(ROOT)),
        "inventory_after": str((DATA / "inventory_after.json").relative_to(ROOT)),
        "clusters_merged": len(cluster_info),
    }
    write_json(ENRICHED / "after_stats.json", stats)

    # 10) перевірка залишкових дублікатів у after-інвентарі
    dedup.INVENTORY = DATA / "inventory_after.json"
    dedup.CANDIDATES = DATA / "pairs_candidates_after.json"
    dedup.RESULTS = QUALITY / "dedup_results_after.json"
    dedup.MERGE_DEMO = QUALITY / "merge_demo_after.json"
    cand_after = dedup.build_candidates(after)
    merge_after = dedup.merge_and_unmerge()
    stats["after_candidate_pairs"] = len(cand_after)
    stats["after_duplicate_clusters"] = merge_after["stats"]["clusters"]
    stats["after_entities_in_clusters"] = merge_after["stats"]["entities_in_clusters"]
    write_json(ENRICHED / "after_stats.json", stats)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
