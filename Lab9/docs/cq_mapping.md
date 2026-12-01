# Відображення компетентнісних питань (CQ) на шаблони Cypher-шляхів

ЛР9, Результат 1. Схема графа — `docs/graph_schema.png` (джерело: `docs/graph_schema.dot`).
Компетентнісні питання CQ1–CQ10 успадковані з ЛР7 (`Lab7/models/cq_expected.csv`),
CQ11–CQ12 додано для перевірки шляхів змінної довжини та `shortestPath`.

## 1. Мітки вузлів

| Мітка (мітки) | Походження | Кількість | Ключові властивості |
|---|---|---:|---|
| `:Concept` | поняття карти v2 (ЛР6) | 55 | `name`, `id` |
| `:Class` | класи онтології (ЛР7–ЛР8) | 62 | `id`, `iri`, `def_label`, `parent` |
| `:Entity` + мітка класу | індивіди ABox (ЛР7/GTFS), напр. `:Stop`, `:BusRoute`, `:Trip`, `:Bus`, `:Delay`, `:Congestion`, `:Forecast`, `:Recommendation`, `:StopTime`, `:State`, `:Dataset` | 52 | `stopName`, `latitude`, `longitude`, `wheelchairAccessible`, `capacity`, `delayMinutes`, `headwayMinutes`, `eventTime`, `vehicleId` … |

Матеріалізовані висновки HermiT з ЛР7–ЛР8 (наприклад, `Stop_Vokzal` — `InterchangeStop`,
`AccessibleStop`; `Trip_9_0800` — `DelayedTrip`; `Seg_Vokzal_Rynok` — `CongestedSegment`)
стали додатковими мітками вузлів — це дає Cypher-запитам логічний висновок без reasoner-а.

## 2. CQ → шаблон Cypher-шляху

| CQ | Питання | Шаблон Cypher-шляху | Конструкції |
|---|---|---|---|
| CQ1 | Які зупинки є пересадочними? | `(s:InterchangeStop)` | мітка = висновок HermiT |
| CQ2 | Які маршрути обслуговують зупинку «Вокзал»? | `(r:TransportRoute)-[:servesStop]->(s:Stop {stopName:'Вокзал'})` | фільтр за властивістю |
| CQ3 | Які рейси мають стан затримки? | `(t:Trip)-[:hasState]->(st:DelayedState)` | шлях довжини 1 |
| CQ4 | Яка ділянка і який рейс зазнали впливу затору? | `(seg)-[:hasEvent]->(c:Congestion)-[:affectsTrip]->(t:Trip)` | ланцюг 2 стрибків |
| CQ5 | Які зупинки доступні для маломобільних пасажирів? | `(s:AccessibleStop)` або `(s:Stop {wheelchairAccessible:true})` | мітка/флаг |
| CQ6 | Які маршрути мають інтервал ≤ 10 хв? | `(f:Frequency)-[:frequencyOfRoute]->(r:Route) WHERE f.headwayMinutes <= 10` | фільтр-вираз |
| CQ7 | Які рейси виконуються автобусами? | `(t:Trip)-[:tripOfRoute]->(r:BusRoute)` | мітка підкласу |
| CQ8 | Яке рішення і рекомендація випливають з прогнозу? | `(fc:Forecast)<-[:basedOnForecast]-(d:DecisionSupport)-[:hasRecommendation]->(rec:Recommendation)` | ланцюг 3 вузлів |
| CQ9 | Які рейси мають затримку понад 10 хвилин? | `(d:Delay)-[:measurementOf]->(t:Trip) WHERE d.delayMinutes > 10` | фільтр > |
| CQ10 | Які джерела даних описують транспортну мережу? | `(ds:Entity)-[:datasetDescribes]->(n:TransportNetwork)` | GTFS/SIRI/NeTEx мають окремі конкретні мітки |
| CQ11 | Які поняття залежать від «Аналітика та знання» (непрямо, довільна глибина)? | `(a:Concept {name:'Аналітика та знання'})<-[:DEPENDS_ON*1..4]-(x:Concept)` | змінна довжина `*1..4`, впливовість |
| CQ12 | Найкоротший керівний ланцюг від Рекомендації до Маршруту? | `shortestPath((rec:Recommendation)-[*..6]-(r:TransportRoute))` | `shortestPath` |

Розгорнуті запити з інтерпретаціями — `queries/*.cypher` і `docs/cypher_results.md`.

## 3. Властивості походження на зв'язках

Кожен зв'язок несе:

| Властивість | Тип | Значення |
|---|---|---|
| `source` | string | джерело зв'язку: «ЛР6: Експертна карта v2…», «ЛР7: models/onto.owl (versionInfo 1.0)», «ЛР7: data/individuals.csv (GTFS-знімок 2026-10-27)» |
| `confidence` | float | 0.80–0.99 (карта v2, з `Lab6/models/triples_final.csv`); 1.0 для фактів онтології та GTFS |
| `validFrom` | string (ISO-дата) | `2026-10-27` (карта v2 і знімок онтології/ABox ЛР7–8), `2026-01-01` (валідність календаря GTFS для операційних даних) |
| `evidence` | string | обґрунтування зв'язку з карти v2 (цитата джерела) — лише для зв'язків понять |
| `status` | string | `verified` — статус з ЛР6 |

## 4. Порівняння зі схемою ЛР7 (RDF/OWL → LPG)

| Конструкція OWL (ЛР7) | Представлення в Neo4j (ЛР9) | Коментар |
|---|---|---|
| `owl:Class` (62) | мітка `:Class`, вузол | клас — окремий вузол, ієрархія — зв'язками `SUBCLASS_OF` |
| `rdfs:subClassOf` (прямі, 57) | зв'язок `SUBCLASS_OF` | зберігаємо лише прямі зв'язки; успадкування міток вирішується явно (мат. висновки HermiT уже в `Lab8/data/kb.ttl`) |
| `rdf:type` (індивід → клас) | мітка вузла (`:Stop`, `:BusRoute`…) | типізація стала міткою; кілька типів = кілька міток |
| `owl:ObjectProperty` (48 задекларовано, 105 тверджень ABox) | типізований зв'язок з іменем властивості (`servesStop`, `tripOfRoute` …) | імена збережено як у.mm-namespace |
| `owl:DatatypeProperty` (25; 73 твердження) | властивість вузла (`stopName`, `delayMinutes` …) | літерали стали властивостями |
| обернені пари (`hasTrip`/`tripOfRoute`, `servesStop`/`servedByRoute`) | окремі типи зв'язків, обидва напрями | у LPG немає висновків оберненості, тому зберігаємо обидва, як у RDF |
| вирази OWL (`Restriction`, `someValuesFrom`, `intersectionOf` …) | не переносяться | семантика вже «випечена» в мітки та дані; пояснюється в звіті |
| `InterchangeStop`, `AccessibleStop`, `DelayedTrip`, `CongestedSegment` (висновки HermiT) | додаткові мітки сутностей | запити на CQ1, CQ5, CQ9 не потребують reasoner-а |

## 5. Розміри

- Вузлів: 169 (55 + 62 + 52), зв'язків: 285 (106 + 57 + 17 + 105) — деталі в `results/import_log.json`.
- Типів зв'язків: 53 (12 типів карти + `SUBCLASS_OF` + `FORMALIZED_AS` + 39 об'єктних властивостей).
