# Підказка Методу Б v1

- Версія: `llm_extraction_v1`
- Модель: `gemma4:e4b` (локальна, Ollama)
- Параметри: temperature=0, seed=42, `think:false`, `format=json`, num_ctx=8192
- Дата: 2026-11-23

## Схема

Дозволені типи: `ROUTE, STOP, VEHICLE, AGENCY, EVENT, DELAY, DATASET, STREET,
NETWORK, TRIP, SCHEDULE, PASSENGER, PASSENGER_FLOW, INFRASTRUCTURE, FARE, TICKET`.
Дозволені відношення — див. `src/schema.py::RELATIONS`.

## Вихід

Лише JSON `{"triples":[...]}`; кожен триплет має `subject`, `subject_type`,
`relation`, `object`, `object_type`, `evidence`, `confidence`. `evidence` —
точна підстрока тексту; `subject`/`object` мають бути в `evidence`.

## Валідація

`src/extract_llm.py::validate_triples` перевіряє JSON, типи, відношення,
входження evidence у текст і subject/object в evidence. При помилці — до
2 повторів (усього 3 спроби) з коригувальним промптом.

## Сирий вихід

`llm_log/2026-11-23_raw_method_b.jsonl` — усі спроби, включно з помилками.
