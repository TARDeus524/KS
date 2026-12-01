# -*- coding: utf-8 -*-
"""SPARQL-інваріанти сховища ЛР14 (≥ 5 перевірок)."""

PREFIXES = """PREFIX mm: <https://knowledge.uni.lviv.ua/mobility#>
PREFIX lab13: <https://knowledge.uni.lviv.ua/lab13/>
PREFIX l14: <https://knowledge.uni.lviv.ua/lab14/>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
"""

INVARIANTS = [
    {
        "id": "sparql.no_duplicate_statements",
        "description": "Немає дубльованих тверджень (s,p,o) у графі ЛР13",
        "query": """SELECT ?s ?p ?o (COUNT(?st) AS ?n) WHERE {
  ?st a rdf:Statement ; rdf:subject ?s ; rdf:predicate ?p ; rdf:object ?o
} GROUP BY ?s ?p ?o HAVING(COUNT(?st) > 1)""",
    },
    {
        "id": "sparql.no_unlabeled_domain_entities",
        "description": "Кожна сутність домену має підпис або name-властивість",
        "query": """SELECT ?s WHERE {
  ?s a ?t . FILTER(STRSTARTS(STR(?s), STR(mm:)))
  FILTER NOT EXISTS { ?s rdfs:label ?l }
  FILTER NOT EXISTS { ?s mm:stopName ?n }
  FILTER NOT EXISTS { ?s mm:agencyName ?n }
  FILTER NOT EXISTS { ?s mm:personName ?n }
  FILTER NOT EXISTS { ?s mm:datasetName ?n }
  FILTER NOT EXISTS { ?s mm:vehicleId ?n }
  FILTER NOT EXISTS { ?s mm:routeId ?n }
  FILTER NOT EXISTS { ?s a owl:Class }
  FILTER NOT EXISTS { ?s a owl:ObjectProperty }
  FILTER NOT EXISTS { ?s a owl:DatatypeProperty }
}""",
    },
    {
        "id": "sparql.no_disjoint_vehicle_modes",
        "description": "Жодна сутність не має двох несумісних режимів ТЗ",
        "query": """SELECT ?s ?c1 ?c2 WHERE {
  VALUES (?c1 ?c2) { (mm:Bus mm:Tram) (mm:Bus mm:Trolleybus) (mm:Tram mm:Trolleybus) }
  ?s a ?c1, ?c2
}""",
    },
    {
        "id": "sparql.stops_have_coordinates",
        "description": "Кожна зупинка ЛР8 має широту і довготу",
        "query": """SELECT ?s WHERE {
  ?s a mm:Stop .
  FILTER NOT EXISTS { ?s mm:latitude ?lat }
  FILTER NOT EXISTS { ?s mm:longitude ?lon }
}""",
    },
    {
        "id": "sparql.routes_have_trip_or_stop",
        "description": "Кожен маршрут має рейс або зупинку",
        "query": """SELECT ?s WHERE {
  ?s a mm:TransportRoute .
  FILTER NOT EXISTS { ?s mm:hasTrip ?t }
  FILTER NOT EXISTS { ?s mm:servesStop ?st }
}""",
    },
    {
        "id": "sparql.statements_have_provenance",
        "description": "Кожне твердження має prov:wasDerivedFrom",
        "query": """SELECT ?st WHERE {
  ?st a rdf:Statement . FILTER NOT EXISTS { ?st prov:wasDerivedFrom ?d }
}""",
    },
    {
        "id": "sparql.statements_have_evidence",
        "description": "Кожне твердження має дослівний evidence",
        "query": """SELECT ?st WHERE {
  ?st a rdf:Statement . FILTER NOT EXISTS { ?st lab13:evidence ?e }
}""",
    },
    {
        "id": "sparql.confidence_in_range",
        "description": "confidence усіх тверджень у [0, 1]",
        "query": """SELECT ?st ?c WHERE {
  ?st a rdf:Statement ; lab13:confidence ?c . FILTER(?c < 0 || ?c > 1)
}""",
    },
    {
        "id": "sparql.no_self_loops",
        "description": "Немає тверджень із subject = object",
        "query": """SELECT ?st WHERE {
  ?st a rdf:Statement ; rdf:subject ?s ; rdf:object ?o . FILTER(?s = ?o)
}""",
    },
    {
        "id": "sparql.no_conflicting_capacity",
        "description": "Функціональні властивості не мають двох різних значень",
        "query": """SELECT ?s ?p ?v1 ?v2 WHERE {
  ?p a owl:FunctionalProperty . ?s ?p ?v1, ?v2 . FILTER(STR(?v1) < STR(?v2))
}""",
    },
    {
        "id": "sparql.no_orphan_lab13_entities",
        "description": "Немає осиротілих сутностей ЛР13 поза твердженнями",
        "query": """SELECT ?e WHERE {
  ?e a ?t . FILTER(STRSTARTS(STR(?e), "https://knowledge.uni.lviv.ua/lab13/entity/"))
  FILTER NOT EXISTS { ?st a rdf:Statement ; rdf:subject ?e }
  FILTER NOT EXISTS { ?st a rdf:Statement ; rdf:object ?e }
}""",
    },
    {
        "id": "sparql.route_ids_digits",
        "description": "routeId маршрутів — лише цифри",
        "query": """SELECT ?s ?r WHERE {
  ?s a mm:TransportRoute ; mm:routeId ?r .
  FILTER(!REGEX(STR(?r), "^[0-9]+$"))
}""",
    },
]
