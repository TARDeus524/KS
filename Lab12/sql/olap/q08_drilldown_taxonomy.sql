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
