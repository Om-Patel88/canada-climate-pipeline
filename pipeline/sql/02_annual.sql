DROP TABLE IF EXISTS annual;

-- Annual means are the mean of the 12 monthly means, and only when all 12
-- months are complete. Totals need every month complete for that variable,
-- otherwise a year with a missing month looks like a dry year.
CREATE TABLE annual AS
WITH m AS (
    SELECT
        city,
        year,
        COUNT(*) AS months,
        SUM(complete) AS complete_months,
        SUM(precip_complete) AS precip_months,
        SUM(rain_complete) AS rain_months,
        SUM(snow_complete) AS snow_months,
        AVG(tmean) AS tmean,
        AVG(tmax_mean) AS tmax_mean,
        AVG(tmin_mean) AS tmin_mean,
        SUM(precip) AS precip,
        SUM(rain) AS rain,
        SUM(snow) AS snow
    FROM monthly
    GROUP BY city, year
),
d AS (
    SELECT
        city,
        year,
        COUNT(*) AS days_with_data,
        COUNT(tmean) AS days_with_temp,
        COUNT(precip_mm) AS days_with_precip,
        MAX(tmax) AS hottest,
        MIN(tmin) AS coldest,
        SUM(tmin < 0) AS frost_days,
        SUM(tmax >= 30) AS hot_days
    FROM daily
    GROUP BY city, year
)
SELECT
    m.city,
    m.year,
    CASE WHEN m.complete_months = 12 THEN m.tmean END AS tmean,
    CASE WHEN m.complete_months = 12 THEN m.tmax_mean END AS tmax_mean,
    CASE WHEN m.complete_months = 12 THEN m.tmin_mean END AS tmin_mean,
    CASE WHEN m.precip_months = 12 THEN m.precip END AS precip,
    CASE WHEN m.rain_months = 12 THEN m.rain END AS rain,
    CASE WHEN m.snow_months = 12 THEN m.snow END AS snow,
    d.days_with_data,
    d.days_with_temp,
    d.days_with_precip,
    CAST(julianday(printf('%04d-12-31', m.year)) - julianday(printf('%04d-01-01', m.year)) + 1 AS INTEGER)
        AS days_in_year,
    d.hottest,
    d.coldest,
    CASE WHEN m.complete_months = 12 THEN d.frost_days END AS frost_days,
    CASE WHEN m.complete_months = 12 THEN d.hot_days END AS hot_days,
    m.complete_months,
    m.complete_months = 12 AS complete
FROM m
JOIN d ON d.city = m.city AND d.year = m.year
ORDER BY m.city, m.year;
