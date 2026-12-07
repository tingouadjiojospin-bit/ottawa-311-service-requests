-- Ottawa 311 service requests: analysis queries (SQLite)
-- Each query starts with "-- name:" so run_analysis.py can run them one by one.

-- name: 01_overview
SELECT COUNT(*)                                              AS total_requests,
       MIN(opened_date)                                      AS first_date,
       MAX(opened_date)                                      AS last_date,
       SUM(status = 'Resolved')                              AS resolved,
       SUM(status = 'Active')                                AS active,
       SUM(status = 'Cancelled')                             AS cancelled,
       ROUND(100.0 * SUM(channel_group = 'Online') / COUNT(*), 1) AS pct_online,
       ROUND(100.0 * SUM(ward IS NULL) / COUNT(*), 1)        AS pct_without_ward
FROM service_requests;

-- name: 02_requests_by_category
SELECT category,
       COUNT(*)                                                       AS requests,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM service_requests), 1) AS pct_of_total,
       SUM(strftime('%Y', opened_date) = '2025')                      AS requests_2025,
       SUM(strftime('%Y', opened_date) = '2026')                      AS requests_2026
FROM service_requests
GROUP BY category
ORDER BY requests DESC;

-- name: 03_monthly_volume
SELECT strftime('%Y-%m', opened_date) AS month,
       category,
       COUNT(*)                       AS requests
FROM service_requests
GROUP BY month, category
ORDER BY month, requests DESC;

-- name: 04_top_descriptions
SELECT description,
       category,
       COUNT(*) AS requests
FROM service_requests
WHERE description <> 'Not specified'
GROUP BY description, category
ORDER BY requests DESC
LIMIT 15;

-- name: 05_resolution_time_by_category
-- SQLite has no MEDIAN(), so the median and 90th percentile are found with window functions
WITH ranked AS (
    SELECT category,
           resolution_days,
           ROW_NUMBER() OVER (PARTITION BY category ORDER BY resolution_days) AS rn,
           COUNT(*)     OVER (PARTITION BY category)                          AS n
    FROM service_requests
    WHERE status = 'Resolved' AND resolution_days IS NOT NULL AND category <> 'Other'
)
SELECT category,
       MAX(n)                                                            AS resolved_requests,
       ROUND(AVG(resolution_days), 1)                                    AS mean_days,
       AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN resolution_days END) AS median_days,
       MAX(CASE WHEN rn = CAST(0.9 * n AS INTEGER) THEN resolution_days END)    AS p90_days,
       ROUND(100.0 * SUM(resolution_days <= 1) / COUNT(*), 1)            AS pct_within_1_day
FROM ranked
GROUP BY category
ORDER BY median_days, mean_days;

-- name: 06_requests_per_1000_residents
-- 12 months of 2025 only, so every ward is compared on a full year
SELECT w.ward,
       w.ward_name,
       w.sector,
       w.population_2021,
       COUNT(r.request_id)                                         AS requests_2025,
       ROUND(1000.0 * COUNT(r.request_id) / w.population_2021, 1)  AS per_1000_residents,
       RANK() OVER (ORDER BY 1.0 * COUNT(r.request_id) / w.population_2021 DESC) AS rank_per_capita
FROM wards w
LEFT JOIN service_requests r
       ON r.ward = w.ward AND strftime('%Y', r.opened_date) = '2025'
GROUP BY w.ward
ORDER BY per_1000_residents DESC;

-- name: 07_top_category_by_ward
WITH counts AS (
    SELECT ward, category, COUNT(*) AS requests,
           ROW_NUMBER() OVER (PARTITION BY ward ORDER BY COUNT(*) DESC) AS rn,
           SUM(COUNT(*)) OVER (PARTITION BY ward)                       AS ward_total
    FROM service_requests
    WHERE ward IS NOT NULL
    GROUP BY ward, category
)
SELECT c.ward, w.ward_name, c.category AS top_category,
       ROUND(100.0 * c.requests / c.ward_total, 1) AS pct_of_ward_requests
FROM counts c
JOIN wards w ON w.ward = c.ward
WHERE c.rn = 1
ORDER BY c.ward;

-- name: 08_channel_mix_by_year
SELECT strftime('%Y', opened_date)                                        AS year,
       channel_group,
       COUNT(*)                                                           AS requests,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY strftime('%Y', opened_date)), 1) AS pct_of_year
FROM service_requests
GROUP BY year, channel_group
ORDER BY year, requests DESC;

-- name: 09_day_of_week
SELECT CASE strftime('%w', opened_date)
            WHEN '0' THEN '7 Sun' WHEN '1' THEN '1 Mon' WHEN '2' THEN '2 Tue'
            WHEN '3' THEN '3 Wed' WHEN '4' THEN '4 Thu' WHEN '5' THEN '5 Fri'
            ELSE '6 Sat' END                                   AS day_of_week,
       COUNT(*)                                                AS requests,
       ROUND(COUNT(*) * 1.0 / COUNT(DISTINCT opened_date), 0)  AS avg_per_day
FROM service_requests
GROUP BY day_of_week
ORDER BY day_of_week;

-- name: 10_open_backlog
-- requests still active, and how long they have been open at the last date in the data
SELECT category,
       COUNT(*)                                                                    AS active_requests,
       ROUND(AVG(julianday((SELECT MAX(opened_date) FROM service_requests)) - julianday(opened_date)), 0) AS avg_age_days,
       SUM(julianday((SELECT MAX(opened_date) FROM service_requests)) - julianday(opened_date) > 90) AS older_than_90_days
FROM service_requests
WHERE status = 'Active'
GROUP BY category
ORDER BY active_requests DESC;

-- name: 11_bulk_closures
-- data quality check: requests closed in the May 2026 mass closure (no real resolution date)
SELECT category,
       COUNT(*)                                     AS resolved_requests,
       SUM(bulk_closed)                             AS bulk_closed,
       ROUND(100.0 * SUM(bulk_closed) / COUNT(*), 1) AS pct_bulk_closed
FROM service_requests
WHERE status = 'Resolved'
GROUP BY category
ORDER BY bulk_closed DESC;
