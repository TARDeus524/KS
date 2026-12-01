# Результати виконання запитів Cypher

Виконано 15 Cypher-запитів у Neo4j; ручна звірка за `Lab7/data/individuals.csv`: 3/3 пройшла.

## q01_interchange_stops.cypher — CQ1

**Питання:** Які зупинки є пересадочними?

**Конструкція:** Мітка InterchangeStop = матеріалізований висновок HermiT.

```cypher
MATCH (s:InterchangeStop)
RETURN s.id AS stop, s.stopName AS stopName
ORDER BY stop;
```

**Результат:** 2 рядків; 51.21 мс.

```json
[
  {
    "stop": "Stop_Rynok",
    "stopName": "Площа Ринок"
  },
  {
    "stop": "Stop_Vokzal",
    "stopName": "Вокзал"
  }
]
```

## q02_routes_at_vokzal.cypher — CQ2

**Питання:** Які маршрути обслуговують зупинку «Вокзал»?

**Конструкція:** Шлях servesStop + фільтр за stopName.

```cypher
MATCH (r)-[:servesStop]->(s:Stop {stopName: 'Вокзал'})
RETURN r.id AS route, r.routeType AS routeType
ORDER BY route;
```

**Результат:** 3 рядків; 22.33 мс.

```json
[
  {
    "route": "Route_25",
    "routeType": 3
  },
  {
    "route": "Route_31",
    "routeType": 0
  },
  {
    "route": "Route_9",
    "routeType": 3
  }
]
```

## q03_delayed_trips.cypher — CQ3

**Питання:** Які рейси мають стан затримки?

**Конструкція:** Шлях hasState + OPTIONAL MATCH.

```cypher
MATCH (t:Trip)-[:hasState]->(st:DelayedState)
OPTIONAL MATCH (t)-[:hasMeasurement]->(d:Delay)
RETURN t.id AS trip, st.id AS state, d.delayMinutes AS delayMinutes
ORDER BY trip;
```

**Результат:** 1 рядків; 47.14 мс.

```json
[
  {
    "trip": "Trip_9_0800",
    "state": "State_Delayed_9",
    "delayMinutes": 12
  }
]
```

## q04_congestion_impact.cypher — CQ4

**Питання:** Яка ділянка і який рейс зазнали впливу затору?

**Конструкція:** Ланцюг hasEvent/affectsTrip.

```cypher
MATCH (seg)-[:hasEvent]->(c:Congestion {id: 'Congestion_Horodotska'})
OPTIONAL MATCH (c)-[:affectsTrip]->(t:Trip)
RETURN seg.id AS segment, c.eventTime AS eventTime, t.id AS affectedTrip
ORDER BY segment;
```

**Результат:** 1 рядків; 38.63 мс.

```json
[
  {
    "segment": "Seg_Vokzal_Rynok",
    "eventTime": "2026-10-27T08:10:00",
    "affectedTrip": "Trip_9_0800"
  }
]
```

## q05_accessible_stops.cypher — CQ5

**Питання:** Які зупинки доступні для маломобільних пасажирів?

**Конструкція:** Мітка vs флаг wheelchairAccessible; collect.

```cypher
MATCH (a:AccessibleStop)
OPTIONAL MATCH (f:Stop {wheelchairAccessible: true})
RETURN collect(DISTINCT a.id) AS byInference,
       collect(DISTINCT f.id) AS byFlag;
```

**Результат:** 1 рядків; 24.06 мс.

```json
[
  {
    "byInference": [
      "Stop_Politekhnika",
      "Stop_Vokzal"
    ],
    "byFlag": [
      "Stop_Politekhnika",
      "Stop_Vokzal"
    ]
  }
]
```

## q06_frequent_routes.cypher — CQ6

**Питання:** Які маршрути мають інтервал руху ≤ 10 хв?

**Конструкція:** WHERE з числовим порівнянням.

```cypher
MATCH (f:Frequency)-[:frequencyOfRoute]->(r)
WHERE f.headwayMinutes <= 10
RETURN r.id AS route, f.headwayMinutes AS headwayMinutes
ORDER BY headwayMinutes;
```

**Результат:** 1 рядків; 25.94 мс.

```json
[
  {
    "route": "Route_9",
    "headwayMinutes": 10
  }
]
```

## q07_bus_trips.cypher — CQ7

**Питання:** Які рейси виконуються автобусами?

**Конструкція:** Мітка підкласу BusRoute.

```cypher
MATCH (t:Trip)-[:tripOfRoute]->(r:BusRoute)
RETURN t.id AS trip, r.id AS route
ORDER BY trip;
```

**Результат:** 3 рядків; 21.75 мс.

```json
[
  {
    "trip": "Trip_25_0815",
    "route": "Route_25"
  },
  {
    "trip": "Trip_9_0800",
    "route": "Route_9"
  },
  {
    "trip": "Trip_9_0830",
    "route": "Route_9"
  }
]
```

## q08_forecast_decision.cypher — CQ8

**Питання:** Яке рішення і рекомендація випливають з прогнозу?

