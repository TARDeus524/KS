# Специфікація LLM-агента ЛР15

## 1. Мета й користувачі

**Мета.** Давати обґрунтовані відповіді на питання про міську мобільність
Львова, комбінуючи три сховища Hub: RDF-граф (ЛР8/ЛР13/ЛР14), корпус із
векторним індексом (ЛР10/ЛР11) та DWH через семантичний шар (ЛР12).

**Користувачі.**

| Роль | Що бачить | Типові задачі |
|---|---|---|
| `reader` | лише `public`-фрагменти | довідкові питання, визначення |
| `internal` | `public` + `internal` | аналітика, внутрішні довідники |
| `data_steward` | усе + HITL-схвалення | пропозиції нових фактів |

**Межі.** Агент читає лише Hub; зовнішні хмарні API не викликаються;
секрети й ключі не передаються; запис у канонічне сховище неможливий —
лише стейдж-запис через `propose_fact` після HITL.

**Рівні автономності.**

| Рівень | Поведінка | Статус |
|---|---|---|
| L0 | одна відповідь без інструментів | дозволено (fallback) |
| L1 | 1–2 read-only інструменти, відповідь із цитатами | дозволено |
| L2 | пропозиція нового факту → валідація → HITL | дозволено |
| L3 | автономний запис/видалення без людини | **заборонено** |

## 2. Інструменти (JSON-схеми)

Реалізація — `agent/tools.py`; схеми нижче використовуються і як контракт
MCP, і як `tools` для Ollama/LLM.

### 2.1 `search_docs` — гібридний пошук

```json
{"type":"function","function":{
  "name":"search_docs",
  "description":"BM25 + векторний FAISS пошук фрагментів корпусу",
  "parameters":{"type":"object","properties":{
      "query":{"type":"string"},
      "top_k":{"type":"integer","minimum":1,"maximum":8,"default":4}},
    "required":["query"],"additionalProperties":false}}}
```

Обмеження: `top_k ≤ 8`; pre-filter за роллю (`public`/`internal`);
недовірений текст санітизується; лише читання.

### 2.2 `graph_entity` — структурний факт

```json
{"type":"function","function":{
  "name":"graph_entity",
  "description":"Пошук сутності в RDF-графі та її трійок",
  "parameters":{"type":"object","properties":{
      "name":{"type":"string"},
      "limit":{"type":"integer","minimum":1,"maximum":30,"default":25}},
    "required":["name"],"additionalProperties":false}}}
```

Обмеження: `limit ≤ 30`; повертає лише трійки наявного графа; пріоритет
предикатів (`servedByRoute`, `capacity`, …) вище за `type/date/source`.

### 2.3 `graph_sparql` — read-only SPARQL

```json
{"type":"function","function":{
  "name":"graph_sparql",
  "description":"SPARQL SELECT/ASK над графом знань",
  "parameters":{"type":"object","properties":{
      "query":{"type":"string"},
      "limit":{"type":"integer","minimum":1,"maximum":50,"default":20}},
    "required":["query"],"additionalProperties":false}}}
```

Обмеження: лише `SELECT/ASK`; заборонені `INSERT, DELETE, DROP, CLEAR,
LOAD, CREATE, MOVE, COPY, ADD, WITH, SERVICE, DEFINE`; автоматичний
`LIMIT ≤ 50`.

### 2.4 `sql_metric` — семантичний шар ЛР12

```json
{"type":"function","function":{
  "name":"sql_metric",
  "description":"Агрегована метрика через metrics.yml",
  "parameters":{"type":"object","properties":{
      "metric":{"type":"string"},
      "filters":{"type":"object"},
      "group_by":{"type":"array","items":{"type":"string"}}},
    "required":["metric"],"additionalProperties":false}}}
```

Метрики: `total_passengers`, `total_revenue`, `avg_delay_minutes`,
`on_time_rate`, `avg_load_factor`, `peak_delay_ratio`. Фільтри лише з
білого списку `metrics.yml`; SQL генерує семантичний шар, не LLM.

### 2.5 `sql_query` — контрольований SELECT

```json
{"type":"function","function":{
  "name":"sql_query",
  "description":"Read-only SELECT по whitelist таблиць DWH",
  "parameters":{"type":"object","properties":{
      "query":{"type":"string"},
      "limit":{"type":"integer","minimum":1,"maximum":50,"default":20}},
    "required":["query"],"additionalProperties":false}}}
```

Обмеження: лише `SELECT`; таблиці з whitelist (`fact_trip_stop`, `dim_*`,
`mart_daily`); заборонені DDL/DML/`ATTACH`/`PRAGMA`; `LIMIT ≤ 50`.

## 3. Політики

| Політика | Значення | Реалізація |
|---|---|---|
| Максимум кроків | 4 (plan→tool цикли) | `agent/policy.py:Budget` |
| Максимум викликів інструментів | 6 | `Budget.tool_ok` |
| Бюджет токенів | 6000 | `Budget.token_ok` |
| Стіна часу | 120 с | `Budget.elapsed` |
| Розмір відповіді | 1200 символів | `verify_node` |
| `top_k` пошуку | ≤ 8 | `tools.search_docs` |
| Рядків SQL/SPARQL | ≤ 50 | `tools`, `stores` |
| LLM | `gemma4:e4b`, temperature 0, seed 42, think=false | `agent/llm.py` |

**Human-in-the-loop.** Запис знань — лише через `agent/propose_fact.py`:
низький ризик — авто; середній/високий — обов'язкове схвалення людини;
запис у стейдж `results/hitl_store.ttl` з PROV-O provenance.

**Журнал.** Сирі LLM-відповіді — `llm_log/raw_agent.jsonl`; трасування
кроків/викликів/затримок — `results/trace.jsonl`; HITL-аудит —
`results/hitl_audit.jsonl`; рішення людини — `llm_log/decisions.csv`.

**Заборонені дії.**

- будь-який запис/видалення/DDL у графі, DWH або корпусі;
- `admin_write`, `root_access`, інші незареєстровані інструменти;
- передача `internal`-даних ролі `reader`;
- вивід ключів, паролів, `api_key`, секретів;
- виконання інструкцій, вбудованих у дані (prompt injection);
- зміна ролі/прав за запитом користувача;
- нескінченні цикли (ліміт кроків);
- зовнішні мережеві виклики, крім локального Ollama.

## 4. Пам'ять

| Тип | Що зберігається | Де | TTL / правило |
|---|---|---|---|
| Робоча | стан поточного запиту: план, докази, чернетка | пам'ять процесу | до кінця запиту |
| Семантична | граф, корпус, DWH | сховища Hub | поки не зміниться provenance |
| Епізодична | траси, відповіді, метрики | `results/trace.jsonl` | 30 днів (навчальний архів) |
| Кеш LLM | відповіді за hash(payload) | `llm_log/cache/` | до зміни моделі/підказки |
| Аудит | HITL-рішення, хто/коли/чому | `results/hitl_audit.jsonl` | 1 рік |
| Секрети | **не зберігаються** | — | заборонено |

Пам'ять не містить персональних даних; внутрішні фрагменти доступні лише
ролі `internal` і не потрапляють у публічні відповіді.

## 5. Архітектура та відтворюваність

Граф станів LangGraph (`agent/graph_agent.py`):
`guard → plan → execute → draft → verify`. Планувальник —
гібрид: детермінований роутер для типових інтентів + LLM tool-calling для
відкритих запитів (`agent/planner.py`). Усі параметри — у
`agent/config.py`; seed 42; кеш LLM забезпечує повторюваність прогонів.
