// Q06 — CQ6: Які маршрути мають інтервал руху не більше 10 хвилин?
// Конструкція: фільтр-вираз WHERE з числовою властивістю.
// Очікується: Route_9 (headwayMinutes 10).
MATCH (f:Frequency)-[:frequencyOfRoute]->(r)
WHERE f.headwayMinutes <= 10
RETURN r.id AS route, f.headwayMinutes AS headwayMinutes
ORDER BY headwayMinutes;
