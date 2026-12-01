# Результат 3. OLAP-запити

Усі запити виконано на `data/warehouse.duckdb` (DuckDB); повні результати — `results/olap_results.json`. Для кожного наведено бізнес-питання, SQL, результат та інтерпретацію.

Незалежна перевірка pandas: **2/2** результатів підтверджено (`results/olap_verify.json`).

## 1. ROLLUP: місяць × тип транспорту

**Бізнес-питання:** BQ1. Як змінюється пасажиропотік, виручка й затримка за місяцями та типами транспорту?

```sql
-- BQ1: пасажиропотік, середня затримка й виручка за місяцями та типами транспорту.
-- Конструкція: ROLLUP (ієрархія рік -> місяць -> тип транспорту).
SELECT d.year,
       d.month,
       d.month_name,
       r.route_type,
       sum(f.passengers_boarded)              AS passengers,
       round(avg(f.delay_minutes), 2)         AS avg_delay_min,
       round(sum(f.revenue_uah), 2)           AS revenue_uah
FROM fact_trip_stop f
JOIN dim_date  d USING (date_key)
JOIN dim_route r USING (route_key)
GROUP BY ROLLUP (d.year, d.month, d.month_name, r.route_type)
ORDER BY d.year NULLS LAST, d.month NULLS LAST, r.route_type NULLS LAST;
```

| year | month | month_name | route_type | passengers | avg_delay_min | revenue_uah |
|---|---|---|---|---|---|---|
| 2 026 | 9 | вересень | bus | 11 588 | 6.32 | 139 056 |
| 2 026 | 9 | вересень | tram | 6 375 | 6.83 | 63 750 |
| 2 026 | 9 | вересень | trolleybus | 9 204 | 6.28 | 92 040 |
| 2 026 | 9 | — | — | 27 167 | 6.43 | 294 846 |
| 2 026 | 9 | вересень | — | 27 167 | 6.43 | 294 846 |
| 2 026 | 10 | жовтень | bus | 11 594 | 6.41 | 139 128 |
| 2 026 | 10 | жовтень | tram | 6 679 | 6.88 | 66 790 |
| 2 026 | 10 | жовтень | trolleybus | 9 184 | 6.55 | 91 840 |
| 2 026 | 10 | — | — | 27 457 | 6.57 | 297 758 |
| 2 026 | 10 | жовтень | — | 27 457 | 6.57 | 297 758 |
| 2 026 | — | — | — | 54 624 | 6.50 | 592 604 |
| — | — | — | — | 54 624 | 6.50 | 592 604 |

**Інтерпретація.** Деталізовані рядки дають 27167 пасажирів за вересень і 27457 за жовтень; найвища середня затримка — 6.88 хв у «жовтень / tram». Підсумкові рядки ROLLUP з `NULL` показують агрегати вищого рівня й не дублюють деталі.

## 2. CUBE: район × часова смуга

**Бізнес-питання:** BQ2. Де (район × часова смуга) найбільші середні затримки?

```sql
-- BQ2: середня затримка й пасажири за районами та часовими смугами.
-- Конструкція: CUBE (район x часова смуга), разом з підсумками ALL.
SELECT coalesce(s.district, 'ALL')        AS district,
       coalesce(t.time_band, 'ALL')       AS time_band,
       round(avg(f.delay_minutes), 2)     AS avg_delay_min,
       sum(f.passengers_boarded)          AS passengers,
       count(*)                           AS observations
FROM fact_trip_stop f
JOIN dim_stop s USING (stop_key)
JOIN dim_time t USING (time_key)
GROUP BY CUBE (s.district, t.time_band)
ORDER BY district, time_band;
```

