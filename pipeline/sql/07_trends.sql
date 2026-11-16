DROP TABLE IF EXISTS trends;

-- Ordinary least squares slope of annual mean temperature against year,
-- using complete years only, from the start year up to the latest complete
-- year. x is centred on 1950 to keep the sums small.
CREATE TABLE trends AS
WITH last AS (
    SELECT city, MAX(year) AS last_year FROM annual WHERE complete GROUP BY city
),
spans(period, y0) AS (
    SELECT 'since_' || value, value FROM params WHERE key = 'start_year'
    UNION ALL
    SELECT 'since_' || value, value FROM params WHERE key = 'recent_start'
),
pts AS (
    SELECT a.city, s.period, a.year - 1950.0 AS x, a.tmean AS y, a.year
    FROM annual a
    JOIN last l ON l.city = a.city
    JOIN spans s ON a.year >= s.y0 AND a.year <= l.last_year
    WHERE a.complete
)
SELECT
    city,
    period,
    COUNT(*) AS n,
    MIN(year) AS first_year,
    MAX(year) AS last_year,
    CASE WHEN COUNT(*) >= 3 THEN
        10.0 * (COUNT(*) * SUM(x * y) - SUM(x) * SUM(y)) / (COUNT(*) * SUM(x * x) - SUM(x) * SUM(x))
    END AS slope_per_decade
FROM pts
GROUP BY city, period
ORDER BY city, period;
