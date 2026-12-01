// Q03 — CQ3: Які рейси мають стан затримки?
// Конструкція: шлях t-Trip-[:hasState]->stan, OPTIONAL MATCH для деталей.
// Очікується: Trip_9_0800 (delayMinutes 12).
MATCH (t:Trip)-[:hasState]->(st:DelayedState)
OPTIONAL MATCH (t)-[:hasMeasurement]->(d:Delay)
RETURN t.id AS trip, st.id AS state, d.delayMinutes AS delayMinutes
ORDER BY trip;
