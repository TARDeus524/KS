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
