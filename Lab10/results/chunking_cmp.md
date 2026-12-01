# Порівняння стратегій чанкінгу (запуск 2026-11-10 11:08)

Retriever однаковий для всіх стратегій: BM25 (rank_bm25), топ-5.
Модель семантичного групування (hierarchical): `intfloat/multilingual-e5-small`; запити: KW04, KW01, KW09, KW18, KW15, PP03, PP12, PP02, MS09, MS02 (seed 42).

| Стратегія | чанків | ср. довж. чанка | recall@5 | ср. контекст, симв. | збірка, с |
|---|---|---|---|---|---|
| fixed | 1488 | 390 | 0.60 (6/10) | 1924 | 0.1 |
| headers | 613 | 770 | 0.80 (8/10) | 3435 | 0.0 |
| hierarchical | 742 | 636 | 0.50 (5/10) | 3318 | 69.6 |

**Найкраща**: `headers` — recall@5 0.80 при середньому контексті 3435 символів.

## По-запитне hit@5

| qid | тип | fixed | headers | hierarchical |
|---|---|---|---|---|
| KW04 | keyword | 0 | 0 | 0 |
| KW01 | keyword | 1 | 1 | 1 |
| KW09 | keyword | 1 | 1 | 1 |
| KW18 | keyword | 0 | 1 | 0 |
| KW15 | keyword | 0 | 0 | 0 |
| PP03 | paraphrase | 1 | 1 | 1 |
| PP12 | paraphrase | 1 | 1 | 1 |
| PP02 | paraphrase | 1 | 1 | 1 |
| MS09 | multi_step | 0 | 1 | 0 |
| MS02 | multi_step | 1 | 1 | 0 |
