// Q09 — CQ9: Які рейси мають затримку понад 10 хвилин?
// Конструкція: фільтр WHERE d.delayMinutes > 10.
// Очікується: Trip_9_0800 (12 хв).
MATCH (d:Delay)-[:measurementOf]->(t:Trip)
WHERE d.delayMinutes > 10
RETURN t.id AS trip, d.delayMinutes AS delayMinutes
ORDER BY delayMinutes DESC;
