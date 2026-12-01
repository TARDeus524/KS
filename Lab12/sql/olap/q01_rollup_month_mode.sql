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
