# REST API ЛР11 (FastAPI)

Запуск: `uvicorn api.main:app --port 8000` (з кореня Lab11,
`PYTHONPATH=src:scripts`; інтерактивна документація — `/docs`).

## Веб-чат (GUI)

- `GET /` — мінімальний чат-інтерфейс (`api/web/index.html`, без нових
  залежностей): поле API-ключа, питання, top_k, перемикач with_graph;
  показує статус відповіді, валідність цитат, джерела з rrf-скорингом;
  клік на цитату підтягує метадані через `GET /sources/{id}`.
- Девіз-ключі: `reader-demo-key` / `internal-demo-key` (якщо змінні
  середовища LAB11_API_KEY_* не встановлені).

## Ендпоінти

| Метод | Шлях | Призначення |
|---|---|---|
| POST | /ask | питання → відповідь + джерела (валідовані цитати) |
| GET | /health | стан сервісу (розмір індексу, графа, ліміт) |
| GET | /sources/{fragment_id} | метадані джерела з перевіркою прав |

## Автентифікація та ролі

- Заголовок `X-API-Key`; ключі читаються зі змінних середовища
  `LAB11_API_KEY_READER`, `LAB11_API_KEY_INTERNAL`; якщо змінні не
  задані, діють девіз-значення `reader-demo-key` / `internal-demo-key`
  (тільки для локальної розробки).
- Роль `reader` — пошук лише по `sensitivity=public`; роль `internal` —
  public + internal. Pre-filter застосовується на етапі пошуку, тому
  внутрішні документи не потрапляють у контекст/цитати reader-а.
- `GET /sources/{id}` для internal-джерела під роллю reader → 403.

## Ліміти, валідація, коди помилок

- Rate limit: 30 запитів/хв на ключ (in-memory sliding window;
  поріг перевизначається `LAB11_RATE_LIMIT_PER_MIN`; у multi-worker
  розгортанні потрібен спільний сховище типу Redis).
- Генерація: локальна gemma4:e4b через Ollama (`LAB11_LLM=ollama`,
  дефолт); `LAB11_LLM=extractive` — детермінований fallback без LLM.
- Pydantic-валідація: `question` 5–500 символів, `top_k` 1–10,
  `with_graph` bool; порушення → 422.
- Коди: 200 OK; 401 невідомий ключ; 403 немає прав на джерело;
  404 джерела не існує; 422 помилка валідації; 429 rate limit.

## Приклади curl

```bash
export LAB11_API_KEY_READER='...'
curl -s -X POST http://127.0.0.1:8000/ask \
  -H "X-API-Key: $LAB11_API_KEY_READER" -H 'Content-Type: application/json' \
  -d '{"question": "штанговий струмоприймач", "top_k": 5}'

curl -s http://127.0.0.1:8000/health -H "X-API-Key: $LAB11_API_KEY_READER"
curl -s http://127.0.0.1:8000/sources/wiki_55fe3d4a6b_006_001 \
  -H "X-API-Key: $LAB11_API_KEY_READER"   # 200 (public)
curl -s http://127.0.0.1:8000/sources/synth_conflict_fare_a \
  -H "X-API-Key: $LAB11_API_KEY_READER"   # 403 (internal)
```

Smoke-прогін усіх кодів і ролей — `scripts/smoke_api.py` (у extractive-
режимі: smoke перевіряє HTTP-контракти, не якість генерації),
результати в `results/api_smoke.json`.