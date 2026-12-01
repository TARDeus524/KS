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
