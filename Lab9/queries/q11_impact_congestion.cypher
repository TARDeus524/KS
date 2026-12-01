// Q11 — аналіз впливу 1: наслідки затору (шлях змінної довжини до глибини 4).
// Подія -> ділянка/рейс -> вимірювання/стан -> датчик; змінна довжина *1..4.
// Очікувана зона впливу: Seg_Vokzal_Rynok, Trip_9_0800, Dispatcher_01,
// State_Delayed_9, Delay_9_0800, Load_9_0800, TravelTime_9_0800, GPS_2501, Counter_2501.
MATCH path = (c:Congestion)-[:affectsTrip|affectsSegment|handledBy|hasMeasurement|hasState|measuredBy*1..4]->(x:Entity)
WHERE x.id <> c.id
RETURN c.id AS event,
       length(path) AS depth,
       collect(DISTINCT x.id) AS impactedNodes
ORDER BY depth;
