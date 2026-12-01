# Результат 4. Семантичний шар

Версія `1.0`; власник: Невмержицький Максим, ФЕІ-46с (студент); перегляд: `2026-11-23`; статус: `active`.

## Метрики

| Метрика | Визначення | Формула | Одиниця | Власник | Джерела | Обмеження | Статус |
|---|---|---|---|---|---|---|---|
| `total_passengers` (Загальний пасажиропотік) | Сумарна кількість пасажирів, що зайшли в транспортні засоби, за вибраний зріз. | `SUM(passengers_boarded)` | пасажири | Відділ аналітики перевезень | fact_trip_stop.passengers_boarded | Не враховує пересадки як окремі поїздки; скасовані рейси дають 0. | active / 2026-11-23 |
| `total_revenue` (Виручка від перевезень) | Сумарна виручка від валідованих поїздок у вибраному зрізі. | `SUM(revenue_uah)` | грн | Фінансовий відділ перевізника | fact_trip_stop.revenue_uah | Синтетичний тариф (12 грн автобус, 10 грн електротранспорт); не є фінансовою звітністю. | active / 2026-11-23 |
| `avg_delay_minutes` (Середня затримка рейсу) | Середнє відхилення фактичного часу від розкладу на одне спостереження рейс–зупинка. | `AVG(delay_minutes)` | хвилини | Диспетчерська служба | fact_trip_stop.delay_minutes | Середнє по спостереженнях, а не по рейсах; не зважене за кількістю пасажирів. | active / 2026-11-23 |
| `on_time_rate` (Частка рейсів за розкладом) | Частка спостережень, де затримка не перевищує 3 хвилини і рейс не скасовано. | `100 * AVG(CASE WHEN on_time THEN 1 ELSE 0 END)` | % | Служба якості обслуговування | fact_trip_stop.on_time, fact_trip_stop.delay_minutes | Поріг 3 хв зафіксований для навчальної роботи; частка по спостереженнях, не по рейсах. | active / 2026-11-23 |
| `avg_load_factor` (Середня завантаженість) | Середня частка використаної місткості транспортного засобу. | `AVG(load_factor)` | частка 0..1 | Відділ планування рухомого складу | fact_trip_stop.load_factor, dim_vehicle.capacity | Не сумується; середнє по зупинках може занижувати пікове навантаження. | active / 2026-11-23 |
| `peak_delay_ratio` (Співвідношення затримки пік/не-пік) | У скільки разів середня затримка в пікові години більша за затримку поза піком. | `AVG(delay_minutes) FILTER (WHERE is_peak) / AVG(delay_minutes) FILTER (WHERE NOT is_peak)` | рази | Відділ аналітики перевезень | fact_trip_stop.delay_minutes, dim_time.is_peak | Залежить від визначення пікових смуг; не показує причин затримки. | active / 2026-11-23 |

## Генерація SQL за назвою метрики

Функція `semantic/metrics.py::build_sql(metric, group_by, filters, order_by, limit)` бере визначення з `semantic/metrics.yml` і додає лише потрібні join-и.

```python
from metrics import build_sql
sql = build_sql('total_passengers', group_by=['month', 'route_type'])
```

Приклад згенерованого SQL:

```sql
SELECT sum(f.passengers_boarded) AS value
FROM fact_trip_stop f
```

## Узгодженість результатів

| Метрика | Значення семантичного шару | Незалежний шлях | Результат |
|---|---:|---|---|
| `total_passengers` | 54624 | pandas_fact_sum = 54624; mart_daily_sum = 54624 | PASS |
| `avg_delay_minutes` | 6.5 | pandas_mean = 6.5 | PASS |
| `on_time_rate` | 26.5 | pandas_mean_pct = 26.5 | PASS |
| `peak_delay_ratio` | 1.99 | pandas_peak_over_off = 1.99 | PASS |

Узгоджено 4 з 4 метрик. Для `total_passengers` однаковий результат отримано двома шляхами: прямим агрегатом факту та сумою денного марту `mart_daily`; для `avg_delay_minutes`, `on_time_rate` і `peak_delay_ratio` — SQL-метрикою та pandas.

## Метадані

- Власник даних: Невмержицький Максим, ФЕІ-46с (студент).
- Стюард: Кафедра системного проєктування, ЛНУ ім. Івана Франка.
- Дата перегляду: 2026-11-23; статус: active.
- Джерела: `fact_trip_stop`, `dim_date`, `dim_time`, `dim_route`, `dim_stop`, `dim_vehicle`, `dim_taxonomy`, `mart_daily`.
- Сирі значення: `results/semantic_consistency.json`.
