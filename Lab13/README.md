# ЛР13 — Видобування знань із текстів

Конвеєр витягу сутностей і відношень двома методами: правила/spaCy (Метод А)
та локальна LLM `gemma4:e4b` зі схемою, закритим словником, evidence і
повторами (Метод Б). Золотим набором слугують 150 тверджень у 20 документах
(rule-assisted розмітка + LLM-аудит), оцінювання — P/R/F1 на test, граф із
provenance у RDF/TTL і 6 асоціативних патернів.

## Вхідні дані

- 27 документів із корпусу ЛР10 (`../Lab10/data/corpus.jsonl`): 20 Wikipedia,
  2 проєктні документи ЛР5/СР3, 4 GTFS-стандарти, 1 довідковий документ;
  очищені від Markdown/таблиць і обрізані до 20 000 символів.
- Схема — `src/schema.py` + `data/extraction_schema.json` (16 типів сутностей,
  27 типів відношень).
- Золотий набір — `data/gold.jsonl` (150 тверджень, 20 документів, dev/test).

## Структура

```text
Lab13/
  README.md, requirements.txt
  data/       docs.jsonl, gold.jsonl, gold_stats.json, annotation_30.jsonl,
              annotator_a.jsonl, annotator_b.jsonl, graph_load.ttl,
              extraction_schema.json
  src/        schema.py, extract_rules.py, extract_llm.py, llm_client.py,
              eval_utils.py
  scripts/    build_docs.py, build_gold.py, build_annotation.py,
              run_method_a.py, run_method_b.py, run_annotator_b.py,
              run_eval.py, build_graph.py, find_patterns.py
  results/    method_a.jsonl, method_b.jsonl, method_a_tuning.json,
              method_b_meta.json, eval.json, errors.json, kappa.json,
              graph_proof.json, patterns.json
  docs/       extraction_schema.md, gold_card.md, extraction_eval.md,
              graph_provenance.md, patterns.md
  prompts/    llm_extraction_v1.md, annotation_v1.md
  llm_log/    session.md, raw_method_b.jsonl, decisions.csv
  claims/     claims.csv, summary.md
```

## Відтворення

```bash
cd Lab13
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 1) документи, золото, 30 тверджень для kappa
.venv/bin/python scripts/build_docs.py
.venv/bin/python scripts/build_gold.py
.venv/bin/python scripts/build_annotation.py

# 2) Метод А: тюнінг порогу лише на dev + прогін
.venv/bin/python scripts/run_method_a.py

# 3) Метод Б: локальна ollama gemma4:e4b (temperature=0, seed=42)
ollama serve &            # якщо сервер ще не запущений
.venv/bin/python scripts/run_method_b.py
.venv/bin/python scripts/run_annotator_b.py

# 4) оцінювання, граф, патерни
.venv/bin/python scripts/run_eval.py
.venv/bin/python scripts/build_graph.py
.venv/bin/python scripts/find_patterns.py

# 5) звіт
latexmk -xelatex -interaction=nonstopmode \
  СЗтУЗ_Лаб13_Невмержицький_Максим-ФЕІ46.tex
```

Метод Б обробляє одне вікно на документ (~900 символів, обране за
щільністю сутностей); на CPU це тривалий прогін (≈ 1–3 хв на документ). Сирий вихід і
помилки — `llm_log/raw_method_b.jsonl`; повторів до 2 (усього 3 спроби) з
коригувальним промптом.

## Обмеження

- Золото **rule-assisted**: воно побудоване з тих самих типів/лексики, що й
  Метод А, тому recall Методу А оптимістичний. Для контролю є 30 тверджень із
  незалежною LLM-розміткою та κ; студент має перевірити перед здачею.
- Метод Б на CPU повільний; локальна модель, зовнішня хмарна API не
  викликалася, вартість $0, але є витрати часу. На test Метод Б обробив
  5/8 документів і дав 5 валідних трійок, жодна не збіглася із золотом
  (F1 0.000); Метод А — F1 0.749. Це зафіксовано в `docs/extraction_eval.md`.
- Корпус — витяги з ЛР10; частина документів англомовні (GTFS), що впливає на
  витяг україномовних шаблонів.
