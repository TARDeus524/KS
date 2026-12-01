// ЛР9 — R2, крок 3. Імпорт зв'язків через LOAD CSV + MERGE
// Кожен зв'язок несе властивості походження: source, confidence, validFrom
// (+ evidence, status для верифікованої карти v2 з ЛР6).

// 1) Зв'язки між поняттями карти v2 (ЛР6, 106, 12 типів, динамічний тип)
LOAD CSV WITH HEADERS FROM 'file:///rels_concepts.csv' AS row
MATCH (a:Concept {id: row.startId})
MATCH (b:Concept {id: row.endId})
CALL apoc.merge.relationship(a, row.relType,
  null, null, b,
  {source: row.source, confidence: row.confidence, evidence: row.evidence,
   status: row.status, validFrom: row.validFrom}) YIELD rel
RETURN count(rel) AS concept_rels;

// 2) Прямі таксономічні зв'язки онтології (57 SUBCLASS_OF)
LOAD CSV WITH HEADERS FROM 'file:///rels_ontology.csv' AS row
MATCH (a:Class {id: row.startId})
MATCH (b:Class {id: row.endId})
MERGE (a)-[r:SUBCLASS_OF]->(b)
ON CREATE SET r.source = row.source, r.confidence = row.confidence,
              r.validFrom = row.validFrom
RETURN count(r) AS ontology_rels;

// 3) Формалізація: поняття карти -> клас онтології (FORMALIZED_AS)
LOAD CSV WITH HEADERS FROM 'file:///rels_formalized.csv' AS row
MATCH (a:Concept {id: row.startId})
MATCH (b:Class {id: row.endId})
MERGE (a)-[r:FORMALIZED_AS]->(b)
ON CREATE SET r.source = row.source, r.confidence = row.confidence,
              r.validFrom = row.validFrom
RETURN count(r) AS formalized_rels;

// 4) Об'єктні властивості ABox (105, динамічний тип)
LOAD CSV WITH HEADERS FROM 'file:///rels_entity.csv' AS row
MATCH (a:Entity {id: row.startId})
MATCH (b:Entity {id: row.endId})
CALL apoc.merge.relationship(a, row.relType,
  null, null, b,
  {source: row.source, confidence: row.confidence, status: row.status,
   validFrom: row.validFrom}) YIELD rel
RETURN count(rel) AS entity_rels;
