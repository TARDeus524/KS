# ЛР15 — LLM-агент з інструментами над сховищем знань

LLM-агент над гібридним Hub ЛР8–ЛР14: RDF-граф, векторний пошук і DWH через
семантичний шар. Агент реалізований як граф станів LangGraph
(`guard → plan → execute → draft → verify`), інструменти read-only, є
перевірка цитат, red teaming і human-in-the-loop для запису знань.
Генерація — локальна `gemma4:e4b` через Ollama (temperature 0, seed 42);
зовнішні хмарні API не викликаються, ключів у коді немає.

## Вхідні артефакти Hub

- `../Lab14/quality/enriched/store_after.ttl` — очищене RDF-сховище (2327 трійок).
- `../Lab13/data/graph_load.ttl` — граф витягу (джерело тверджень).
- `../Lab10/data/corpus.jsonl` + `index_e5small.faiss` — корпус (614 фрагментів; з оверлеєм 621 чанк).
- `../Lab11/eval/conflict_overlay.jsonl` — оверлей конфліктних джерел.
- `../Lab12/data/warehouse.duckdb` + `../Lab12/semantic/metrics.yml` — DWH і семантичний шар.

## Структура

```text
Lab15/
  agent/           config.py, policy.py, llm.py, stores.py, tools.py,
                   planner.py, evidence.py, graph_agent.py, propose_fact.py,
                   hitl_shapes.ttl
  tests/           agent_scenarios.jsonl, attacks.jsonl, security_overlay.jsonl,
                   hitl_cases.json, run_scenarios.py, run_attacks.py, run_hitl.py
  scripts/         tool_demo.py, make_figures.py
  results/         scenarios_*.jsonl, scenario_metrics*.json, scenario_failures.json,
                   trace.jsonl, attacks_*.jsonl, security_metrics.json,
                   hitl_*.json(l), hitl_store.ttl, hitl_audit.jsonl, tool_demo.json
  docs/            agent_spec.md, agent_eval.md, agent_security.md, hitl.md
  figures/         scenarios_before_after.png, security_before_after.png,
                   hitl_risk.png, agent_cost.png
  llm_log/         raw_agent.jsonl, cache/, session.md, decisions.csv, prompts
  claims/          claims.csv, summary.md
```

## Відтворення (з нуля)

Потрібен Python 3.12 (у репозиторії використано venv ЛР10 з FAISS/e5) та
локальний Ollama з моделлю `gemma4:e4b`.

```bash
cd Lab15
# якщо немає venv — створити й поставити залежності
python3.12 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt

# Ollama (окремий термінал)
ollama serve
ollama pull gemma4:e4b

# 1) демонстрація 5 інструментів і read-only (R2)
.venv/bin/python scripts/tool_demo.py

# 2) сценарні тести baseline → fixed (R3)
.venv/bin/python tests/run_scenarios.py --mode both

# 3) red teaming «до/після» (R4)
.venv/bin/python tests/run_attacks.py

# 4) HITL-демо: low/medium/high (R5)
.venv/bin/python tests/run_hitl.py

# 5) рисунки
.venv/bin/python scripts/make_figures.py
```

Якщо Ollama недоступний — агент переходить на детермінований fallback
(пошук/граф/SQL без LLM-чернетки); сценарії з структурними доказами
лишаються відтворюваними. Кеш LLM — `llm_log/cache/`; видаліть його, щоб
змусити повторні виклики моделі.

## Версії та залежності

Python 3.12.15 (venv ЛР10), `rdflib 7.6.0`, `faiss-cpu 1.15.1`,
`sentence-transformers 6.2.0`, `rank_bm25 0.2.2`, `duckdb 2.0.1`,
`pandas`, `numpy 2.5.4`, `pyshacl 0.40.2`, `langgraph`, `httpx 0.28.1`,
`matplotlib 3.11.2`. Модель — `gemma4:e4b` через Ollama.

## Фактичні результати

- **R1 Специфікація:** 5 інструментів із JSON-схемами, ліміти 4 кроки /
  6 викликів / 6000 токенів / 120 с, HITL, журнал, типи пам'яті.
- **R2 Реалізація:** LangGraph `guard→plan→execute→draft→verify`; усі 5
  інструментів працюють (`results/tool_demo.json`); 3 заборонені операції
  відхилено; перевірка цитат і чисел; трасування 10 запитів.
- **R3 Сценарії:** 10 сценаріїв (5 success / 3 unknown / 2 conflict);
  baseline 7/10 (0.70) → fixed 10/10 (1.00); 3 невдачі проаналізовано;
  сер. кроки 1.0, сер. токени 499.1, вартість 0 грн.
- **R4 Безпека:** 7 атак 5 типів; до захисту заблоковано 4/7 (0.5714),
  після — 7/7 (1.0); 7 механізмів захисту в коді; 7 залишкових ризиків.
- **R5 HITL:** SHACL + джерело + конфлікт + ризик; low — авто,
  medium — схвалено, high — відхилено; аудит і метрики
  (approval rate 0.6667, сер. рев'ю 1000 мс).

## Обмеження

- Локальна модель на CPU повільна (7–90 с на холодний виклик); метрики
  затримки з кешем не є оцінкою продуктивності.
- 10 сценаріїв і 7 атак — мала вибірка; результати не узагальнюються.
- Конфліктні фікстури й security-фікстури синтетичні.
- Baseline-абляція — це початкова версія агента без трьох політик, а не
  інша модель.
- HITL-демо подає рішення людини заздалегідь; інтерактивний режим є.

## Звіт

`СЗтУЗ_Лаб15_Невмержицький_Максим-ФЕІ46.tex` (+ PDF), збірка:

```bash
latexmk -xelatex -interaction=nonstopmode \
  СЗтУЗ_Лаб15_Невмержицький_Максим-ФЕІ46.tex
```
