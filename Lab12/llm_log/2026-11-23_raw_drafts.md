# Сирий вихід LLM-сесії (чернетки, до верифікації)

Модель: `opencode/deepseek-v4.1-flash`; підказка: `2026-11-23_prompt_v1.md`;
temperature/seed: не задавалися (детермінізм — у скриптах, seed=42).

## 1. Зерно й питання (чернетка)

- Зерно: одне спостереження «рейс — зупинка — час» за день.
- Питання: пасажиропотік за місяцями/типами; затримки за районами й
  часовими смугами; punctuality у пік; класи подій і затримка; топ маршрутів;
  динаміка ковзного середнього; завантаженість година × день.

## 2. Схема (чернетка)

Виміри: date, time, route, stop, vehicle, taxonomy (IRI). Факт:
`passengers_boarded`, `passengers_alighted`, `delay_minutes`,
`travel_time_minutes`, `revenue_uah`, `occupancy`, `load_factor`, `on_time`,
`is_cancelled`. SCD2 для зупинки, SCD1 для маршруту.

## 3. SQL-чернетки (фрагменти)

```sql
-- ROLLUP
SELECT d.year, d.month, r.route_type, sum(f.passengers_boarded)
FROM fact_trip_stop f JOIN dim_date d USING(date_key)
JOIN dim_route r USING(route_key)
GROUP BY ROLLUP(d.year, d.month, r.route_type);

-- drill-down таксономії
SELECT p.label_uk, c.label_uk, count(*)
FROM fact_trip_stop f JOIN dim_taxonomy c USING(taxonomy_key)
JOIN dim_taxonomy p ON c.parent_id = p.taxonomy_id
WHERE p.taxonomy_id = 'Event' GROUP BY 1,2;
```

## 4. Семантичний шар (чернетка)

Метрики: total_passengers, total_revenue, avg_delay_minutes, on_time_rate,
avg_load_factor, peak_delay_ratio. Для кожної — визначення, формула, одиниця,
власник, джерела, обмеження.

## 5. Text-to-SQL (чернетка)

10 аналітичних питань + 3 зловмисні (DELETE, multi-statement, read_csv).
Захисти: AST лише SELECT, allowlist таблиць, read-only, LIMIT, timeout.

## 6. Панель і ризики (чернетка)

Візуалізації: місячний пасажиропотік, затримка за класами подій, on-time
пік/не-пік, 7-денне ковзне середнє, heatmap завантаженості.
Ризики: семантична неоднозначність; пропущені фільтри/заперечення;
небезпечний SQL і читання файлів; дрейф схеми; недетермінований top-N.

> Усі числа в чернетці відсутні навмисно — вони мають бути отримані
> скриптами з артефактів, а не згенеровані моделлю.
