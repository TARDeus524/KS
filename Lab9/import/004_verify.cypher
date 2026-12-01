// ЛР9 — R2, крок 4. Верифікація кількостей після імпорту
// (виконується scripts/run_import.py; вивід зберігається в results/)

MATCH (n) WHERE n:Concept OR n:Class OR n:Entity
RETURN labels(n) AS l, count(n) AS cnt
ORDER BY l
LIMIT 100;

MATCH (n) RETURN count(n) AS total_nodes;

MATCH ()-[r]->() RETURN count(r) AS total_rels;

MATCH (a)-[r]->(b)
RETURN type(r) AS relType, count(r) AS n
ORDER BY relType;
