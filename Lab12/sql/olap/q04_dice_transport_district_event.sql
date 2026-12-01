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
