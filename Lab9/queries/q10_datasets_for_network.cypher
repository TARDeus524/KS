// Q10 — CQ10: Які джерела даних описують транспортну мережу?
// Конструкція: типізований шлях Dataset -[:datasetDescribes]-> Network.
// Очікується: GTFS_Lviv, SIRI_Lviv, NeTEx_Lviv.
MATCH (ds)-[:datasetDescribes]->(n)
RETURN ds.id AS dataset, labels(ds) AS datasetLabels, n.id AS network
ORDER BY dataset;
