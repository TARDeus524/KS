# Журнал взаємодії з LLM — ЛР16

## Дата й середовище

- 2026-12-01, Львів.
- Локальна Ollama, модель `gemma4:e4b` (9.6 GB, `ollama list`).
- Асистент розробки: `opencode`, модель `deepseek-v4.1-flash`.

## Ролі LLM

| Роль | Модель | Що робила | Що перевірено людиною/скриптом |
|---|---|---|---|
| Перефразування пояснень | `gemma4:e4b` | переписувала речення зі шляху графа | автоперевірка сутностей `verify_explanation` |
| Асистент коду/тексту | `deepseek-v4.1-flash` | чернетки модулів, документації, LaTeX | запуск скриптів, тести, метрики |

## Параметри генерації

- `temperature=0`, `seed=42`, `think=false`, `num_predict=300`.
- Підказка: `llm_log/prompt_paraphrase_v1.md`.
- Кеш: `llm_log/cache/<sha256>.json`; сирі відповіді:
  `llm_log/raw_paraphrase.jsonl`.

## Що зроблено LLM, а що скриптами

| Артефакт | LLM | Скрипт |
|---|---|---|
| `data/interactions.jsonl` | ні | `scripts/build_interactions.py` (seed 42) |
| `data/doc_embeddings.npz` | ні (модель e5) | `reco/embeddings.py` |
| `results/reco_metrics.json` | ні | `scripts/run_eval.py` |
| `results/explanations.json` | перефразування 5 прикладів | `reco/explain.py` + `scripts/run_explain.py` |
| `results/demo_session.json` | ні | `scripts/run_demo.py` |
| `figures/*.png` | ні | `scripts/make_figures.py` |
| `docs/whitepaper.tex` | чернетка тексту | перевірено числами з `results/` |
| звіт `.tex` | чернетка тексту | перевірено збіркою й `pdftotext` |

## Рішення людини

1. Перефразування приймається лише після `verify_explanation().ok == true`;
   інакше — детермінований шаблон. У прогоні 2026-12-01 прийнято 5/5.
2. Перша спроба (без `think=false`) дала порожній `response`; це зафіксовано
   як помилка конфігурації, кеш видалено, підказка й параметри виправлені.
3. Гіпотезу «гібрид завжди кращий за embedding» відхилено за метриками
   (див. `claims/claims.csv`, C20).
4. Docker-образ зібрано з CPU-torch, `docker compose up -d` довів
   healthcheck до `healthy`, CLI виконав 3 запити; логи —
   `results/docker_check.log` і `results/docker_cli.log`.

## Обмеження

- LLM не генерує нових знань: лише перефразовує шлях; будь-яка нова
  сутність відхиляється.
- Локальна модель повільна: 17–21 с на перефраз у цьому прогоні.
- Числа в звіті й whitepaper не згенеровані LLM, а взяті з `results/*.json`.
