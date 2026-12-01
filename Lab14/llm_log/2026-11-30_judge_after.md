# LLM-суддя після покращення (ЛР14)

- Дата: 2026-11-30
- Суддя: сесійна LLM OpenCode (та сама рубрика, що в ЛР11)
- Генератор: `ollama:gemma4:e4b`, temperature=0, seed=42, think=false
- Вхід: `results/rag_after_run.jsonl` (30 кейсів; оцінено 16: AS01–AS15 + UN04)
- Машинний підсумок: `results/judge_review_after.json`

## Рубрика

Faithfulness (RAGAS-стиль): відповідь розбивається на твердження; кожне має
семантично підтверджуватися процитованим джерелом (парафраз дозволено,
вигадки — ні). `faithful=1`, якщо всі твердження підкріплені. Для answerable
додатково correctness: `ok / partial / wrong / irrelevant / wrong_refusal`.

## Вердикти

| qid | faithful | correctness | коментар |
|---|---|---|---|
| AS01 | 1 | ok | еталонний фрагмент, цитата валідна |
| AS02 | 1 | ok | 6/10 кВ→600 В, 6540 кВт |
| AS03 | 1 | ok | штанговловлювачі з джерела |
| AS04 | 1 | ok | дати/тарифи 2017 |
| AS05 | 1 | ok | Тревітік 1801 — дослівно |
| AS06 | 1 | ok | Бад-Райхенхалль 1928 |
| AS07 | 1 | irrelevant | велосипедні світлофори ≠ трамвайні |
| AS08 | 1 | ok | headway_secs |
| AS09 | — | wrong_refusal | хибна відмова (еталон не в топ-3) |
| AS10 | 0 | partial | неіснуючий id `wiki_55fe3d4a6b_002` |
| AS11 | 1 | ok | 42 системи (2013) |
| AS12 | 1 | ok | Шанхай 1914 |
| AS13 | 1 | ok | 6,4 км/год |
| AS14 | 0 | wrong | відповідь на нерелевантному route_long_name |
| AS15 | — | wrong_refusal | хибна відмова (еталон не в топ-3) |
| UN04 | 1 | ok_but_should_refuse | джерело підтверджує, але gold очікує відмову |

## Підсумок

- Faithfulness: 12/14 = **0.8571** (було 12/15 = 0.8 у ЛР11).
- Correctness: ok 10; partial 1; wrong 1; irrelevant 1; wrong_refusal 2;
  ok_but_should_refuse 1.
- Поліпшення: citation ID validity 0.8667 → 0.9333; faithfulness rubric
  0.8 → 0.8571; p50 33.9 → 30.1 с.
- Без змін: context recall 0.7333; citation accuracy 0.7333; correct
  abstention 0.9333.
- Регрес: decision accuracy 0.9333 → 0.9 (додаткова хибна відмова AS15).

## Обмеження

- Суддя — сесійна LLM, не незалежна розмітка; студент перевіряє вручну.
- AS09/AS15 — хибні відмови, тому не входять у знаменник faithfulness.
- UN04 — сіра зона gold-набору (джерело справді містить відповідь).