| district | time_band | avg_delay_min | passengers | observations |
|---|---|---|---|---|
| ALL | ALL | 6.50 | 54 624 | 2400 |
| ALL | night | 3.91 | 5 222 | 600 |
| ALL | offpeak | 4.78 | 11 700 | 600 |
| ALL | peak_am | 8.18 | 18 189 | 600 |
| ALL | peak_pm | 9.12 | 19 513 | 600 |
| Галицький | ALL | 6.49 | 11 828 | 530 |
| Галицький | night | 3.82 | 1 142 | 129 |
| Галицький | offpeak | 4.73 | 2 490 | 133 |
| Галицький | peak_am | 7.84 | 3 852 | 130 |
| Галицький | peak_pm | 9.41 | 4 344 | 138 |
| Залізничний | ALL | 6.61 | 6 529 | 281 |
| Залізничний | night | 4.22 | 580 | 70 |
| Залізничний | offpeak | 4.84 | 1 461 | 70 |
| Залізничний | peak_am | 8.33 | 2 085 | 70 |
| Залізничний | peak_pm | 9.04 | 2 403 | 71 |
| Личаківський | ALL | 6.51 | 9 934 | 426 |
| Личаківський | night | 4.03 | 915 | 102 |
| Личаківський | offpeak | 4.85 | 2 163 | 112 |
| Личаківський | peak_am | 8.42 | 3 148 | 101 |
| Личаківський | peak_pm | 8.71 | 3 708 | 111 |
| Сихівський | ALL | 6.29 | 5 973 | 274 |
| Сихівський | night | 3.60 | 642 | 80 |
| Сихівський | offpeak | 4.78 | 1 204 | 61 |
| Сихівський | peak_am | 8.13 | 1 930 | 66 |
| Сихівський | peak_pm | 9.05 | 2 197 | 67 |
| Франківський | ALL | 6.57 | 11 141 | 480 |
| Франківський | night | 3.95 | 1 103 | 119 |
| Франківський | offpeak | 5.14 | 2 300 | 119 |
| Франківський | peak_am | 8.12 | 4 029 | 130 |
| Франківський | peak_pm | 9.08 | 3 709 | 112 |
| Шевченківський | ALL | 6.48 | 9 219 | 409 |
| Шевченківський | night | 3.91 | 840 | 100 |
| Шевченківський | offpeak | 4.32 | 2 082 | 105 |
| Шевченківський | peak_am | 8.37 | 3 145 | 103 |
| Шевченківський | peak_pm | 9.33 | 3 152 | 101 |

**Інтерпретація.** Найгірша клітинка — Галицький / peak_pm: 9.41 хв. CUBE додає підсумки по районах, смугах і загальний рядок ALL/ALL (54624 пасажирів, 6.50 хв).

## 3. Slice: пікові робочі дні вересня

**Бізнес-питання:** BQ3. Які маршрути в пікові години робочих днів вересня мають найбільшу затримку?

```sql
-- BQ3: slice — пікові години робочих днів вересня; топ-5 маршрутів за затримкою.
-- Конструкція: slice двома предикатами (період + is_peak) і NOT is_weekend.
SELECT r.route_label,
       r.route_type,
       count(*)                           AS observations,
       round(avg(f.delay_minutes), 2)     AS avg_delay_min,
       sum(f.passengers_boarded)          AS passengers
FROM fact_trip_stop f
JOIN dim_date d USING (date_key)
JOIN dim_time t USING (time_key)
JOIN dim_route r USING (route_key)
WHERE d.date BETWEEN DATE '2026-09-01' AND DATE '2026-09-30'
  AND NOT d.is_weekend
  AND t.is_peak
GROUP BY r.route_label, r.route_type
ORDER BY avg_delay_min DESC
LIMIT 5;
```

| route_label | route_type | observations | avg_delay_min | passengers |
|---|---|---|---|---|
| Тролейбус №30 | trolleybus | 36 | 10.91 | 1 158 |
| Трамвай №8 | tram | 50 | 9.25 | 1 590 |
| Автобус №41 | bus | 32 | 9.12 | 1 045 |
| Автобус №53 | bus | 46 | 8.81 | 1 407 |
| Автобус №25 | bus | 29 | 8.49 | 885 |

**Інтерпретація.** Після slice (вересень, робочі дні, is_peak) лідер за затримкою — «Тролейбус №30» (10.91 хв на 36 спостереженнях). Slice звужує куб до релевантного зрізу, не змінюючи зерно.

## 4. Dice: транспорт × райони × класи подій

**Бізнес-питання:** BQ4. Як затримка залежить від району, типу транспорту й класу події (затор/ремонт)?

