# ЛР16 — рекомендаційна система та фінальний демонстратор

Рекомендаційний модуль Domain Knowledge Hub (міська мобільність Львова)
на графі знань ЛР13/ЛР14 та embeddings ЛР10. Реалізовано popularity
baseline, графовий підхід, kNN на e5-small, гібридне ранжування (weighted і
RRF), фільтри якості/прав, пояснення зі шляху графа з автоперевіркою,
холодний старт, офлайн-оцінку з bootstrap-інтервалами, FastAPI-демонстратор,
CLI, Docker Compose і whitepaper.

## Вхідні артефакти Hub

- `../Lab10/data/corpus.jsonl` — 44 документи / 614 фрагментів (каталог).
- `../Lab13/data/graph_load.ttl` — 329 тверджень, 90 підписаних сутностей,
  21 документ із provenance.
- `../Lab14/quality/enriched/store_after.ttl` — статуси верифікації.
- `../Lab10/data/index_e5small.faiss` — сумісний e5-small (модель
  `intfloat/multilingual-e5-small`, кеш `data/doc_embeddings.npz`).

## Структура

```text
Lab16/
  reco/            config.py, data.py, embeddings.py, recsys.py, explain.py,
                   eval.py, engine.py, demo_api.py
  scripts/         build_interactions.py, run_eval.py, run_explain.py,
                   run_demo.py, cli_client.py, make_figures.py
  data/            interactions.jsonl, users.jsonl, cold_queries.jsonl,
                   doc_embeddings.npz
  results/         reco_metrics.json, eval_table.csv, cold_start.json,
                   explanations.json, cold_start_examples.json,
                   filter_counts.json, demo_session.json, demo_run.log,
                   docker_build.log, docker_check.log, docker_cli.log
  figures/         metrics_by_config.png, ndcg_bootstrap_ci.png,
                   coverage_novelty.png, cold_start.png,
                   explanation_check.png, filter_effect.png
  docs/            reco_design.md, reco_eval.md, cold_start.md,
                   demo_script.md, whitepaper.tex/pdf
  llm_log/         session.md, decisions.csv, raw_paraphrase.jsonl, cache/
  claims/          claims.csv, summary.md
  ui/              index.html (демо-UI)
  tests/           test_reco.py
  docker-compose.yml, Dockerfile, requirements.txt
```

## Передумови

- Python 3.12 з `numpy`, `fastapi`, `uvicorn`, `pydantic`, `rdflib`,
  `sentence-transformers`, `faiss-cpu`. У цьому репозиторії
  використовується готовий venv ЛР10:
  `../Lab10/.venv/bin/python` (Python 3.12.15, faiss 1.15.1,
  sentence-transformers 6.2.0).
- Локальна Ollama з моделлю `gemma4:e4b` — лише для перефразування
  пояснень; без неї працює детермінований шаблон.
- Docker + Docker Compose — для контейнерного запуску.

## Запуск з нуля (одна команда на крок)

```bash
cd Lab16
# 0) залежності (якщо немає готового venv)
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 1) синтетичні взаємодії (seed 42, 60+12 користувачів)
../Lab10/.venv/bin/python scripts/build_interactions.py

# 2) офлайн-оцінка + bootstrap + холодний старт
../Lab10/.venv/bin/python scripts/run_eval.py

# 3) пояснення (--live-llm для локальної gemma4:e4b) і холодний старт
../Lab10/.venv/bin/python scripts/run_explain.py --live-llm

# 4) демонстратор: піднімає API, виконує 5 запитів, пише лог
../Lab10/.venv/bin/python scripts/run_demo.py

# 5) рисунки
../Lab10/.venv/bin/python scripts/make_figures.py
```

`run_demo.py` — це і є «запуск однією командою»: він стартує
`uvicorn reco.demo_api:app`, чекає `/health`, виконує 5 сценаріїв (теплий
користувач, холодний користувач, «не знаю», атака, пояснення) і зберігає
`results/demo_run.log` та `results/demo_session.json`.

