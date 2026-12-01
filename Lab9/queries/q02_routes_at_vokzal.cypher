// Q02 — CQ2: Які маршрути обслуговують зупинку «Вокзал»?
// Конструкція: шлях довжини 1 + фільтр за властивістю.
// Очікується: Route_9, Route_25, Route_31.
MATCH (r)-[:servesStop]->(s:Stop {stopName: 'Вокзал'})
RETURN r.id AS route, r.routeType AS routeType
ORDER BY route;