```sql
-- BQ4: dice — автобуси й трамваї, пікові смуги, три райони, події затор/ремонт.
-- Конструкція: dice (три незалежні множини значень у WHERE).
SELECT s.district,
       r.route_type,
       x.label_uk                         AS event_class,
       count(*)                           AS observations,
       round(avg(f.delay_minutes), 2)     AS avg_delay_min,
       sum(f.passengers_boarded)          AS passengers
FROM fact_trip_stop f
JOIN dim_stop s USING (stop_key)
JOIN dim_route r USING (route_key)
JOIN dim_time t USING (time_key)
JOIN dim_taxonomy x USING (taxonomy_key)
WHERE r.route_type IN ('bus', 'tram')
  AND t.time_band IN ('peak_am', 'peak_pm')
  AND s.district IN ('Галицький', 'Сихівський', 'Залізничний')
  AND x.taxonomy_id IN ('Congestion', 'Roadwork')
GROUP BY s.district, r.route_type, x.label_uk
ORDER BY avg_delay_min DESC;
```

| district | route_type | event_class | observations | avg_delay_min | passengers |
|---|---|---|---|---|---|
| Залізничний | tram | Затор | 5 | 16.44 | 108 |
| Галицький | bus | Затор | 18 | 15.75 | 509 |
| Сихівський | bus | Затор | 8 | 15.19 | 236 |
| Галицький | tram | Затор | 13 | 14.43 | 434 |
| Сихівський | tram | Затор | 2 | 14.35 | 54 |
| Залізничний | bus | Затор | 7 | 13.60 | 220 |
| Сихівський | bus | Ремонт дороги | 5 | 12.02 | 124 |
| Галицький | tram | Ремонт дороги | 3 | 11.63 | 100 |
| Залізничний | bus | Ремонт дороги | 5 | 10.84 | 121 |
| Галицький | bus | Ремонт дороги | 7 | 10.37 | 215 |
| Залізничний | tram | Ремонт дороги | 6 | 9.42 | 148 |
| Сихівський | tram | Ремонт дороги | 2 | 9.15 | 47 |

**Інтерпретація.** Dice по трьох осях (тип транспорту, район, клас події) показує максимум у Залізничний / tram / «Затор» — 16.44 хв. Затори дають вищу затримку, ніж ремонти, у всіх показаних районах.

## 5. Pivot: місяці × типи транспорту

**Бізнес-питання:** BQ1. Скільки пасажирів перевіз кожен тип транспорту за місяць?

```sql
-- BQ1 (pivot): пасажири за місяцями, стовпці — типи транспорту.
-- Конструкція: умовні агрегати (PIVOT у явному вигляді).
SELECT d.month,
       d.month_name,
       sum(f.passengers_boarded) FILTER (WHERE r.route_type = 'bus')        AS bus,
       sum(f.passengers_boarded) FILTER (WHERE r.route_type = 'tram')       AS tram,
       sum(f.passengers_boarded) FILTER (WHERE r.route_type = 'trolleybus') AS trolleybus,
       sum(f.passengers_boarded)                                            AS total
FROM fact_trip_stop f
JOIN dim_date  d USING (date_key)
JOIN dim_route r USING (route_key)
GROUP BY d.month, d.month_name
ORDER BY d.month;
```

| month | month_name | bus | tram | trolleybus | total |
|---|---|---|---|---|---|
| 9 | вересень | 11588.00 | 6375.00 | 9204.00 | 27167.00 |
| 10 | жовтень | 11594.00 | 6679.00 | 9184.00 | 27457.00 |

**Інтерпретація.** Pivot перетворює типи транспорту на стовпці: у жовтні автобуси — 42.2 %, трамваї — 24.3 %, тролейбуси — 33.4 % пасажирів.

## 6. Вікна: накопичення та 7-денне ковзне середнє

**Бізнес-питання:** BQ6. Яка динаміка денного пасажиропотоку та 7-денного ковзного середнього затримки?