**Конструкція:** Ланцюг прогноз->рішення->рекомендація->маршрут.

```cypher
MATCH (fc:Forecast)<-[:basedOnForecast]-(d:DecisionSupport)-[:hasRecommendation]->(rec:Recommendation)
OPTIONAL MATCH (rec)-[:recommends]->(r)
RETURN fc.id AS forecast, fc.confidence AS confidence,
       d.id AS decision, rec.id AS recommendation, r.id AS recommendedRoute;
```

**Результат:** 1 рядків; 36.48 мс.

```json
[
  {
    "forecast": "Forecast_9_Peak",
    "confidence": 0.87,
    "decision": "Decision_D1",
    "recommendation": "Recommendation_R1",
    "recommendedRoute": "Route_31"
  }
]
```

## q09_delay_over_10.cypher — CQ9

**Питання:** Які рейси мають затримку понад 10 хвилин?

**Конструкція:** WHERE delayMinutes > 10.

```cypher
MATCH (d:Delay)-[:measurementOf]->(t:Trip)
WHERE d.delayMinutes > 10
RETURN t.id AS trip, d.delayMinutes AS delayMinutes
ORDER BY delayMinutes DESC;
```

**Результат:** 1 рядків; 33.71 мс.

```json
[
  {
    "trip": "Trip_9_0800",
    "delayMinutes": 12
  }
]
```

## q10_datasets_for_network.cypher — CQ10

**Питання:** Які джерела даних описують транспортну мережу?

**Конструкція:** Типізований шлях datasetDescribes.

```cypher
MATCH (ds)-[:datasetDescribes]->(n)
RETURN ds.id AS dataset, labels(ds) AS datasetLabels, n.id AS network
ORDER BY dataset;
```

**Результат:** 3 рядків; 26.40 мс.

```json
[
  {
    "dataset": "GTFS_Lviv",
    "datasetLabels": [
      "Entity",
      "GTFSDataset"
    ],
    "network": "Network_Lviv"
  },
  {
    "dataset": "NeTEx_Lviv",
    "datasetLabels": [
      "Entity",
      "NeTExDataset"
    ],
    "network": "Network_Lviv"
  },
  {
    "dataset": "SIRI_Lviv",
    "datasetLabels": [
      "Entity",
      "SIRIFeed"
    ],
    "network": "Network_Lviv"
  }
]
```

## q11_impact_congestion.cypher — CQ11 (аналіз впливу 1)

**Питання:** Хто зазнає впливу затору на Гороцькій (до глибини 4)?

**Конструкція:** Шлях змінної довжини *1..4 вплив події.

```cypher
MATCH path = (c:Congestion)-[:affectsTrip|affectsSegment|handledBy|hasMeasurement|hasState|measuredBy*1..4]->(x:Entity)
WHERE x.id <> c.id
RETURN c.id AS event,
       length(path) AS depth,
       collect(DISTINCT x.id) AS impactedNodes
ORDER BY depth;
```

**Результат:** 3 рядків; 47.89 мс.

```json
[
  {
    "event": "Congestion_Horodotska",
    "depth": 1,
    "impactedNodes": [
      "Seg_Vokzal_Rynok",
      "Trip_9_0800",
      "Dispatcher_01"
    ]
  },
  {
    "event": "Congestion_Horodotska",
    "depth": 2,
    "impactedNodes": [
      "State_Delayed_9",
      "Delay_9_0800",
      "Load_9_0800",
      "TravelTime_9_0800"
    ]
  },
  {
    "event": "Congestion_Horodotska",
    "depth": 3,
    "impactedNodes": [
      "GPS_2501",
      "Counter_2501"
    ]
  }
]
```

## q12_impact_dependencies.cypher — CQ12 (аналіз впливу 2)

**Питання:** Які непрямі залежності понять мають глибину ≥ 3?

**Конструкція:** Змішані HAS_PART/IS_A/DEPENDS_ON шляхи глибиною 3..6.

```cypher
MATCH path = (a:Concept)-[:HAS_PART|IS_A|DEPENDS_ON*3..6]->(b:Concept)
WHERE all(i IN range(0, size(nodes(path))-2)
          WHERE nodes(path)[i] <> nodes(path)[i+1])
RETURN [n IN nodes(path) | n.name] AS chain, length(path) AS depth
ORDER BY depth DESC, chain
LIMIT 10;
```

**Результат:** 10 рядків; 125.60 мс.