### Docker Compose

```bash
docker compose up --build          # API + UI на http://localhost:8016/
docker compose --profile demo run --rm cli   # CLI-клієнт
docker compose config              # перевірка конфігурації
```

> Образ `ks-lab16-hub:1.0` містить повний стек (CPU-torch +
> sentence-transformers), тому він великий. Образ зібрано, `docker compose
> up -d` підняв контейнер, healthcheck став `healthy`, а CLI-контейнер
> виконав 3 запити. Підтвердження: `results/docker_check.log` і
> `results/docker_cli.log`. Compose монтує артефакти Hub (`../Lab10/data`,
> `../Lab13/data`, `../Lab14/quality/enriched`) у ті самі шляхи, які
> очікує код.

## Змінні середовища

| Змінна | Призначення | Типово |
|---|---|---|
| `HUB_URL` | адреса API для `scripts/cli_client.py` | `http://localhost:8016` |
| `TOKENIZERS_PARALLELISM` | паралелізм токенізаторів | `false` |
| `HF_HUB_DISABLE_TELEMETRY` | телеметрія HF | `1` |

Ключів API немає; зовнішні хмарні сервіси не викликаються.

## Тестові дані

- `data/interactions.jsonl` — 741 синтетична взаємодія (seed 42).
- `data/users.jsonl` — 60 теплих + 12 холодних користувачів.
- `data/cold_queries.jsonl` — 12 запитів холодних користувачів із ground truth.
- `data/doc_embeddings.npz` — 44 × 384 e5-вектори.

Дані детерміновані: повторний `build_interactions.py` дає той самий файл.

## Тести

```bash
../Lab10/.venv/bin/python -m unittest discover -s tests -v
```

Перевіряються метрики (precision/recall/nDCG), фільтри, guard ін'єкцій,
автоперевірка пояснень і детермінованість split.

## Фактичні результати

- **R1 Модуль:** 3 підходи + 2 гібриди; фільтри `public/verified/fresh`
  (44→41→3→17); гібрид weighted (0.45/0.45/0.10) і RRF (k=60).
- **R2 Оцінка:** 60 користувачів, train 621 / test 120, 6 конфігурацій,
  5 метрик, 1000 bootstrap; найкращий — embedding
  (P@5=0.0600, R@5=0.1500, nDCG@10=0.1363, coverage=0.9545).
- **R3 Пояснення:** 5 прикладів зі шляху, 100/100 коректних, 100/100
  контрольних вигадок спіймано; холодний старт: новий користувач
  nDCG@10=0.6129–0.6730, новий документ hit@10=0.2632 (embedding).
- **R4 Демонстратор:** одно-командний запуск, 5 сценаріїв, «не знаю» й
  атака оброблені, UI + CLI + Docker Compose.
- **R5 Whitepaper:** `docs/whitepaper.pdf` (8–12 с.), 6 рисунків,
  AI Act/NIST, декларація ШІ, 12 джерел, додаток top-20 claims.

## Обмеження

- Взаємодії синтетичні; 120 тестових подій — мала вибірка.
- Граф покриває 21/44 документів; `verified` лишає 3 публічні документи.
- e5-косинус високий у вузькій області; «не знаю» додатково перевіряє
  збіг слів із назвами.
- Docker-образ збирається з CPU-torch (великий, кілька ГБ); перший запуск
  тягне e5-модель. Перевірено `docker compose up -d`, healthcheck і CLI
  (`results/docker_check.log`, `results/docker_cli.log`).
- Немає онлайн-навчання й реального зворотного зв'язку.

## Звіт і whitepaper

```bash
latexmk -xelatex -interaction=nonstopmode \
  СЗтУЗ_Лаб16_Невмержицький_Максим-ФЕІ46.tex
cd docs && latexmk -xelatex -interaction=nonstopmode whitepaper.tex
```