```sql
-- BQ6: денний пасажиропотік, накопичувальний підсумок і 7-денне ковзне середнє затримки.
-- Конструкції: вікно ROWS UNBOUNDED PRECEDING (накопичення) і ROWS 6 PRECEDING (moving average).
WITH daily AS (
    SELECT d.date,
           sum(f.passengers_boarded)       AS passengers,
           round(avg(f.delay_minutes), 2)  AS avg_delay_min
    FROM fact_trip_stop f
    JOIN dim_date d USING (date_key)
    GROUP BY d.date
)
SELECT date,
       passengers,
       sum(passengers) OVER (ORDER BY date
                             ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative_passengers,
       round(avg(avg_delay_min) OVER (ORDER BY date
                                      ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS ma7_delay_min
FROM daily
ORDER BY date;
```

| date | passengers | cumulative_passengers | ma7_delay_min |
|---|---|---|---|
| 2026-09-01 | 969 | 969 | 6.73 |
| 2026-09-02 | 928 | 1 897 | 6.05 |
| 2026-09-03 | 957 | 2 854 | 6.03 |
| 2026-09-04 | 996 | 3 850 | 5.95 |
| 2026-09-05 | 783 | 4 633 | 6.01 |
| 2026-09-06 | 768 | 5 401 | 6.12 |
| 2026-09-07 | 1 058 | 6 459 | 6.08 |
| 2026-09-08 | 930 | 7 389 | 6.03 |
| 2026-09-09 | 870 | 8 259 | 6.26 |
| 2026-09-10 | 900 | 9 159 | 6.40 |
| 2026-09-11 | 975 | 10 134 | 6.42 |
| 2026-09-12 | 798 | 10 932 | 6.33 |
| 2026-09-13 | 653 | 11 585 | 6.36 |
| 2026-09-14 | 965 | 12 550 | 6.37 |
| 2026-09-15 | 993 | 13 543 | 6.61 |
| 2026-09-16 | 869 | 14 412 | 6.51 |
| 2026-09-17 | 935 | 15 347 | 6.50 |
| 2026-09-18 | 1 007 | 16 354 | 6.55 |
| 2026-09-19 | 748 | 17 102 | 6.72 |
| 2026-09-20 | 807 | 17 909 | 6.77 |
| 2026-09-21 | 909 | 18 818 | 6.90 |
| 2026-09-22 | 865 | 19 683 | 6.49 |
| 2026-09-23 | 1 002 | 20 685 | 6.51 |
| 2026-09-24 | 949 | 21 634 | 6.38 |
| 2026-09-25 | 918 | 22 552 | 6.38 |
| 2026-09-26 | 754 | 23 306 | 6.42 |
| 2026-09-27 | 853 | 24 159 | 6.41 |
| 2026-09-28 | 965 | 25 124 | 6.33 |
| 2026-09-29 | 1 052 | 26 176 | 6.43 |
| 2026-09-30 | 991 | 27 167 | 6.53 |
| 2026-10-01 | 965 | 28 132 | 6.46 |
| 2026-10-02 | 945 | 29 077 | 6.43 |
| 2026-10-03 | 767 | 29 844 | 6.47 |
| 2026-10-04 | 790 | 30 634 | 6.60 |
| 2026-10-05 | 938 | 31 572 | 6.72 |
| 2026-10-06 | 921 | 32 493 | 6.75 |
| 2026-10-07 | 972 | 33 465 | 6.52 |
| 2026-10-08 | 902 | 34 367 | 6.43 |
| 2026-10-09 | 926 | 35 293 | 6.61 |
| 2026-10-10 | 850 | 36 143 | 6.51 |
| 2026-10-11 | 902 | 37 045 | 6.52 |
| 2026-10-12 | 748 | 37 793 | 6.65 |
| 2026-10-13 | 985 | 38 778 | 6.78 |
| 2026-10-14 | 976 | 39 754 | 6.96 |
| 2026-10-15 | 911 | 40 665 | 7.17 |
| 2026-10-16 | 922 | 41 587 | 6.89 |
| 2026-10-17 | 795 | 42 382 | 6.89 |
| 2026-10-18 | 835 | 43 217 | 6.76 |
| 2026-10-19 | 893 | 44 110 | 6.63 |
| 2026-10-20 | 1 025 | 45 135 | 6.66 |
| 2026-10-21 | 992 | 46 127 | 6.60 |
| 2026-10-22 | 981 | 47 108 | 6.49 |
| 2026-10-23 | 1 004 | 48 112 | 6.79 |
| 2026-10-24 | 859 | 48 971 | 6.78 |
| 2026-10-25 | 764 | 49 735 | 6.61 |
| 2026-10-26 | 1 042 | 50 777 | 6.58 |
| 2026-10-27 | 934 | 51 711 | 6.43 |
| 2026-10-28 | 872 | 52 583 | 6.37 |
| 2026-10-29 | 1 108 | 53 691 | 6.34 |
| 2026-10-30 | 933 | 54 624 | 6.25 |

