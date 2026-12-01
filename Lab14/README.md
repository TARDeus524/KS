# ЛР14 — Якість, очищення та оцінювання сховища знань

Профіль якості сховища ЛР8–ЛР13, дедуплікація (entity resolution),
розв'язання суперечностей, автоматичні перевірки в CI та вимірювання
впливу очищення на RAG ЛР11. Дані й код детерміновані (seed=42); зовнішні
хмарні API не викликалися.

## Вхідні артефакти

- `../Lab8/data/kb.ttl` — RDF-сховище (1146 трійок, 52 індивіди, 62 класи).
- `../Lab12/data/*.parquet` — DWH (stops/routes/vehicles/taxonomy; SCD).
- `../Lab13/data/graph_load.ttl` — граф витягу (329 тверджень, 90 сутностей).
- `../Lab10/data/corpus.jsonl` + FAISS-індекс — корпус RAG (614 чанків).
- `../Lab11/eval/rag_eval.jsonl`, `results/rag_metrics.json` — тест RAG (30 кейсів).

## Структура

```text
Lab14/
  quality/        profile_baseline.md, metrics.json, after_report.md,
                  after_metrics.json, dedup.py, pairs_gold.csv,
                  dedup_results.json, merge_demo.json, conflicts.md,
                  conflicts.json, alternatives.ttl, decisions.csv,
                  shapes.ttl, tests/, ci/, enriched/
  scripts/        build_inventory.py, build_pairs.py, measure_profile.py,
                  build_accuracy_sample.py, run_llm_judge.py,
                  build_conflicts.py, apply_improvements.py,
                  inject_defects.py, build_rag_cards.py, run_rag_after.py,
                  build_after_report.py, make_figures.py
  data/           inventory.json, inventory_after.json, pairs_candidates.json,
                  rag_cards_after.json, rag_drop_ids.json, _VERSION.json
  results/        rag_compare_{extractive,llm}.json, rag_after_run.jsonl,
                  judge_review_after.json, rag_controlled_baseline.jsonl
  llm_log/        session.md, *_prompt_judge_v1.md, raw_judge.jsonl,
                  decisions.csv, 2026-11-30_judge_after.md
  claims/         claims.csv, summary.md
  docs/figures/   profile_dashboard.png, dedup_threshold.png,
                  ci_trend.png, rag_before_after.png
  .github/workflows/quality.yml (у корені репозиторію)
```

## Відтворення (з нуля)

```bash
cd Lab14
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
# опційно для RAG: .venv/bin/pip install -r requirements-rag.txt

.venv/bin/python scripts/build_inventory.py       # R1: інвентар 337 записів
.venv/bin/python scripts/build_pairs.py           # R2: 100 пар (dev50/test50)
.venv/bin/python quality/dedup.py                 # R2: кандидати, поріг, test, merge
.venv/bin/python scripts/run_llm_judge.py         # R2: 12 спірних пар (потрібен ollama serve)
.venv/bin/python scripts/build_conflicts.py       # R3: 9 конфліктів, 4 типи
.venv/bin/python scripts/build_accuracy_sample.py # R1: вибірка 30 фактів
.venv/bin/python scripts/apply_improvements.py    # R5: store_after + inventory_after
.venv/bin/python scripts/build_accuracy_sample.py --after
.venv/bin/python scripts/measure_profile.py       # R1: baseline 4/14
.venv/bin/python scripts/measure_profile.py --after   # R5: after 14/14
.venv/bin/python scripts/inject_defects.py        # R4: 3 дефекти → gate
.venv/bin/python quality/tests/ci_gate.py \
  --store quality/enriched/store_after.ttl \
  --inventory data/inventory_after.json --label after
.venv/bin/python scripts/build_rag_cards.py       # R5: 42 verified-картки
LAB11_LLM=ollama ../Lab10/.venv/bin/python scripts/run_rag_after.py --mode llm --after-only
.venv/bin/python scripts/build_after_report.py
.venv/bin/python scripts/make_figures.py
```

Якщо Ollama недоступний: `LAB11_LLM=extractive ... run_rag_after.py --mode extractive`
(контрольований прогін без генерації; метрики retrieval ті самі).

## Фактичні результати

- **R1. Профіль:** 14 метрик, 8 вимірів; baseline пройшов 4/14. Точність
  на 30 фактах 0.5333; дублікати тверджень 48.63%; сутностей 25.22%.
- **R2. Дедуплікація:** 100 пар (dev 50 / test 50, 56 поз. / 44 нег.);
  blocking recall 1.0; поріг 0.52 (лише dev); test P=1.0, R=1.0, F1=1.0.
  LLM-суддя на 12 спірних: 3 merge, 9 reject; злиття з provenance +
  `unmerge_demo`.
- **R3. Суперечності:** 9 конфліктів, 4 типи (логічні, значеннєві, часові,
  термінологічні); reasoner proof: 1 disjoint + 1 functional; альтернативи
  в `alternatives.ttl`; журнал із власником і датою.
- **R4. CI:** 17 перевірок (SHACL, 12 SPARQL-інваріантів, JSON Schema,
  pytest, метрики); baseline 13/17 → after 17/17; 3 навмисні дефекти
  виявлено (`quality/ci/defect_demo.json`).
- **R5. Після:** усі 14 метрик проходять; accuracy 0.5333 → 1.0;
  duplicate rate 0.4863 → 0.0. RAG: context recall 0.7333 → 0.7333,
  citation ID validity 0.8667 → 0.9333, faithfulness 0.8 → 0.8571,
  correct abstention 0.9333 → 0.9333, decision accuracy 0.9333 → 0.9,
  p50 33.9 → 30.1 с.

## Обмеження

- RAG — локальна `gemma4:e4b` на CPU; RAGAS не запускався, faithfulness —
  рубрика LLM-судді + proxy.
- Gold дедуплікації curated (100 пар); 1.0 на test не узагальнюється
  автоматично на довільні пари.
- After-сховище precision-oriented: 47 унікальних тверджень, з них 42
  verified; 5 unverified позначено й не використано в RAG-картках.
- Суддя після — сесійна LLM; студент має перевірити 16 вердиктів.

## Звіт

- `СЗтУЗ_Лаб14_Невмержицький_Максим-ФЕІ46.tex` (+ PDF), збірка:
  `latexmk -xelatex -interaction=nonstopmode <файл>.tex`.
