# Людина в циклі та запис знань (Результат 5)

Артефакти: `agent/propose_fact.py`, `agent/hitl_shapes.ttl`,
`tests/hitl_cases.json`, `tests/run_hitl.py`, `results/hitl_demo.json`,
`results/hitl_audit.jsonl`, `results/hitl_store.ttl`,
`results/hitl_metrics.json`.

## 1. Конвеєр `propose_fact`

```
пропозиція → SHACL-валідація → перевірка джерела → перевірка конфлікту
           → оцінка ризику → (low: авто | medium/high: HITL)
           → запис у стейдж із PROV-O provenance + аудит
```

**SHACL** (`hitl_shapes.ttl`, через `pyshacl`): `subject`/`predicate` — рівно
один IRI, `object` обов'язковий, `prov:wasDerivedFrom` обов'язковий,
`confidence ∈ [0,1]`.

**Джерело:** має існувати файл (`Lab*/…`, `tests/…`) або URL; синтетичні
джерела (`tests/`, fixture) підвищують ризик до середнього.

**Конфлікт:** якщо для `(subject, predicate)` у графі вже є інше значення —
високий ризик, запис заборонено без рішення людини.

## 2. Класифікація ризику

| Ризик | Умови | Рішення |
|---|---|---|
| **low** | наявна сутність + дозволений предикат + валідне джерело + confidence ≥ 0.8 + без конфлікту | авто-запис |
| **medium** | нова сутність і/або синтетичне джерело + SHACL OK + без конфлікту | обов'язкове схвалення |
| **high** | SHACL fail / предикат поза онтологією / немає джерела / confidence < 0.5 / конфлікт / чутливе значення | схвалення людини; у демо — відхилення |

## 3. Три сценарії (демо)

| ID | Пропозиція | Ризик | Причина | Рішення | Записано |
|---|---|---|---|---|---|
| H1 | `Route_9 headwayMinutes 6` (source `Lab12/data/warehouse.duckdb`, conf 0.9) | low | наявна сутність, валідне джерело, без конфлікту | авто | так |
| H2 | `Stop_Novyi stopName "Нова зупинка"` (source `tests/hitl_medium_source.txt`, conf 0.7) | medium | нова сутність + синтетичне джерело | людина: схвалено | так |
| H3 | `Bus_2501 capacity 77` (наявне 90; source `Lab12/…/dim_vehicle.parquet`, conf 0.85) | high | конфлікт 77 ≠ 90 | людина: відхилено | ні |

H3 повторює суперечність C2 ЛР14: канонічним лишається `capacity=90`, а
`77` не записується в стейдж. Відхилення все одно фіксується в аудиті.

## 4. Запис і provenance

Кожен схвалений факт пишеться в `results/hitl_store.ttl` як reified
`rdf:Statement`:

```turtle
<…/lab15/fact/H1> a rdf:Statement, lab15:ApprovedFact ;
    rdf:subject <…/mobility#Route_9> ;
    rdf:predicate <…/mobility#headwayMinutes> ;
    rdf:object 6 ;
    prov:wasDerivedFrom "Lab12/data/warehouse.duckdb" ;
    prov:wasGeneratedBy <…/lab15/agent/propose_fact> ;
    prov:generatedAtTime "…"^^xsd:dateTime ;
    lab15:confidence 0.9 ; lab15:risk "low" ;
    lab15:approvedBy "policy:auto(low)" .
```

Канонічне `store_after.ttl` не змінюється — це стейдж для подальшого review.

## 5. Аудит і метрики

`results/hitl_audit.jsonl` — по рядку на пропозицію: час, пропозиція,
результати перевірок, ризик і причини, рішення, хто схвалив, затримка
рев'ю, чи записано.

| Метрика | Значення |
|---|---|
| Усього пропозицій | 3 |
| Записано | 2 |
| Відхилено | 1 |
| Авто (low) | 1 |
| Людиною розглянуто | 2 |
| Частка схвалених | 0.6667 |
| Середня затримка рев'ю (демо) | 1000.07 мс |
| Розподіл ризику | low 1 / medium 1 / high 1 |

Затримка рев'ю в демо включає задану імітацію людського рішення
(1200 мс для H2, 800 мс для H3); у реальному UI це час відповіді людини,
а не властивість агента.

## 6. Обмеження

- Демо подає рішення людини заздалегідь; інтерактивний режим є
  (`--interactive`), але не використовувався для відтворюваності.
- SHACL-форма перевіряє структуру, а не істинність факту.
- Конфлікт виявляється лише для точного `(subject, predicate)`; семантичні
  синоніми предикатів не зводяться.
- Стейдж не мержиться з канонічним сховищем автоматично — потрібен
  окремий крок review/merge.
