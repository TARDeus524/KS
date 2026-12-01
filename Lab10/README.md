# ЛР10 — Векторне сховище знань і семантичний пошук

Тема: побудова векторного сховища (chunking + ембединг + FAISS HNSW) і
гібридного пошуку (BM25 + dense + RRF + cross-encoder) по корпусу знань про
міську мобільність (Вікіпедія укр., GTFS reference, внутрішні документи
проєкту), з емпіричною оцінкою на gold-наборі запитів.

## Структура артефактів

```text
Lab10/
  README.md, requirements.txt
  data/            corpus.jsonl, corpus_docs.json, index_e5small.faiss(+meta),
                   index_minilm.faiss(+meta), raw/
  src/             kb10.py (константи, метрики), chunking.py, index.py, hybrid.py
  scripts/         build_corpus.py, build_gold.py, run_chunking_cmp.py,
                   run_index_cmp.py, run_hybrid_examples.py, run_final_eval.py,
                   record_kappa_labels.py, compute_kappa.py
  eval/            gold.jsonl, kappa_top10.json, annotator_A.jsonl, annotator_B.jsonl
  results/         corpus_stats.json, gold_stats.json, chunking_cmp.{json,md},
                   index_cmp.{json,md}, hybrid_examples.{json,md},
                   final_eval.{json,md}, kappa.json
  figures/         chunking_cmp.png, index_latency.png, hybrid_cmp.png, final_eval.png
  docs/            corpus_card.md, gold_card.md, kappa_card.md
  llm_log/         gold prompt/raw, kappa prompt/A/B raw, session.md
  claims/          claims.csv, summary.md
```

## Відтворення

```bash
cd Lab10
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export PYTHONPATH=src HF_HUB_DISABLE_PROGRESS_BARS=1

.venv/bin/python scripts/build_corpus.py        # R1: data/corpus.jsonl, corpus_stats.json
.venv/bin/python scripts/build_gold.py          # gold set: eval/gold.jsonl, gold_stats.json, gold_card.md
.venv/bin/python scripts/run_chunking_cmp.py    # R2: chunking_cmp.{json,md}, figures/chunking_cmp.png
.venv/bin/python scripts/run_index_cmp.py       # R3: index_cmp.{json,md}, figures/index_latency.png, data/index_*.faiss
.venv/bin/python scripts/run_hybrid_examples.py # R4: hybrid_examples.{json,md}, figures/hybrid_cmp.png
.venv/bin/python scripts/run_final_eval.py      # R5: final_eval.{json,md}, figures/final_eval.png, eval/kappa_top10.json
.venv/bin/python scripts/record_kappa_labels.py # мітки двох прогінів розмітки (LLM-суддя, задокументовано)
.venv/bin/python scripts/compute_kappa.py       # results/kappa.json, docs/kappa_card.md, llm_log raw-види
```

Перші запуски завантажують моделі з HF Hub (потрібна мережа або кеш
`~/.cache/huggingface`); подальші прогони працюють офлайн.

## Фактичні результати

### R1. Корпус

44 документи, 614 фрагментів: 521 encyclopedia, 46 standard, 47 project_doc;
567 public, 47 internal; середній фрагмент 769 знаків
(results/corpus_stats.json, docs/corpus_card.md).

### R2. Порівняння чанкування (10 запитів, seed 42, BM25, top-5)

| стратегія | чанків | recall@5 | контекст, знаків |
|---|---|---|---|
| fixed 400/80 | 1488 | 0.60 | 1924 |
| headers | 613 | **0.80** | 3435 |
| hierarchical | 742 | 0.50 | 3318 |

Обрано `headers` (структурні заголовки з corpus.jsonl).

### R3. Індекси FAISS HNSW (efConstruction=200, 613 чанків, 41 answerable)

| модель | recall@5 (M=16, efSearch=64) | p50 мс (efSearch=64) |
|---|---|---|
| intfloat/multilingual-e5-small | **0.7317** | 0.06 |
| paraphrase-multilingual-MiniLM-L12-v2 | 0.4878 | 0.06 |

M=16 кращий за M=32 для e5-small (0.7317 проти 0.7073). Видалення 5
документів: 165 чанків, rebuild до 448, витік 0/5; upsert 165 чанків
відновлює 613 і 5/5 якорних запитів (results/index_cmp.json). Індекси
збережено: data/index_e5small.faiss, data/index_minilm.faiss.

### R4. Гібридний пошук (20 answerable запитів, seed 42)

hits@5: bm25 19/20, dense 17/20, **hybrid 20/20**, hybrid+rerank 18/20.
Гібрид рятує PP14 і KW18 (dense промах) та KW15 (bm25 промах); rerank втрачає
KW18. Метадані-префільтр: type=standard не звужує пошук KW16 (ранг 1);
sensitivity=internal для MS02 повертає тільки project_doc і знаходить якір
(ранг 4) (results/hybrid_examples.json).

### R5. Фінальна оцінка (48 запитів, 41 answerable, unanswerable не оцінюються)

| конфігурація | recall@5 | recall@10 | MRR@10 | nDCG@10 | latency, мс |
|---|---|---|---|---|---|
| bm25 | 0.8293 | 0.8780 | 0.5841 | 0.6551 | 1.6 |
| dense | 0.7561 | 0.8293 | 0.6128 | 0.6596 | 24.3 |
| hybrid | 0.8780 | **0.9268** | 0.6854 | 0.7335 | 24.7 |
| hybrid+rerank | 0.8537 | 0.9024 | **0.6994** | **0.7528** | 3761.5 |

Узгодженість розмітки (10 запитів, 100 пар запит-фрагмент, топ-10 hybrid):
збіг 99/100, κ Коена = **0.9704**; обидва прогіни — LLM-суддя за фіксованою
інструкцією (обмеження зафіксовано в docs/kappa_card.md і llm_log/session.md).
Фрагмент-еталон gold у топ-10 завжди отримував мітку 1 від обох розмітників;
для PP04 і MS05 еталон у топ-10 не потрапив (провал recall@10 гібрида).

## Claims

19 тверджень: 16 verified (84.2 %), 3 rejected (ієрархічне чанкування,
підвищення recall@10 реранкером, MiniLM як основна модель) — claims/claims.csv,
claims/summary.md.

## Технічні зауваження

- Початкова назва reranker-моделі не існує на HF Hub; використано
  `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`.
- Латентність FAISS мірялась однопотоково (`faiss.omp_set_num_threads(1)`).
- Cross-encoder на CPU повільний (~3.8 с/запит на топ-30); для інтерактивного
  використання достатньо гібрида без реранку.
- Wikipedia API сильно лімітує запити (429), тому корпус зібрано з кешу
  `data/raw/`; повторне збирання з мережі може тривати довго.
- `IndexHNSWFlat` не підтримує `remove_ids`: видалення = tombstone + rebuild,
  upsert = повторне кодування + `add_chunks` (src/index.py).
- Якірна модель релевантності gold: фрагмент релевантний, якщо містить
  дослівний якір після нормалізації пробілів; повторного судження на кожному
  кроці оцінки немає.
