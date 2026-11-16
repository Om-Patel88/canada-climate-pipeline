DROP TABLE IF EXISTS records;

-- ties go to the earliest date
CREATE TABLE records AS
WITH c AS (
    SELECT city, 'hottest_day' AS kind, tmax AS value, date,
           ROW_NUMBER() OVER (PARTITION BY city ORDER BY tmax DESC, date) AS rn
    FROM daily WHERE tmax IS NOT NULL
    UNION ALL
    SELECT city, 'coldest_day', tmin, date,
           ROW_NUMBER() OVER (PARTITION BY city ORDER BY tmin ASC, date)
    FROM daily WHERE tmin IS NOT NULL
    UNION ALL
    SELECT city, 'wettest_day', precip_mm, date,
           ROW_NUMBER() OVER (PARTITION BY city ORDER BY precip_mm DESC, date)
    FROM daily WHERE precip_mm IS NOT NULL
    UNION ALL
    SELECT city, 'snowiest_day', snow_cm, date,
           ROW_NUMBER() OVER (PARTITION BY city ORDER BY snow_cm DESC, date)
    FROM daily WHERE snow_cm IS NOT NULL
    UNION ALL
    SELECT city, 'warmest_year', tmean, CAST(year AS TEXT),
           ROW_NUMBER() OVER (PARTITION BY city ORDER BY tmean DESC, year)
    FROM annual WHERE tmean IS NOT NULL
    UNION ALL
    SELECT city, 'coldest_year', tmean, CAST(year AS TEXT),
           ROW_NUMBER() OVER (PARTITION BY city ORDER BY tmean ASC, year)
    FROM annual WHERE tmean IS NOT NULL
)
SELECT city, kind, value, date
FROM c
WHERE rn = 1
ORDER BY city, kind;
