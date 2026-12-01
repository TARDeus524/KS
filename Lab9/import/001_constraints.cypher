// ЛР9 — R2, крок 2. Унікальні обмеження та індекси
// Виконати: python scripts/run_import.py (автоматично) або вручну проти neo4j://127.0.0.1:7687

// Унікальні обмеження (3)
CREATE CONSTRAINT concept_id IF NOT EXISTS
FOR (c:Concept) REQUIRE c.id IS UNIQUE;

CREATE CONSTRAINT class_id IF NOT EXISTS
FOR (c:Class) REQUIRE c.id IS UNIQUE;

CREATE CONSTRAINT entity_id IF NOT EXISTS
FOR (e:Entity) REQUIRE e.id IS UNIQUE;

// Індекси (3)
CREATE INDEX concept_name IF NOT EXISTS
FOR (c:Concept) ON (c.name);

CREATE INDEX entity_stop_name IF NOT EXISTS
FOR (e:Entity) ON (e.stopName);

CREATE INDEX class_label IF NOT EXISTS
FOR (c:Class) ON (c.def_label);
