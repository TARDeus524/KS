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
