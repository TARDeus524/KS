# Дані ЛР16 (синтетичні, seed 42)

Генератор: `scripts/build_interactions.py`. Повторний запуск дає той самий
набір файлів (детермінований `random.Random(42)`).

## `interactions.jsonl`

| Поле | Тип | Опис |
|---|---|---|
| `interaction_id` | string | `i00001…i00741` |
| `user_id` | string | `u001…u060` (теплі), `c001…c012` (холодні) |
| `doc_id` | string | один із 44 документів ЛР10 |
| `ts` | ISO datetime | час події; тест — 2026-11-26/27, train — 2026-11-01…24 |
| `dwell_seconds` | int | 25–280 |
| `event_type` | string | `view` або `save` |
| `source` | string | `synthetic-seed42` |

741 подія. Останні 2 події кожного теплого користувача за часом — тест;
решта — train. Шість документів (`COLD_DOCS` у `reco/eval.py`) не
трапляються в train.

## `users.jsonl`

72 користувачі: 60 `warm` і 12 `cold`; поля `primary_topic`,
`secondary_topic`, `role` (`public`/`internal`), `created_at`.

## `cold_queries.jsonl`

12 запитів холодних користувачів: `user_id`, `query`, `topic`,
`ground_truth` (3 документи).

## `doc_embeddings.npz`

`doc_ids` (44) і `matrix` (44 × 384, float32, L2-нормалізовані) —
`intfloat/multilingual-e5-small`, префікс `passage:`.

## Приватність

Персональних даних немає; всі ідентифікатори синтетичні. `internal` —
лише 3 документи ЛР5/СР3, які не є персональними даними.
