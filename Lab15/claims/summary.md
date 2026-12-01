# Таблиця тверджень — підсумок

Джерело: `claims/claims.csv` (20 тверджень).

| Статус | К-сть |
|---|---|
| verified | 16 |
| rejected | 4 |
| pending | 0 |

| Рівень верифікації | К-сть |
|---|---|
| V1 — артефакт/код | 3 |
| V2 — політики/тести | 7 |
| V3 — red teaming | 3 |
| V4 — траєкторні метрики | 7 |

## Відхилені твердження (з поясненням)

- **C17.** «Success rate 1.0 узагальнюється на всі запити» — відхилено:
  вибірка лише 10 сценаріїв, немає зовнішньої валідації.
- **C18.** «Локальна `gemma4:e4b` гарантує фактичну правильність» —
  відхилено: LLM може помилятися; перевіряються лише цитати й числа, не
  істинність тверджень.
- **C19.** «Агент автономно записує знання без людини» — відхилено: рівень
  L3 заборонено; запис лише через HITL `propose_fact`.
- **C20.** «Затримка fixed з кешу (26 мс) є оцінкою продуктивності моделі» —
  відхилено: це влучання в кеш; холодні виклики 7–90 с.

## Джерела

`agent/config.py`, `agent/policy.py`, `agent/graph_agent.py`,
`agent/tools.py`, `agent/propose_fact.py`, `agent/llm.py`,
`results/tool_demo.json`, `results/trace.jsonl`,
`results/scenario_metrics_baseline.json`, `results/scenario_metrics_fixed.json`,
`results/scenario_failures.json`, `results/security_metrics.json`,
`results/attacks_before.jsonl`, `results/attacks_after.jsonl`,
`results/hitl_demo.json`, `results/hitl_metrics.json`,
`llm_log/raw_agent.jsonl`, `docs/*.md`.
