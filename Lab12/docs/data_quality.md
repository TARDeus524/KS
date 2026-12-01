# Звіт про якість даних ЛР12

Версія даних: `lab12-v1.0.0`; DuckDB 2.0.1; seed 42; джерело — `etl/generate_data.py`.

## Обсяги

| Таблиця | Рядків | Parquet |
|---|---:|---|
| `dim_date` | 60 | `dim_date.parquet` |
| `dim_time` | 288 | `dim_time.parquet` |
| `dim_route` | 12 | `dim_route.parquet` |
| `dim_stop` | 28 | `dim_stop.parquet` |
| `dim_vehicle` | 36 | `dim_vehicle.parquet` |
| `dim_taxonomy` | 59 | `dim_taxonomy.parquet` |
| `fact_trip_stop` | 2400 | `fact_trip_stop.parquet` |
| `mart_daily` | 180 | `mart_daily.parquet` |

## Перевірки якості

| ID | Перевірка | Очікування | Факт | Результат |
|---|---|---|---:|---|
| `C01_not_null_keys_and_measures` | NOT NULL у ключах і мірах | 0 | 0 | PASS |
| `C02_unique_fact_key` | Унікальність сурогатного ключа факту | 0 | 0 | PASS |
| `C03_fact_rows_ge_1000` | Щонайменше 1000 рядків факту | >=1000 | 2400 | PASS |
| `C04_passengers_non_negative` | Невід’ємна кількість пасажирів | 0 | 0 | PASS |
| `C05_revenue_non_negative` | Невід’ємна виручка | 0 | 0 | PASS |
| `C06_delay_range_0_120` | Затримка в діапазоні 0..120 хв | 0 | 0 | PASS |
| `C07_load_factor_0_1` | Завантаженість у діапазоні 0..1 | 0 | 0 | PASS |
| `C08_occupancy_le_capacity` | Заповненість не перевищує місткість ТЗ | 0 | 0 | PASS |
| `C09_on_time_flag_consistent` | Прапорець on_time узгоджений із затримкою ≤ 3 хв | 0 | 0 | PASS |
| `C10_no_orphan_keys` | Немає «сиріт» за 6 зовнішніми ключами | 0 | 0 | PASS |
| `C11_stop_scd_date_valid` | Дата факту входить у SCD-інтервал версії зупинки | 0 | 0 | PASS |
| `C12_route_vehicle_mode_match` | Тип маршруту збігається з типом ТЗ | 0 | 0 | PASS |
| `C13_cancelled_zero_measures` | Скасований рейс не має пасажирів і виручки | 0 | 0 | PASS |

Пройдено 13 з 13 перевірок. Сумарна кількість «сиріт»: 0 ({'date': 0, 'time': 0, 'route': 0, 'stop': 0, 'vehicle': 0, 'taxonomy': 0}).

## Версія та відтворення

- `data/_VERSION.json` — версія `lab12-v1.0.0`.
- `etl/generate_data.py` — генератор сирих CSV (seed=42).
- `etl/load.py` — DDL, завантаження, перевірки, експорт Parquet.
- `sql/ddl.sql` — зіркова схема з зовнішніми ключами.
