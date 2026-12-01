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
