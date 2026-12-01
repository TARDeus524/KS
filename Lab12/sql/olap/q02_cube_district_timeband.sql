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
