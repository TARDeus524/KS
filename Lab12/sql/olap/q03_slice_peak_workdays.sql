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
