DROP TABLE IF EXISTS normals_monthly;

CREATE TABLE normals_monthly AS
SELECT
    m.city,
    m.month,
    p.period,
    AVG(CASE WHEN m.complete THEN m.tmean END) AS tmean,
    AVG(CASE WHEN m.complete THEN m.tmax_mean END) AS tmax_mean,
    AVG(CASE WHEN m.complete THEN m.tmin_mean END) AS tmin_mean,
    AVG(CASE WHEN m.precip_complete THEN m.precip END) AS precip,
    AVG(CASE WHEN m.rain_complete THEN m.rain END) AS rain,
    AVG(CASE WHEN m.snow_complete THEN m.snow END) AS snow,
    SUM(m.complete) AS n_temp,
    SUM(m.precip_complete) AS n_precip
FROM monthly m
JOIN periods p ON m.year BETWEEN p.y0 AND p.y1
GROUP BY m.city, m.month, p.period
ORDER BY m.city, p.period, m.month;
