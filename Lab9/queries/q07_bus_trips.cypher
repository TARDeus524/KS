// Q07 — CQ7: Які рейси виконуються автобусами?
// Конструкція: мітка підкласу BusRoute замість запиту до ієрархії класів.
// Очікується: Trip_9_0800, Trip_9_0830, Trip_25_0815.
MATCH (t:Trip)-[:tripOfRoute]->(r:BusRoute)
RETURN t.id AS trip, r.id AS route
ORDER BY trip;
