DROP TABLE IF EXISTS annual_anomaly;

-- anomaly_rolling is a trailing 10-year mean (this year and the 9 before),
-- only reported when at least 8 of those 10 years have an anomaly. Trailing
-- rather than centred so the latest years still get a value.
CREATE TABLE annual_anomaly AS
WITH base AS (
    SELECT a.city, AVG(a.tmean) AS base_mean, COUNT(a.tmean) AS base_years
    FROM annual a
    WHERE a.complete
      AND a.year BETWEEN (SELECT value FROM params WHERE key = 'baseline_start')
                     AND (SELECT value FROM params WHERE key = 'baseline_end')
    GROUP BY a.city
),
a AS (
    SELECT a.city, a.year, a.tmean, a.tmean - b.base_mean AS anomaly, b.base_mean
    FROM annual a
    LEFT JOIN base b ON b.city = a.city
)
SELECT
    city,
    year,
    tmean,
    base_mean,
    anomaly,
    CASE WHEN COUNT(anomaly) OVER w >= 8 THEN AVG(anomaly) OVER w END AS anomaly_rolling
FROM a
WINDOW w AS (PARTITION BY city ORDER BY year RANGE BETWEEN 9 PRECEDING AND CURRENT ROW)
ORDER BY city, year;
