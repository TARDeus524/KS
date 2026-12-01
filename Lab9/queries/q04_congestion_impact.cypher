// Q04 — CQ4: Яка ділянка і який рейс зазнали впливу затору?
// Конструкція: ланцюг подія -> ділянка/рейс, OPTIONAL для оберненого зв'язку.
// Очікується: Seg_Vokzal_Rynok + Trip_9_0800.
MATCH (seg)-[:hasEvent]->(c:Congestion {id: 'Congestion_Horodotska'})
OPTIONAL MATCH (c)-[:affectsTrip]->(t:Trip)
RETURN seg.id AS segment, c.eventTime AS eventTime, t.id AS affectedTrip
ORDER BY segment;
