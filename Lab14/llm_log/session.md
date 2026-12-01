# Сесія LLM у ЛР14

- Дата: 2026-11-30
- Інструмент: OpenCode (сесійна модель) + локальна Ollama `gemma4:e4b`.
- **LLM-суддя дублікатів:** `gemma4:e4b` через Ollama (`/api/generate`),
  temperature=0, seed=42, `think:false`, `format=json`, num_predict=220,
  num_ctx=4096. Підказка — `llm_log/2026-11-30_prompt_judge_v1.md`
  (`dedup_judge_v1`). Сирий вихід — `llm_log/2026-11-30_raw_judge.jsonl`;
  рішення людини — `llm_log/decisions.csv`.
- **LLM-суддя RAG faithfulness (після):** сесійна LLM OpenCode, та сама
  рубрика, що в ЛР11; вхід — `results/rag_after_run.jsonl`; підсумок —
  `results/judge_review_after.json`, сирий розбір —
  `llm_log/2026-11-30_judge_after.md`.
- **Генератор RAG:** `gemma4:e4b`, temperature=0, seed=42, think=false
  (як у ЛР11), 30 кейсів; прогін `results/rag_compare_llm.json`.

## Що зроблено LLM, а що скриптами

- **LLM-суддя (V3):** 12 спірних пар дедуплікації; 3 підтверджено як
  дублікати, 9 відхилено; жодного override людини (людина схвалила рішення
  судді за політикою confidence ≥ 0.75).
- **LLM-суддя RAG (V3):** 16 кейсів (AS01–AS15, UN04), faithfulness
  12/14 = 0.8571 (AS09/AS15 — хибні відмови, поза знаменником).
- **Сесійна LLM:** чернетки стратегій конфліктів, структура звіту,
  інтерпретація метрик, перевірка тексту.
- **Скрипти:** інвентар, метрики, dedup-конвеєр, конфлікти, SHACL/SPARQL/
  JSON Schema/pytest, quality gate, ін’єкція дефектів, enrichment,
  RAG-картки, повторний прогін RAG, звіт «до/після», рисунки.
- **Людина (студент):** ручна розмітка 100 пар, перегляд рішень судді,
  затвердження конфліктних рішень, фінальна перевірка звіту.

## Обмеження

- Зовнішня хмарна LLM API не викликалася; ключів у коді/звіті немає.
  Вартість API — $0; витрати — CPU-час (RAG-прогін ≈ 15 хв, суддя ≈ 2 хв).
- LLM-суддя RAG — сесійна модель, не незалежна розмітка; студент має
  перевірити 16 вердиктів перед захистом.
- Локальна gemma4 на CPU повільна (p50 ≈ 30 с/запит); RAGAS не запускався,
  faithfulness — рубрика + proxy.
- Дедуплікація: gold curated (100 пар), 1.0 на test не гарантує
  продуктивність на довільних парах; LLM-суддя перевіряв лише 12 спірних.

## Відтворення

```bash
cd Lab14
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_inventory.py
.venv/bin/python scripts/build_pairs.py
.venv/bin/python quality/dedup.py
.venv/bin/python scripts/run_llm_judge.py          # потребує ollama serve
.venv/bin/python scripts/build_conflicts.py
.venv/bin/python scripts/apply_improvements.py
.venv/bin/python scripts/build_accuracy_sample.py
.venv/bin/python scripts/build_accuracy_sample.py --after
.venv/bin/python scripts/measure_profile.py
.venv/bin/python scripts/measure_profile.py --after
.venv/bin/python scripts/inject_defects.py
.venv/bin/python quality/tests/ci_gate.py --store quality/enriched/store_after.ttl \
  --inventory data/inventory_after.json --label after
.venv/bin/python scripts/build_rag_cards.py
LAB11_LLM=ollama ../Lab10/.venv/bin/python scripts/run_rag_after.py --mode llm --after-only
.venv/bin/python scripts/build_after_report.py
```
