DROP TABLE IF EXISTS monthly;

CREATE TABLE monthly AS
WITH m AS (
    SELECT
        city,
        year,
        month,
        AVG(tmax) AS tmax_mean,
        AVG(tmin) AS tmin_mean,
        AVG(tmean) AS tmean,
        SUM(precip_mm) AS precip,
        SUM(rain_mm) AS rain,
        SUM(snow_cm) AS snow,
        COUNT(tmean) AS days_with_temp,
        COUNT(precip_mm) AS days_with_precip,
        COUNT(rain_mm) AS days_with_rain,
        COUNT(snow_cm) AS days_with_snow,
        CAST(strftime('%d', date(printf('%04d-%02d-01', year, month), '+1 month', '-1 day')) AS INTEGER)
            AS days_in_month
    FROM daily
    GROUP BY city, year, month
),
p AS (SELECT value AS frac FROM params WHERE key = 'complete_fraction')
SELECT
    m.*,
    m.days_with_temp >= p.frac * m.days_in_month AS complete,
    m.days_with_precip >= p.frac * m.days_in_month AS precip_complete,
    m.days_with_rain >= p.frac * m.days_in_month AS rain_complete,
    m.days_with_snow >= p.frac * m.days_in_month AS snow_complete
FROM m, p
ORDER BY city, year, month;
