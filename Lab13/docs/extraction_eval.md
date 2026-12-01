# Результат 4. Оцінювання та аналіз помилок

Test: 63 золотих тверджень у 8 документах. Метод А налаштовано лише на dev (поріг обрано за dev F1); test не використовувався для налаштування.

## Загальні метрики

| Метод | Precision | Recall | F1 | TP | Прогнозів | Документів | Без цитати | Вартість/док |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A_rules_spacy | 0.598 | 1.000 | 0.749 | 61 | 175 | 8 | 0 | $0.00 |
| B_llm_schema | 0.000 | 0.000 | 0.000 | 0 | 5 | 5 | 0 | $0.00 |

## За типами відношень

| Відношення | A P | A R | A F1 | B P | B R | B F1 |
|---|---:|---:|---:|---:|---:|---:|
| AFFECTS_NETWORK | 0.600 | 1.000 | 0.750 | 0.000 | 0.000 | 0.000 |
| CAUSES_DELAY | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| DELAY_OF_TRIP | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| DESCRIBES | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| HAS_PART | 0.500 | 1.000 | 0.667 | 0.000 | 0.000 | 0.000 |
| HAS_SCHEDULE | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| LOCATED_ON | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| OPERATED_BY | 0.667 | 1.000 | 0.800 | 0.000 | 0.000 | 0.000 |
| PART_OF | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| PASSENGER_USES_VEHICLE | 0.909 | 1.000 | 0.952 | 0.000 | 0.000 | 0.000 |
| PASSENGER_WAITS_AT | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| SERVES_STOP | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| STOP_PART_OF_NETWORK | 0.250 | 1.000 | 0.400 | 0.000 | 0.000 | 0.000 |
| STOP_SERVED_BY_VEHICLE | 0.429 | 1.000 | 0.600 | 0.000 | 0.000 | 0.000 |
| USES_VEHICLE | 0.533 | 1.000 | 0.696 | 0.000 | 0.000 | 0.000 |
| VALID_ON | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

## Аналіз помилок (≥10)

| Метод | Тип | Категорія | Документ | Триплет | Пояснення |
|---|---|---|---|---|---|
| A_rules_spacy | FP | extra_false_positive | wiki_6296f09533 | Тролейбус → OPERATED_BY → ЛьвівЕлектротранс | триплет не входить у золотий набір; контекст не підтверджує відношення |
| A_rules_spacy | FP | extra_false_positive | wiki_6296f09533 | Пасажир → PASSENGER_USES_VEHICLE → Тролейбус | триплет не входить у золотий набір; контекст не підтверджує відношення |
| A_rules_spacy | FP | unsupported_hallucination | wiki_6296f09533 | Маршрут №1 → USES_VEHICLE → Тролейбус | evidence не містить subject/object |
| A_rules_spacy | FP | extra_false_positive | wiki_6296f09533 | Вокзал → STOP_SERVED_BY_VEHICLE → Тролейбус | триплет не входить у золотий набір; контекст не підтверджує відношення |
| A_rules_spacy | FP | extra_false_positive | wiki_6296f09533 | Богданівка → STOP_SERVED_BY_VEHICLE → Тролейбус | триплет не входить у золотий набір; контекст не підтверджує відношення |
| B_llm_schema | FP | extra_false_positive | wiki_6296f09533 | маршрут № 20 → SERVES_STOP → Університет | триплет не входить у золотий набір; контекст не підтверджує відношення |
| B_llm_schema | FP | extra_false_positive | wiki_55fe3d4a6b | В Україні → HAS_SCHEDULE → спеціальний дорожній знак | триплет не входить у золотий набір; контекст не підтверджує відношення |
| B_llm_schema | FP | unsupported_hallucination | wiki_55fe3d4a6b | рухомий склад → STOP_SERVED_BY_VEHICLE → тролейбусні депо | evidence не містить subject/object |
| B_llm_schema | FP | unsupported_hallucination | wiki_e302e9945f | Гельсінкі — Таллінн — Рига — Варшава — Львів — Бухарест — Софія — Салоніки — Афіни — Родос — Лод — Бейрут → SERVES_STOP → NETWORK | evidence не містить subject/object |
| B_llm_schema | FP | unsupported_hallucination | wiki_e302e9945f | Львів → LOCATED_ON → NETWORK | evidence не містить subject/object |
| B_llm_schema | FN | omission | lab5-task | Транспортна мережа → HAS_PART → Інфраструктура | золотий триплет не витягнуто |
| B_llm_schema | FN | omission | lab5-task | Затор → AFFECTS_NETWORK → Транспортна мережа | золотий триплет не витягнуто |
| B_llm_schema | FN | omission | lab5-task | Ремонт → AFFECTS_NETWORK → Транспортна мережа | золотий триплет не витягнуто |
| B_llm_schema | FN | omission | lab5-task | ДТП → AFFECTS_NETWORK → Транспортна мережа | золотий триплет не витягнуто |
| B_llm_schema | FN | omission | lab5-task | Маршрут №9 → SERVES_STOP → Вокзал | золотий триплет не витягнуто |

## Рекомендація

На test кращий **A_rules_spacy** (F1 0.749). Метод Б дав лише 0 правильних трійок (P/R/F1 = 0.000/0.000/0.000) і обробив 5/8 test-документів; валідатор відхилив більшість сирих відповідей через типи/напрямки. Рекомендація — **правила/spaCy** для цього корпусу; LLM варто застосовувати як верифікатор або після few-shot-покращення промпту, а не як основний екстрактор.

Машинні результати — `results/eval.json`, помилки — `results/errors.json`.
