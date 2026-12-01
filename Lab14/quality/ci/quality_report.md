# Quality gate — after

- Дата: 2026-12-01T00:13:40
- Store: `quality/enriched/store_after.ttl`
- Перевірок: 17; пройдено: 17; провалено: 0
- Інструменти: json_schema, metrics, pytest, shacl, sparql

| Інструмент | Перевірка | Статус | Деталі |
|---|---|---|---|
| shacl | shacl.conformance | PASS | violations=0 |
| sparql | sparql.no_duplicate_statements | PASS | Немає дубльованих тверджень (s,p,o) у графі ЛР13 |
| sparql | sparql.no_unlabeled_domain_entities | PASS | Кожна сутність домену має підпис або name-властивість |
| sparql | sparql.no_disjoint_vehicle_modes | PASS | Жодна сутність не має двох несумісних режимів ТЗ |
| sparql | sparql.stops_have_coordinates | PASS | Кожна зупинка ЛР8 має широту і довготу |
| sparql | sparql.routes_have_trip_or_stop | PASS | Кожен маршрут має рейс або зупинку |
| sparql | sparql.statements_have_provenance | PASS | Кожне твердження має prov:wasDerivedFrom |
| sparql | sparql.statements_have_evidence | PASS | Кожне твердження має дослівний evidence |
| sparql | sparql.confidence_in_range | PASS | confidence усіх тверджень у [0, 1] |
| sparql | sparql.no_self_loops | PASS | Немає тверджень із subject = object |
| sparql | sparql.no_conflicting_capacity | PASS | Функціональні властивості не мають двох різних значень |
| sparql | sparql.no_orphan_lab13_entities | PASS | Немає осиротілих сутностей ЛР13 поза твердженнями |
| sparql | sparql.route_ids_digits | PASS | routeId маршрутів — лише цифри |
| json_schema | json_schema.inventory | PASS | valid=252/252 |
| metrics | metrics.thresholds | PASS | failed=0/14 |
| metrics | dedup.test_quality | PASS | P=1.0 R=1.0 F1=1.0 blocking=1.0 |
| pytest | pytest.tests | PASS | returncode=0 |
