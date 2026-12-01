# Реєстр тверджень ЛР16 — підсумок

Джерело: `claims/claims.csv` (37 тверджень).

## Частка підтверджених

| Статус | Кількість | Частка |
|---|---:|---:|
| verified | 35 | 0.9459 |
| rejected | 2 | 0.0541 |
| pending | 0 | 0.0000 |
| **разом** | **37** | **1.0000** |

## За рівнем верифікації

| Рівень | Що означає | Кількість |
|---|---|---:|
| V1 | перевірка файлу/скрипта (детерміновано) | 16 |
| V2 | перевірка шляху/графа (rdflib) | 4 |
| V3 | рецензент/людина або демо-запит | 3 |
| V4 | метрики, bootstrap, артефакти `results/*.json` | 14 |

## За типом

| Тип | Кількість |
|---|---:|
| факт | 34 |
| правило | 1 |
| гіпотеза | 2 |

## Відхилені твердження (не приховані)

| id | Твердження | Причина відхилення |
|---|---|---|
| C31 | «Гібрид завжди кращий за embedding» | embedding nDCG@10 = 0.1363 > hybrid RRF = 0.1042 |
| C32 | «Граф покриває всі 44 документи» | насправді 21 документ має твердження |

## Перелік джерел

- `data/interactions.jsonl`, `data/users.jsonl`, `data/cold_queries.jsonl`,
  `data/doc_embeddings.npz` — синтетичні дані та e5-вектори.
- `../Lab10/data/corpus.jsonl` — каталог документів.
- `../Lab13/data/graph_load.ttl` — граф знань і provenance.
- `../Lab14/quality/enriched/store_after.ttl` — статуси верифікації.
- `results/reco_metrics.json`, `results/eval_table.csv` — метрики.
- `results/cold_start.json`, `results/cold_start_examples.json` — холодний старт.
- `results/explanations.json` — пояснення й автоперевірка.
- `results/filter_counts.json`, `results/demo_session.json`,
  `results/demo_run.log`, `results/docker_build.log`, `results/docker_check.log`, `results/docker_cli.log`
  — фільтри й демонстратор (локальний і Docker).
- `llm_log/raw_paraphrase.jsonl`, `llm_log/cache/` — відповіді локальної LLM.
