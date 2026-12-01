// Q13 — якірний shortestPath: від Рекомендації_R1 до Route_31 (має бути прямий
// зв'язок recommends). Показує найкоротший керівний ланцюг у змішаному графі.
// Конструкція: shortestPath зі змінною довжиною до 6 стрибків (undirected).
MATCH (rec:Recommendation {id: 'Recommendation_R1'}), (r {id: 'Route_31'})
MATCH p = shortestPath((rec)-[*..6]-(r))
RETURN [n IN nodes(p) | coalesce(n.name, n.id)] AS chain,
       [x IN relationships(p) | type(x)] AS rels,
       length(p) AS hops;