```json
[
  {
    "chain": [
      "NeTEx",
      "Transmodel (EN 12896)",
      "Транспортна мережа",
      "Маршрут",
      "Рейс",
      "Зупинка",
      "Шлях у станції"
    ],
    "depth": 6
  },
  {
    "chain": [
      "SIRI",
      "Transmodel (EN 12896)",
      "Транспортна мережа",
      "Маршрут",
      "Рейс",
      "Зупинка",
      "Шлях у станції"
    ],
    "depth": 6
  },
  {
    "chain": [
      "Інтелектуальна транспортна система",
      "Аналітика та знання",
      "Оптимізація маршруту",
      "GTFS-дані",
      "Агентство-перевізник",
      "Маршрут",
      "Ділянка мережі"
    ],
    "depth": 6
  },
  {
    "chain": [
      "Інтелектуальна транспортна система",
      "Аналітика та знання",
      "Оптимізація маршруту",
      "GTFS-дані",
      "Агентство-перевізник",
      "Маршрут",
      "Рейс"
    ],
    "depth": 6
  },
  {
    "chain": [
      "Інтелектуальна транспортна система",
      "Аналітика та знання",
      "Оптимізація маршруту",
      "GTFS-дані",
      "Блок рейсів",
      "Рейс",
      "Запис stop_times"
    ],
    "depth": 6
  },
  {
    "chain": [
      "Інтелектуальна транспортна система",
      "Аналітика та знання",
      "Оптимізація маршруту",
      "GTFS-дані",
      "Блок рейсів",
      "Рейс",
      "Зупинка"
    ],
    "depth": 6
  },
  {
    "chain": [
      "Інтелектуальна транспортна система",
      "Аналітика та знання",
      "Оптимізація маршруту",
      "GTFS-дані",
      "Блок рейсів",
      "Рейс",
      "Час у дорозі"
    ],
    "depth": 6
  },
  {
    "chain": [
      "Інтелектуальна транспортна система",
      "Аналітика та знання",
      "Оптимізація маршруту",
      "GTFS-дані",
      "Запис frequencies",
      "Рейс",
      "Запис stop_times"
    ],
    "depth": 6
  },
  {
    "chain": [
      "Інтелектуальна транспортна система",
      "Аналітика та знання",
      "Оптимізація маршруту",
      "GTFS-дані",
      "Запис frequencies",
      "Рейс",
      "Зупинка"
    ],
    "depth": 6
  },
  {
    "chain": [
      "Інтелектуальна транспортна система",
      "Аналітика та знання",
      "Оптимізація маршруту",
      "GTFS-дані",
      "Запис frequencies",
      "Рейс",
      "Час у дорозі"
    ],
    "depth": 6
  }
]
```

## q13_shortest_path.cypher — CQ13

**Питання:** Найкоротший ланцюг від Рекомендації_R1 до Route_31?

**Конструкція:** shortestPath у змішаному графі.

```cypher
MATCH (rec:Recommendation {id: 'Recommendation_R1'}), (r {id: 'Route_31'})
MATCH p = shortestPath((rec)-[*..6]-(r))
RETURN [n IN nodes(p) | coalesce(n.name, n.id)] AS chain,
       [x IN relationships(p) | type(x)] AS rels,
       length(p) AS hops;
```

**Результат:** 1 рядків; 45.11 мс.

```json
[
  {
    "chain": [
      "Recommendation_R1",
      "Route_31"
    ],
    "rels": [
      "recommends"
    ],
    "hops": 1
  }
]
```

## q14_trips_per_route.cypher — CQ14

**Питання:** Скільки рейсів має кожен маршрут?

**Конструкція:** Агрегація з WITH, ORDER BY, LIMIT.

```cypher
MATCH (t:Trip)-[:tripOfRoute]->(r)
WITH r.id AS route, count(t) AS trips, collect(t.id) AS tripList
RETURN route, trips, tripList
ORDER BY trips DESC, route ASC
LIMIT 5;
```

**Результат:** 3 рядків; 32.26 мс.

```json
[
  {
    "route": "Route_9",
    "trips": 2,
    "tripList": [
      "Trip_9_0800",
      "Trip_9_0830"
    ]
  },
  {
    "route": "Route_25",
    "trips": 1,
    "tripList": [
      "Trip_25_0815"
    ]
  },
  {
    "route": "Route_31",
    "trips": 1,
    "tripList": [
      "Trip_31_0700"
    ]
  }
]
```

## q15_stop_path.cypher — CQ15

**Питання:** Яка послідовність зупинок рейсу Trip_9_0800?

**Конструкція:** Шлях Trip–StopTime–Stop з упорядкуванням за stopSequence; парний SPARQL-тест.

```cypher
MATCH (t:Trip {id: 'Trip_9_0800'})-[:hasStopTime]->(st:StopTime)-[:atStop]->(stop)
RETURN st.stopSequence AS seq, stop.stopName AS stopName
ORDER BY seq;
```

**Результат:** 3 рядків; 6.17 мс.

```json
[
  {
    "seq": 1,
    "stopName": "Вокзал"
  },
  {
    "seq": 2,
    "stopName": "Площа Ринок"
  },
  {
    "seq": 3,
    "stopName": "Політехніка"
  }
]
```

## Незалежна ручна звірка

Очікування обчислено окремо з `Lab7/data/individuals.csv`, не з графа Neo4j.

| Перевірка | Очікувалося | Cypher | Статус |
|---|---|---|---|
| q2_routes_vokzal | Route_25, Route_31, Route_9 | Route_25, Route_31, Route_9 | PASS |
| q6_frequent | Route_9 | Route_9 | PASS |
| q9_delay_over_10 | Trip_9_0800 | Trip_9_0800 | PASS |
