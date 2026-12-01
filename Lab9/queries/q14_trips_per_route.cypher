// Q14 — агрегація з WITH: рейси за маршрутами (передача агрегатів далі по конвеєру).
// Конструкція: WITH + count/collect + WHERE + ORDER BY + LIMIT.
MATCH (t:Trip)-[:tripOfRoute]->(r)
WITH r.id AS route, count(t) AS trips, collect(t.id) AS tripList
RETURN route, trips, tripList
ORDER BY trips DESC, route ASC
LIMIT 5;