**Інтерпретація.** Накопичувальний підсумок за 60 днів — 54624 пасажирів. Пік 7-денного ковзного середнього затримки — 7.17 хв (2026-10-15 00:00:00); вікно згладжує добові коливання, але не усуває тижневий цикл.

## 7. Вікна: RANK маршрутів у місяці

**Бізнес-питання:** BQ5. Які топ-5 маршрутів за пасажирами в кожному місяці?

```sql
-- BQ5: топ-5 маршрутів за пасажирами в кожному місяці (ранг + частка).
-- Конструкція: RANK() OVER (PARTITION BY рік, місяць ORDER BY пасажири DESC).
WITH monthly AS (
    SELECT d.year,
           d.month,
           d.month_name,
           r.route_label,
           sum(f.passengers_boarded) AS passengers,
           sum(f.revenue_uah)        AS revenue_uah
    FROM fact_trip_stop f
    JOIN dim_date  d USING (date_key)
    JOIN dim_route r USING (route_key)
    GROUP BY d.year, d.month, d.month_name, r.route_label
), ranked AS (
    SELECT *,
           RANK() OVER (PARTITION BY year, month ORDER BY passengers DESC) AS rnk,
           round(100.0 * passengers / sum(passengers) OVER (PARTITION BY year, month), 2) AS share_pct
    FROM monthly
)
SELECT year, month, month_name, rnk, route_label, passengers, revenue_uah, share_pct
FROM ranked
WHERE rnk <= 5
ORDER BY year, month, rnk;
```

| year | month | month_name | rnk | route_label | passengers | revenue_uah | share_pct |
|---|---|---|---|---|---|---|---|
| 2026 | 9 | вересень | 1 | Трамвай №8 | 2 611 | 26 110 | 9.61 |
| 2026 | 9 | вересень | 2 | Тролейбус №33 | 2 593 | 25 930 | 9.54 |
| 2026 | 9 | вересень | 3 | Автобус №9 | 2 556 | 30 672 | 9.41 |
| 2026 | 9 | вересень | 4 | Автобус №53 | 2 454 | 29 448 | 9.03 |
| 2026 | 9 | вересень | 5 | Тролейбус №22 | 2 417 | 24 170 | 8.90 |
| 2026 | 10 | жовтень | 1 | Тролейбус №24 | 2 739 | 27 390 | 9.98 |
| 2026 | 10 | жовтень | 2 | Автобус №35 | 2 527 | 30 324 | 9.20 |
| 2026 | 10 | жовтень | 3 | Тролейбус №33 | 2 398 | 23 980 | 8.73 |
| 2026 | 10 | жовтень | 4 | Автобус №41 | 2 361 | 28 332 | 8.60 |
| 2026 | 10 | жовтень | 5 | Трамвай №2 | 2 307 | 23 070 | 8.40 |

**Інтерпретація.** RANK у межах місяця: у вересні лідер — «Трамвай №8» (2611 пасажирів, 9.61 %), у жовтні — «Тролейбус №24» (2739). Ранг і частка рахуються вікнами без повторного сканування таблиці.

## 8. Drill-down таксономії: Event → підкласи

**Бізнес-питання:** BQ4. Які класи подій на мережі дають найбільшу затримку?

