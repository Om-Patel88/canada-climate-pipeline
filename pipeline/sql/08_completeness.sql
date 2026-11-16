DROP TABLE IF EXISTS completeness;

-- one row per city per calendar year from the start year to the latest year
-- with data, so years with no data at all show up as 0
CREATE TABLE completeness AS
WITH RECURSIVE
span AS (
    SELECT city, MAX((SELECT value FROM params WHERE key = 'start_year'), MIN(year)) AS y0, MAX(year) AS y1
    FROM daily GROUP BY city
),
years(city, year, y1) AS (
    SELECT city, y0, y1 FROM span
    UNION ALL
    SELECT city, year + 1, y1 FROM years WHERE year < y1
),
counts AS (
    SELECT city, year, COUNT(tmean) AS temp_days, COUNT(precip_mm) AS precip_days
    FROM daily GROUP BY city, year
)
SELECT
    y.city,
    y.year,
    CAST(julianday(printf('%04d-12-31', y.year)) - julianday(printf('%04d-01-01', y.year)) + 1 AS INTEGER)
        AS days_in_year,
    COALESCE(c.temp_days, 0) AS temp_days,
    COALESCE(c.precip_days, 0) AS precip_days,
    COALESCE(c.temp_days, 0) * 1.0
        / (julianday(printf('%04d-12-31', y.year)) - julianday(printf('%04d-01-01', y.year)) + 1) AS temp_share,
    COALESCE(c.precip_days, 0) * 1.0
        / (julianday(printf('%04d-12-31', y.year)) - julianday(printf('%04d-01-01', y.year)) + 1) AS precip_share
FROM years y
LEFT JOIN counts c ON c.city = y.city AND c.year = y.year
ORDER BY y.city, y.year;
