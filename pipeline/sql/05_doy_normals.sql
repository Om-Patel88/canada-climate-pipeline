DROP TABLE IF EXISTS doy_normals;

-- Day of year is taken in a leap year so Feb 29 is always 60 and Mar 1 is
-- always 61, giving 366 fixed slots. Means are pooled over a +/-7 day window
-- that wraps around the new year. Records are per exact day, no smoothing.
-- p10/p90 are filled in afterwards by transform.py.
CREATE TABLE doy_normals AS
WITH RECURSIVE
off(k) AS (
    SELECT -7
    UNION ALL
    SELECT k + 1 FROM off WHERE k < 7
),
doy_periods(period, y0, y1) AS (
    SELECT printf('%d-%d', (SELECT value FROM params WHERE key = 'baseline_start'),
                           (SELECT value FROM params WHERE key = 'baseline_end')),
           (SELECT value FROM params WHERE key = 'baseline_start'),
           (SELECT value FROM params WHERE key = 'baseline_end')
    UNION ALL
    SELECT 'all', 0, 9999
),
d AS (
    SELECT p.period, daily.city, daily.year,
           CAST(strftime('%j', '2000' || substr(daily.date, 5)) AS INTEGER) AS doy,
           daily.tmax, daily.tmin
    FROM daily
    JOIN doy_periods p ON daily.year BETWEEN p.y0 AND p.y1
),
smooth AS (
    SELECT city, period, ((doy - 1 + k + 366) % 366) + 1 AS doy,
           AVG(tmax) AS tmax_mean, AVG(tmin) AS tmin_mean, COUNT(tmax) AS n
    FROM d, off
    GROUP BY city, period, ((doy - 1 + k + 366) % 366) + 1
),
hi AS (
    SELECT city, period, doy, tmax, year,
           ROW_NUMBER() OVER (PARTITION BY city, period, doy ORDER BY tmax DESC, year) AS rn
    FROM d WHERE tmax IS NOT NULL
),
lo AS (
    SELECT city, period, doy, tmin, year,
           ROW_NUMBER() OVER (PARTITION BY city, period, doy ORDER BY tmin ASC, year) AS rn
    FROM d WHERE tmin IS NOT NULL
)
SELECT
    s.city,
    s.period,
    s.doy,
    s.tmax_mean,
    s.tmin_mean,
    CAST(NULL AS REAL) AS p10,
    CAST(NULL AS REAL) AS p90,
    hi.tmax AS rec_high,
    hi.year AS rec_high_year,
    lo.tmin AS rec_low,
    lo.year AS rec_low_year
FROM smooth s
LEFT JOIN hi ON hi.city = s.city AND hi.period = s.period AND hi.doy = s.doy AND hi.rn = 1
LEFT JOIN lo ON lo.city = s.city AND lo.period = s.period AND lo.doy = s.doy AND lo.rn = 1
ORDER BY s.city, s.period, s.doy;
