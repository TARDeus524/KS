#!/usr/bin/env python3
"""Нормалізація сутностей і RDF-граф із provenance (Метод А)."""
from __future__ import annotations
import json, re, hashlib
from collections import defaultdict
from pathlib import Path
from rdflib import Graph, Namespace, Literal, URIRef
from rdflib.namespace import RDF, XSD

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "data" / "docs.jsonl"
GOLD = ROOT / "data" / "gold.jsonl"
METHOD_A = ROOT / "results" / "method_a.jsonl"
TTL = ROOT / "data" / "graph_load.ttl"
PROOF = ROOT / "results" / "graph_proof.json"
DOC = ROOT / "docs" / "graph_provenance.md"

EX = Namespace("https://knowledge.uni.lviv.ua/lab13/entity/")
STMT = Namespace("https://knowledge.uni.lviv.ua/lab13/statement/")
LAB = Namespace("https://knowledge.uni.lviv.ua/lab13/")
DOCNS = Namespace("https://knowledge.uni.lviv.ua/lab13/doc/")
PROV = Namespace("http://www.w3.org/ns/prov#")

TR = str.maketrans({
    "а":"a","б":"b","в":"v","г":"h","ґ":"g","д":"d","е":"e","є":"ye","ж":"zh",
    "з":"z","и":"y","і":"i","ї":"yi","й":"y","к":"k","л":"l","м":"m","н":"n",
    "о":"o","п":"p","р":"r","с":"s","т":"t","у":"u","ф":"f","х":"kh","ц":"ts",
    "ч":"ch","ш":"sh","щ":"shch","ь":"","ю":"yu","я":"ya","’":"","'":"",
})

def slug(text: str) -> str:
    text = text.lower().translate(TR)
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "unknown"


def entity_key(typ: str, text: str, raw: str = "") -> tuple[str, str]:
    low = (text + " " + raw).lower()
    if typ == "ROUTE":
        m = re.search(r"№\s*([0-9]+[a-zа-я]?)", low)
        num = m.group(1) if m else slug(text)
        if "трамвай" in low:
            return f"route-tram-{num}", f"Трамвайний маршрут №{num}"
        if "тролейбус" in low:
            return f"route-trolley-{num}", f"Тролейбусний маршрут №{num}"
        if "автобус" in low:
            return f"route-bus-{num}", f"Автобусний маршрут №{num}"
        return f"route-{num}", f"Маршрут №{num}"
    if typ == "STOP":
        if "автовокзал" in low:
            return "stop-avtovokzal", "Автовокзал"
        if "залізничн" in low and "вокзал" in low:
            return "stop-zaliznychnyi-vokzal", "Залізничний вокзал"
        if "вокзал" in low:
            return "stop-vokzal", "Вокзал"
        if "аеропорт" in low:
            return "stop-aeroport", "Аеропорт"
        if "станці" in low:
            return "stop-stantsiia", "Станція"
        if text in {"Зупинка", "зупинка"}:
            return "stop-generic", "Зупинка"
        return "stop-" + slug(text), text
    if typ == "VEHICLE":
        for stem, name in {"трамвай":"tram","тролейбус":"trolleybus",
                           "автобус":"bus","електробус":"electrobus",
                           "мікроавтобус":"minibus"}.items():
            if stem in low:
                return f"vehicle-{name}", name.capitalize()
        return "vehicle-" + slug(text), text
    if typ == "AGENCY":
        if "львівелектротранс" in low or "львівелектротранс" in low:
            return "agency-lvivelektrotrans", "Львівелектротранс"
        if "львівавтобус" in low:
            return "agency-lvivavtobus", "ЛьвівАвтобус"
        if "управління транспорту" in low:
            return "agency-ut-lmr", "Управління транспорту ЛМР"
        if "електронтранс" in low:
            return "agency-elektrontrans", "Електронтранс"
        return "agency-" + slug(text), text
    if typ == "EVENT":
        for stem, name in {"затор":"zator","ремонт":"remont","дтп":"dtp",
                           "авар":"avariia","поломк":"polomka","пригод":"pryhoda"}.items():
            if stem in low:
                return f"event-{name}", name.capitalize()
        return "event-" + slug(text), text
    if typ == "DATASET":
        for name in ("GTFS", "SIRI", "NeTEx", "Transmodel"):
            if name.lower() in low:
                return f"dataset-{name.lower()}", name
        return "dataset-" + slug(text), text
    if typ == "STREET":
        return "street-" + slug(re.sub(r"^(вулиця|площа|проспект)\s+", "", text, flags=re.I)), text
    if typ == "NETWORK":
        return "network-transport", "Транспортна мережа"
    if typ == "TRIP":
        return "trip-generic", "Рейс"
    if typ == "SCHEDULE":
        return "schedule-generic", "Розклад"
    if typ == "PASSENGER":
        return "passenger-generic", "Пасажир"
    if typ == "PASSENGER_FLOW":
        return "passenger-flow", "Пасажиропотік"
    if typ == "INFRASTRUCTURE":
        return "infrastructure-" + slug(text), text
    if typ == "FARE":
        return "fare-generic", "Тариф"
    if typ == "TICKET":
        return "ticket-generic", "Квиток"
    return typ.lower() + "-" + slug(text), text