```sql
-- BQ4: drill-down таксономії «клас Event -> підкласи» з кількістю й затримкою.
-- Конструкція: self-join виміру таксономії за parent_id (IRI-ієрархія ЛР5/ЛР7).
WITH leaf AS (
    SELECT x.taxonomy_id,
           x.label_uk,
           x.iri,
           x.parent_id,
           count(*)                        AS observations,
           round(avg(f.delay_minutes), 2)  AS avg_delay_min,
           sum(f.passengers_boarded)       AS passengers
    FROM fact_trip_stop f
    JOIN dim_taxonomy x USING (taxonomy_key)
    GROUP BY x.taxonomy_id, x.label_uk, x.iri, x.parent_id
)
SELECT p.taxonomy_id   AS class_id,
       p.label_uk      AS class_label,
       p.iri           AS class_iri,
       l.taxonomy_id   AS subclass_id,
       l.label_uk      AS subclass_label,
       l.observations,
       l.avg_delay_min,
       l.passengers
FROM leaf l
JOIN dim_taxonomy p ON l.parent_id = p.taxonomy_id
WHERE p.taxonomy_id = 'Event'
ORDER BY l.observations DESC;
```

| class_id | class_label | class_iri | subclass_id | subclass_label | observations | avg_delay_min | passengers |
|---|---|---|---|---|---|---|---|
| Event | Подія | https://knowledge.uni.lviv.ua/mobility#Event | NoEvent | Без події | 1437 | 3.90 | 32 567 |
| Event | Подія | https://knowledge.uni.lviv.ua/mobility#Event | Congestion | Затор | 322 | 12.71 | 7 183 |
| Event | Подія | https://knowledge.uni.lviv.ua/mobility#Event | Roadwork | Ремонт дороги | 211 | 8.44 | 4 649 |
| Event | Подія | https://knowledge.uni.lviv.ua/mobility#Event | PassengerSurge | Сплеск пасажиропотоку | 149 | 6.07 | 4 269 |
| Event | Подія | https://knowledge.uni.lviv.ua/mobility#Event | VehicleFailure | Поломка транспортного засобу | 148 | 14.95 | 2 784 |
| Event | Подія | https://knowledge.uni.lviv.ua/mobility#Event | WeatherEvent | Погіршення погоди | 133 | 7.57 | 3 172 |

**Інтерпретація.** Drill-down `Event → підкласи` за IRI: найбільша середня затримка в підкласу «Поломка транспортного засобу» (14.95 хв, 148 спостережень). «Без події» — контрольний рівень (3.90 хв), тому синтетичне розширення не спотворює висновок про вплив подій.

## 9. Вікна: частка пасажирів за часовими смугами

**Бізнес-питання:** BQ3. Як розподіляються пасажири й punctuality за часовими смугами?

```sql
-- BQ3: частка пасажирів і середня затримка за часовими смугами.
-- Конструкція: вікно SUM(SUM(...)) OVER () для частки від загального підсумку.
SELECT t.time_band,
       count(*)                                                         AS observations,
       sum(f.passengers_boarded)                                        AS passengers,
       round(100.0 * sum(f.passengers_boarded)
             / sum(sum(f.passengers_boarded)) OVER (), 2)               AS share_pct,
       round(avg(f.delay_minutes), 2)                                   AS avg_delay_min,
       round(100.0 * avg(CASE WHEN f.on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM fact_trip_stop f
JOIN dim_time t USING (time_key)
GROUP BY t.time_band
ORDER BY share_pct DESC;
```

| time_band | observations | passengers | share_pct | avg_delay_min | on_time_pct |
|---|---|---|---|---|---|
| peak_pm | 600 | 19 513 | 35.72 | 9.12 | 2.50 |
| peak_am | 600 | 18 189 | 33.30 | 8.18 | 5.67 |
| offpeak | 600 | 11 700 | 21.42 | 4.78 | 42.50 |
| night | 600 | 5 222 | 9.56 | 3.91 | 55.33 |

**Інтерпретація.** Дві пікові смуги разом дають 69.02 % пасажирів, але on-time там лише 4.08 % проти 42.50 % поза піком. Частка обчислена вікном `SUM(SUM(...)) OVER ()` без окремого запиту.

## Незалежна перевірка (pandas)

- `q02_cube_district_timeband.sql` — PASS; pandas: sum(passengers_boarded) по факту vs сума деталей CUBE vs рядок ALL/ALL.
- `q07_rank_routes_month.sql` — PASS; pandas: groupby(year, month, route_label) + rank(method='min') vs RANK() SQL.

Отже, 9 запитів покривають ROLLUP, CUBE, slice, dice, pivot, накопичення, ранг, ковзне середнє та drill-down таксономії; два результати підтверджено незалежним обчисленням у pandas.
