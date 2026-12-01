# ЛР12 — OLAP-куб на основі таксономії

Зіркова схема для міської мобільності Львова: синтетичний факт
«рейс–зупинка–час» (2400 рядків, seed=42), таксономія ЛР5/ЛР7 як вимір з IRI,
9 OLAP-запитів, семантичний шар із 6 метрик, захищений text-to-SQL baseline
та аналітична панель із 5 візуалізацій.

## Вхідні артефакти

- Таксономія ЛР5/ЛР7: `../Lab9/data/nodes_classes.csv` (59 валідних класів з
  IRI `https://knowledge.uni.lviv.ua/mobility#<Class>`; клас `NoEvent` —
  позначене синтетичне розширення).
- Синтетичні операційні дані — генеруються `etl/generate_data.py`
  (детерміновано, seed=42) у `data/raw/*.csv`.
- Версія даних: `lab12-v1.0.0` (`data/_VERSION.json`).

## Структура

```text
Lab12/
  README.md, requirements.txt
  docs/        star_design.md, data_quality.md, olap_results.md,
               semantic_layer.md, t2sql.md, dashboard.md, star_schema.png
  sql/         ddl.sql; olap/q01..q09*.sql
  etl/         generate_data.py (сирі CSV), load.py (DDL, ELT, якість, Parquet)
  semantic/    metrics.yml (6 метрик), metrics.py (build_sql)
  src/         t2sql.py (шаблони + AST-guard + read-only + timeout)
  scripts/     make_star_diagram.py, run_olap.py, run_semantic.py,
               run_t2sql.py, make_dashboard.py
  data/        raw/*.csv, warehouse.duckdb, *.parquet, _VERSION.json
  results/     load_report.json, olap_results.json, olap_verify.json,
               semantic_consistency.json, t2sql_eval.json, dashboard.json
  tests/       t2sql_questions.jsonl (вхід), t2sql.jsonl (результати)
  dashboard/   index.html, img/d1..d5*.png
  claims/      claims.csv, summary.md
  llm_log/     session.md, 2026-11-23_prompt_v1.md, raw_drafts.md, decisions.csv
```

## Відтворення з нуля

Вимоги: Python 3.12+ (перевірено на 3.14.6), DuckDB 2.0.1, pandas 3.1.1,
matplotlib 3.11.2, pyarrow 26.0.1, PyYAML 6.0.4, sqlglot 30.33.0.

```bash
cd Lab12
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/python etl/generate_data.py   # R1–R2: data/raw/*.csv (2400 фактів)
.venv/bin/python etl/load.py            # R2: DuckDB, 13 перевірок, data/*.parquet
.venv/bin/python scripts/make_star_diagram.py  # docs/star_schema.png
.venv/bin/python scripts/run_olap.py    # R3: results/olap_results.json, docs/olap_results.md
.venv/bin/python scripts/run_semantic.py # R4: results/semantic_consistency.json
.venv/bin/python scripts/run_t2sql.py   # R5: tests/t2sql.jsonl, results/t2sql_eval.json
.venv/bin/python scripts/make_dashboard.py # R5: dashboard/index.html + img/*
```

Перевірка звіту (xelatex):

```bash
latexmk -xelatex -interaction=nonstopmode \
  СЗтУЗ_Лаб12_Невмержицький_Максим-ФЕІ46.tex
```

## Фактичні результати

- **R1.** Зерно — trip-stop event; 6 вимірів (`dim_date`, `dim_time`,
  `dim_route`, `dim_stop` SCD2, `dim_vehicle`, `dim_taxonomy` з IRI); 8 мір
  (5 адитивних, 1 напівадитивна, 2 неадитивні + прапорець скасування).
- **R2.** 2400 рядків факту; 13/13 перевірок якості; 0 «сиріт»; 8 Parquet;
  версія `lab12-v1.0.0`.
- **R3.** 9 запитів: ROLLUP, CUBE, slice, dice, pivot, накопичення, ранг,
  7-денне ковзне середнє, drill-down `Event → підкласи`; 2/2 незалежні
  перевірки pandas.
- **R4.** 6 метрик з усіма полями; `build_sql` генерує SQL; 4/4 перевірки
  узгодженості (зокрема `total_passengers=54624` двома шляхами).
- **R5.** 13 питань text-to-SQL: правильних 7/10, безпечно 13/13;
  AST-блок для DELETE/multi-statement/`read_csv`; середня затримка 3.08 мс;
  панель — 5 візуалізацій з інтерпретаціями; 3 помилки проаналізовано.

## Обмеження

- Дані **синтетичні** (документований генератор), не реальна статистика
  перевезень; висновки ілюструють метод, а не стан міста.
- Text-to-SQL baseline — детерміновані шаблони, не LLM-генерація; зовнішня
  LLM API не викликалася. Помилки Q03/Q08/Q09 показують межі підходу.
- Таксономія містить синтетичне розширення `NoEvent` (`is_extension=true`).