def main():
    docs = {json.loads(l)["doc_id"]: json.loads(l)
            for l in DOCS.read_text(encoding="utf-8").splitlines()}
    gold_set = {(g["doc_id"], g["subject"], g["relation"], g["object"])
                for g in map(json.loads, GOLD.read_text(encoding="utf-8").splitlines())}
    rows = [json.loads(l) for l in METHOD_A.read_text(encoding="utf-8").splitlines()]
    g = Graph()
    g.bind("lab13", LAB); g.bind("prov", PROV); g.bind("ex", EX)
    entities, statements = {}, 0
    for i, r in enumerate(rows, start=1):
        sk, slabel = entity_key(r["subject_type"], r["subject"], r.get("subject_raw", ""))
        ok, olabel = entity_key(r["object_type"], r["object"], r.get("object_raw", ""))
        entities[sk] = (slabel, r["subject_type"])
        entities[ok] = (olabel, r["object_type"])
        stmt = STMT[f"s{i:04d}"]
        g.add((stmt, RDF.type, RDF.Statement))
        g.add((stmt, RDF.subject, EX[sk]))
        g.add((stmt, RDF.predicate, LAB[r["relation"]]))
        g.add((stmt, RDF.object, EX[ok]))
        g.add((stmt, PROV.wasDerivedFrom, DOCNS[r["doc_id"]]))
        g.add((stmt, LAB.evidence, Literal(r["evidence"])))
        g.add((stmt, LAB.offset, Literal(int(r["evidence_start"]), datatype=XSD.integer)))
        g.add((stmt, LAB.model, Literal("rules+spaCy")))
        g.add((stmt, LAB.method, Literal(r["method"])))
        g.add((stmt, LAB.confidence,
               Literal(min(0.99, 0.55 + 0.045 * int(r["score"])), datatype=XSD.decimal)))
        g.add((stmt, LAB.validatedByGold,
               Literal((r["doc_id"], r["subject"], r["relation"], r["object"]) in gold_set,
                       datatype=XSD.boolean)))
        statements += 1
    for key, (label, typ) in entities.items():
        g.add((EX[key], RDF.type, LAB[typ]))
        g.add((EX[key], LAB.normalizedLabel, Literal(label)))
    g.serialize(destination=str(TTL), format="turtle")

    q = """
    PREFIX ex: <https://knowledge.uni.lviv.ua/lab13/entity/>
    PREFIX lab13: <https://knowledge.uni.lviv.ua/lab13/>
    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    PREFIX prov: <http://www.w3.org/ns/prov#>
    SELECT ?route ?routeLabel ?stop ?stopLabel ?evidence ?offset ?confidence
    WHERE {
      ?stmt rdf:subject ?route ; rdf:predicate lab13:SERVES_STOP ; rdf:object ?stop ;
            lab13:evidence ?evidence ; lab13:offset ?offset ; lab13:confidence ?confidence .
      ?route lab13:normalizedLabel ?routeLabel .
      ?stop lab13:normalizedLabel ?stopLabel .
      FILTER(CONTAINS(LCASE(STR(?stopLabel)), "вокзал"))
    } ORDER BY ?routeLabel LIMIT 20
    """
    res = list(g.query(q))
    proof_rows = [{
        "route": str(r[0]).split("/")[-1], "route_label": str(r[1]),
        "stop": str(r[2]).split("/")[-1], "stop_label": str(r[3]),
        "evidence": str(r[4]), "offset": int(r[5]), "confidence": float(r[6]),
    } for r in res]
    query_count = """
    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    SELECT (COUNT(*) AS ?n) WHERE { ?s rdf:type rdf:Statement . }
    """
    n_stmt = int(list(g.query(query_count))[0][0])
    proof = {
        "statements": statements, "statements_in_rdf": n_stmt,
        "entities": len(entities), "documents": len({r['doc_id'] for r in rows}),
        "validated_by_gold": sum(1 for r in rows
                                 if (r["doc_id"], r["subject"], r["relation"], r["object"]) in gold_set),
        "query": q.strip(), "query_result": proof_rows,
        "entity_examples": [{"iri": EX[k], "label": v[0], "type": v[1]}
                            for k, v in list(entities.items())[:30]],
    }
    PROOF.write_text(json.dumps(proof, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    lines = [
        "# Результат 5. Граф із походженням", "",
        f"RDF-граф: `data/graph_load.ttl`; тверджень — {statements}; "
        f"нормалізованих сутностей — {len(entities)}; документів — {proof['documents']}; "
        f"з них підтверджено золотим набором — {proof['validated_by_gold']}.", "",
        "## Правила нормалізації (entity linking)", "",
        "- Маршрут: тип + номер (`Маршрут №9`, `Трамвайний маршрут №9` → `route-*`).",
        "- Зупинка: `Вокзал`, `Залізничний вокзал`, `Автовокзал`, `Аеропорт`, `Станція` — окремі IRI; інші — `stop-<slug>`.",
        "- Вид транспорту: `трамвай/тролейбус/автобус/електробус/мікроавтобус` → `vehicle-*`.",
        "- Перевізник: `Львівелектротранс`, `ЛьвівАвтобус`, `Управління транспорту ЛМР`, `Електронтранс` — окремі IRI.",
        "- Подія: `затор/ремонт/ДТП/аварія/поломка` → `event-*`; джерела даних — `dataset-gtfs|siri|netex`.",
        "- Вулиця/площа/проспект — `street-<slug>`; мережа/рейс/пасажир — єдині вузли.", "",
        "Спірні рішення: `Автовокзал` не зливається з `Вокзал`; `Залізничний вокзал` — окремий вузол; "
        "родові згадки (`зупинка`, `рейс`) ведуть у службові вузли `stop-generic`, `trip-generic`, "
        "щоб не змішувати їх з іменованими сутностями.", "",
        "## Provenance", "",
        "Кожне твердження — `rdf:Statement` з `rdf:subject`, `rdf:predicate`, `rdf:object`, "
        "`prov:wasDerivedFrom` (документ), `lab13:evidence` (дослівна цитата), `lab13:offset`, "
        "`lab13:model=rules+spaCy`, `lab13:method`, `lab13:confidence`, `lab13:validatedByGold`.", "",
        "## Запит-доказ", "", "```sparql", q.strip(), "```", "",
        "| Маршрут | Зупинка | Evidence | Offset | Confidence |", "|---|---|---|---:|---:|",
    ]
    for r in proof_rows[:10]:
        lines.append(f"| {r['route_label']} | {r['stop_label']} | {r['evidence'][:70]} | "
                     f"{r['offset']} | {r['confidence']} |")
    lines += ["", "Повний результат запиту — `results/graph_proof.json`.", "",
              "## Відповідність критеріям", "",
              "- **C1** — нормалізовано понад 20 сутностей; правила й спірні рішення зафіксовано.",
              "- **C2** — граф завантажено у TTL із provenance; запит-доказ додано.",
              "- **C3–C4** — асоціативні патерни та їх перевірка — у `docs/patterns.md`."]
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"statements": statements, "entities": len(entities),
                      "documents": proof["documents"], "query_rows": len(proof_rows)},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
