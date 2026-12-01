# Claims ЛР10 — зведення

- Дата: 2026-11-10
- Усього тверджень: **19**
- verified: **16** (84.2 %)
- rejected: **3**
- pending: 0

## Відхилені твердження

| id | Твердження | Причина відхилення |
|---|---|---|
| C05 | Ієрархічне чанкування покращує пошук порівняно з headers | recall@5 0.50 проти 0.80 у headers при майже однаковому контексті (results/chunking_cmp.json) |
| C12 | Cross-encoder реранкінг підвищує recall@10 гібрида | recall@10 падає 0.9268 -> 0.9024; реранкер викидає релевантний чанк KW18 (results/final_eval.json, results/hybrid_examples.json) |
| C18 | MiniLM-L12-v2 придатна як основна модель для цього корпусу | recall@5 0.4878 — вдвічі нижче за e5-small і нижче за BM25 (results/index_cmp.json) |

## Джерела чисел

Числа в claims відповідають results/corpus_stats.json, results/gold_stats.json,
results/chunking_cmp.json, results/index_cmp.json, results/hybrid_examples.json,
results/final_eval.json, results/kappa.json станом на 2026-11-10.
