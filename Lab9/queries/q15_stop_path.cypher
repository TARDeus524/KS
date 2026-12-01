// Q15 — контрольний для порівняння з SPARQL (ЛР8, q08_route_stop_path):
// послідовність зупинок рейсу Trip_9_0800 за stopSequence.
// Конструкція: шлях 2 стрибків + ORDER BY + колекція.
MATCH (t:Trip {id: 'Trip_9_0800'})-[:hasStopTime]->(st:StopTime)-[:atStop]->(stop)
RETURN st.stopSequence AS seq, stop.stopName AS stopName
ORDER BY seq;
