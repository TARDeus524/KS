// ЛР9 — R2, крок 3. Імпорт вузлів через LOAD CSV + MERGE
// Файли(nodes_*.csv) копіюються в каталог імпорту DBMS перед виконанням
// (scripts/run_import.py). Повторний запуск ідемпотентний: MERGE за унікальним ключем.

// Поняття концептуальної карти v2 (ЛР6, 55 вузлів)
LOAD CSV WITH HEADERS FROM 'file:///nodes_concepts.csv' AS row
MERGE (c:Concept {id: row.id})
SET c.name = row.name, c.kind = row.kind;

// Класи онтології (ЛР7-ЛР8, 62 вузли)
LOAD CSV WITH HEADERS FROM 'file:///nodes_classes.csv' AS row
MERGE (c:Class {id: row.id})
SET c.iri = row.iri,
    c.def_label = row.def_label,
    c.def_comment = row.def_comment,
    c.def_source = row.def_source,
    c.def_version = row.def_version,
    c.kind = row.kind;

// Сутності ABox (ЛР7, 52 вузли) з динамічними мітками класів
LOAD CSV WITH HEADERS FROM 'file:///nodes_entities.csv' AS row
MERGE (e:Entity {id: row.id})
SET e = row
WITH e, row
CALL apoc.create.addLabels(e,
  [l IN split(row.labels, ';') WHERE l <> '']) YIELD node
SET node.latitude = toFloat(row.latitude),
    node.longitude = toFloat(row.longitude),
    node.capacity = toInteger(row.capacity),
    node.delayMinutes = toInteger(row.delayMinutes),
    node.headwayMinutes = toInteger(row.headwayMinutes),
    node.stopSequence = toInteger(row.stopSequence),
    node.travelTimeMinutes = toInteger(row.travelTimeMinutes),
    node.passengerCount = toInteger(row.passengerCount),
    node.routeType = toInteger(row.routeType),
    node.confidence = toFloat(row.confidence),
    node.loadFactor = toFloat(row.loadFactor),
    node.wheelchairAccessible = toBoolean(row.wheelchairAccessible)
RETURN count(node) AS labeled_entities;
