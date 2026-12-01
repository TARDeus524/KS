# ЛР11 — Чат-бот на основі гібридного сховища (RAG + граф)

RAG-чат-бот із цитуванням і політикою «не знаю» (генератор — локальна
`gemma4:e4b` через Ollama), доповнений підграфом із графа знань ЛР9,
опублікований як REST API (FastAPI) і оцінений на тестовому наборі з
30 кейсів за метриками якості, безпеки та вартості; LLM-суддя (інша
модель) оцінює faithfulness за рубрикою.

## Вхідні артефакти попередніх робіт

- `Lab10/data/corpus.jsonl` — корпус (44 документи, 614 фрагментів);
- `Lab10/data/index_e5small.faiss(+meta)` — HNSW-індекс e5-small (613 чанків);
- `Lab10/eval/gold.jsonl` — золотий набір запитів;
- `Lab9/data/*.csv` — CSV-експорт графа Neo4j (169 вузлів, 285 зв'язків).

## Структура

```text
Lab11/
  README.md, requirements.txt
  src/       kb11.py (шляхи, патерни політики), retrieval.py (BM25+dense+RRF),
             rag.py (конвеєр, цитати, відмови), llm.py (Ollama: gemma4:e4b),
             graph_context.py (linking, підграф)
  api/       main.py (FastAPI: /, /ask, /health, /sources/{id}; ключі, ролі, ліміти),
             web/index.html (мінімальний веб-чат — GUI поверх /ask)
  prompts/   rag_v1.md (цитати [id], «не знаю», конфлікт джерел, injection)
  scripts/   build_eval.py, run_rag_demo.py, run_graph_comparison.py,
             smoke_api.py, run_eval.py, manual_review.py, run_optimization.py,
             build_docs.py
  eval/      rag_eval.jsonl (30 кейсів), conflict_overlay.jsonl, rag_eval_stats.json
  results/   answer_log.jsonl, rag_demo_summary.json, graph_comparison.{json,md},
             api_smoke.json, rag_metrics.json, rag_run.jsonl, judge_review.json,
             manual_review.json, optimization.json, optimization_run.jsonl
  docs/      graph_vs_text.md, api.md, rag_eval.md, rag_optimization.md
  claims/    claims.csv, summary.md
  llm_log/   session.md, eval_draft_prompt, judge_raw
```

## Відтворення

Вимоги: Python 3.12; залежності — `requirements.txt` (faiss-cpu,
sentence-transformers, rank_bm25, fastapi, uvicorn, httpx, pydantic);
для генерації — **Ollama з моделлю `gemma4:e4b`** (`ollama pull gemma4:e4b`;
temperature=0, seed=42, think вимкнено — див. `src/llm.py`). Перший запуск
завантажує `intfloat/multilingual-e5-small` з HF Hub (потрібна мережа або
кеш), далі — офлайн. Режим без LLM: `LAB11_LLM=extractive`.

```bash
cd Lab11
python3 -m venv .venv && . .venv/bin/pip install -r requirements.txt  # або venv з ЛР10

export PYTHONPATH=src:scripts HF_HUB_DISABLE_PROGRESS_BARS=1 TOKENIZERS_PARALLELISM=false

python scripts/build_eval.py             # R4: eval/rag_eval.jsonl (30 кейсів) + оверлей конфліктів
python scripts/run_rag_demo.py           # R1: демо 6 запитів, results/answer_log.jsonl
python scripts/run_graph_comparison.py   # R2: results/graph_comparison.{json,md} (~40 хв на CPU)
python scripts/smoke_api.py              # R3: results/api_smoke.json (extractive-режим, 13 перевірок)
python scripts/run_eval.py               # R4: results/rag_metrics.json, rag_run.jsonl (~30 хв)
python scripts/manual_review.py          # R4: results/manual_review.json (κ правило↔суддя)
python scripts/run_optimization.py       # R5: results/optimization.json (топ-5; «до» з R4)
python scripts/build_docs.py             # docs/*.md, claims/
```

API вручну: `uvicorn api.main:app --port 8000` — веб-чат на `http://127.0.0.1:8000/`
(ключі `reader-demo-key` / `internal-demo-key` або змінні `LAB11_API_KEY_READER` /
`LAB11_API_KEY_INTERNAL`), Swagger — `/docs`; роль `reader` бачить лише public,
роль `internal` — усе; ліміт 30 зап./хв (`LAB11_RATE_LIMIT_PER_MIN`). Увага: з
LLM-генерацією /ask на CPU відповідає ~30–90 с на запит.

## Фактичні результати

- **R1 (RAG + цитати).** Демо 6/6 запитів: відповідь, відмова «не знаю»,
  часове відхилення, відмова на injection, конфлікт двох джерел, відповідь
  з підграфом; валідність цитат 5/6 (D02 — модель процитувала неіснуючий
  id, валідатор це зловив); журнал з реальними токенами Ollama.
- **R2 (граф).** Entity linking + підграф (2 кроки, ≤30 вузлів): очікуваний
  триплет у контексті 10/10 питань проти 2/10 у суворого текстового
  критерію; блок підграфа ≈ 1.18 тис. токенів-оцінки (контекст подвоюється);
  на тлі LLM-генерації (~39 с на CPU) ціна linking мізерна (+0.25 с);
  твердження з підграфа несуть ID вузлів і тип зв'язку (пояснюваність).
- **R3 (API).** 3 ендпоінти; ролі reader/internal; pre-filter sensitivity
  на етапі пошуку; 13 smoke-перевірок — 200/401/403/404/422/429 усі OK.
- **R4 (метрики).** 30 кейсів: context recall 0.733 (топ-3), citation
  accuracy 0.733, citation ID validity 0.867, correct abstention 0.933,
  decision accuracy 0.933; p50/p95 = 33.9/80.9 с (CPU, gemma4); faithfulness
  за рубрикою (LLM-суддя) 0.8 (12/15) — усі 3 unfaithful випадки мали
  невалідні цитати; κ правило↔суддя = 0.25 (11/15); 6 провалів класифіковано
  (docs/rag_eval.md); human-мітки — перед здачею.
- **R5 (оптимізація).** Один фактор top_k 3→5: context recall 0.733→0.800,
  citation ID validity 0.867→1.0, але citation accuracy 0.733→0.667,
  decision accuracy 0.933→0.867 і p50 33.9→90.1 с → **зміна не окупається**;
  для цієї конфігурації топ-3 кращий.

## Обмеження (задокументовано)

- Генерація — локальна gemma4:e4b через Ollama (CPU: p50 ~34 с на запит,
  топ-5 ~90 с); зовнішня хмарна LLM API не викликалася (немає ключа,
  персональні ключі у коді/звіті заборонені). Протокол LLM-експерта —
  llm_log/session.md; суддя — сесійна модель OpenCode (інша, ніж генератор);
  human-мітки (κ суддя↔людина) студент заповнює перед здачею.
- Faithfulness proxy (дослівність) 0.077 — очікувано низький для парафразу;
  RAGAS не запускався.
- Конфліктні кейси — синтетичні фікстури (eval/conflict_overlay.jsonl,
  synthetic=true); rate limit — in-memory (multi-worker потребує Redis).
- Smoke-тести API виконано в extractive-режимі (перевіряються HTTP-контракти,
  не якість генерації).
