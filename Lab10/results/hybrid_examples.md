# Гібридний пошук: BM25 + dense + RRF + rerank (запитів: 20, seed 42)

| hit@5 | влучань | частка |
|---|---|---|
| bm25 | 19/20 | 0.95 |
| dense | 17/20 | 0.85 |
| hybrid | 20/20 | 1.00 |
| hybrid_rerank | 18/20 | 0.90 |

Середній час RRF: 23.45 мс; rerank (топ-30): 3271.91 мс.

## Перемоги гібриду

| qid | запит | bm25 | dense | hybrid | rerank | ранг rerank |
|---|---|---|---|---|---|---|
| PP14 | Якою була середня швидкість кінного трамвая у Львові? | True | False | True | True | 2 |
| KW18 | GTFS route_type ferry | True | False | True | False | - |
| KW15 | світлофор зворотний відлік | False | True | True | True | 2 |

## Поразка гібриду

- `KW18` — запит: «GTFS route_type ferry» (bm25_hit=True, dense_hit=False, rerank_hit=False).

## Prefilter за метаданими

- `KW16` GTFS arrival_time: шукаємо тільки в стандарті (type=standard): без фільтра типи топ-5: ['standard']; з фільтром типи: ['standard'], sensitivity: ['public']; hit@5: True.
- `MS02` 38 відношень: без internal не знайдеться, з фільтром — знайдеться: без фільтра типи топ-5: ['project_doc']; з фільтром типи: ['project_doc'], sensitivity: ['internal']; hit@5: True.
