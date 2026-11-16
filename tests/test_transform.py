from datetime import date

import pytest

from conftest import add_city, insert_days, year_days
from pipeline import transform


def full_year(conn, year, tmean, **kw):
    insert_days(conn, "testville", date(year, 1, 1), year_days(year), tmean=tmean, **kw)


@pytest.fixture
def city(conn):
    add_city(conn)
    return conn


def one(conn, sql, *args):
    return conn.execute(sql, args).fetchone()


def test_month_complete_at_80_percent(city):
    insert_days(city, "testville", date(2000, 1, 1), 25, tmean=1.0)  # 25/31 = 0.806
    insert_days(city, "testville", date(2000, 3, 1), 24, tmean=1.0)  # 24/31 = 0.774
    transform.run(city, start_year=2000)
    jan = one(city, "SELECT * FROM monthly WHERE year = 2000 AND month = 1")
    mar = one(city, "SELECT * FROM monthly WHERE year = 2000 AND month = 3")
    assert jan["complete"] == 1 and jan["days_with_temp"] == 25 and jan["days_in_month"] == 31
    assert mar["complete"] == 0


def test_leap_february_days_in_month(city):
    insert_days(city, "testville", date(2000, 2, 1), 29, tmean=0.0)
    insert_days(city, "testville", date(2001, 2, 1), 28, tmean=0.0)
    transform.run(city, start_year=2000)
    rows = city.execute("SELECT year, days_in_month FROM monthly ORDER BY year").fetchall()
    assert [tuple(r) for r in rows] == [(2000, 29), (2001, 28)]


def test_monthly_means_and_totals(city):
    insert_days(city, "testville", date(2001, 4, 1), 30, tmean=lambda d: d.day, precip=2.0, snow=0.5)
    transform.run(city, start_year=2000)
    m = one(city, "SELECT * FROM monthly WHERE year = 2001 AND month = 4")
    assert m["tmean"] == pytest.approx(15.5)
    assert m["tmax_mean"] == pytest.approx(20.5)
    assert m["precip"] == pytest.approx(60.0)
    assert m["snow"] == pytest.approx(15.0)
    assert m["precip_complete"] == 1


def test_annual_mean_is_mean_of_monthly_means(city):
    # tmean equal to the month number: mean of monthly means is exactly 6.5,
    # a plain mean over days would be pulled around by month lengths
    full_year(city, 2001, lambda d: float(d.month), precip=1.0)
    transform.run(city, start_year=2000)
    a = one(city, "SELECT * FROM annual WHERE year = 2001")
    assert a["complete"] == 1
    assert a["tmean"] == pytest.approx(6.5)
    assert a["precip"] == pytest.approx(365.0)
    assert a["days_in_year"] == 365


def test_annual_null_when_a_month_is_incomplete(city):
    skip = {date(2001, 6, d) for d in range(1, 11)}  # 20/30 days left in June
    insert_days(city, "testville", date(2001, 1, 1), 365, tmean=5.0, skip=skip)
    transform.run(city, start_year=2000)
    a = one(city, "SELECT * FROM annual WHERE year = 2001")
    assert a["complete"] == 0 and a["complete_months"] == 11
    assert a["tmean"] is None
    assert a["frost_days"] is None
    assert a["hottest"] == 10.0  # day extremes are still reported


def test_frost_and_hot_days(city):
    full_year(city, 2001, lambda d: 30.0 if d.month == 7 else (-10.0 if d.month == 1 else 10.0),
              tmax=lambda d: 32.0 if d.month == 7 else 15.0, tmin=lambda d: -12.0 if d.month == 1 else 5.0)
    transform.run(city, start_year=2000)
    a = one(city, "SELECT * FROM annual WHERE year = 2001")
    assert a["frost_days"] == 31
    assert a["hot_days"] == 31


def test_anomaly_against_1961_1990_baseline(city):
    for year, t in [(1961, 5.0), (1962, 6.0), (1963, 7.0), (1995, 9.0)]:
        full_year(city, year, t)
    transform.run(city, start_year=1953)
    rows = {r["year"]: r for r in city.execute("SELECT * FROM annual_anomaly")}
    assert rows[1961]["base_mean"] == pytest.approx(6.0)
    assert rows[1962]["anomaly"] == pytest.approx(0.0)
    assert rows[1995]["anomaly"] == pytest.approx(3.0)


def test_rolling_anomaly_needs_eight_of_ten_years(city):
    for year in range(1961, 1971):
        full_year(city, year, float(year - 1961))  # anomalies -4.5 .. 4.5
    transform.run(city, start_year=1953)
    rows = {r["year"]: r for r in city.execute("SELECT * FROM annual_anomaly")}
    assert rows[1967]["anomaly_rolling"] is None  # only 7 years so far
    assert rows[1968]["anomaly_rolling"] == pytest.approx((-4.5 + 2.5) / 2)
    assert rows[1970]["anomaly_rolling"] == pytest.approx(0.0)


def test_trend_slope_on_perfect_linear_series(city):
    for year in range(1953, 1963):
        full_year(city, year, 0.02 * (year - 1953))
    transform.run(city, start_year=1953)
    t = one(city, "SELECT * FROM trends WHERE period = 'since_1953'")
    assert t["n"] == 10
    assert t["slope_per_decade"] == pytest.approx(0.2)
    assert (t["first_year"], t["last_year"]) == (1953, 1962)
    assert one(city, "SELECT COUNT(*) FROM trends WHERE period = 'since_1980'")[0] == 0


def test_trend_skips_incomplete_years(city):
    for year in range(1980, 1986):
        full_year(city, year, 0.1 * (year - 1980))
    insert_days(city, "testville", date(1986, 1, 1), 100, tmean=50.0)  # partial year, must not count
    transform.run(city, start_year=1953)
    t = one(city, "SELECT * FROM trends WHERE period = 'since_1980'")
    assert t["n"] == 6 and t["slope_per_decade"] == pytest.approx(1.0)


def test_normals_use_complete_months_only(city):
    insert_days(city, "testville", date(1961, 1, 1), 31, tmean=-6.0)
    insert_days(city, "testville", date(1962, 1, 1), 31, tmean=-8.0)
    insert_days(city, "testville", date(1963, 1, 1), 10, tmean=20.0)  # incomplete
    transform.run(city, start_year=1953)
    n = one(city, "SELECT * FROM normals_monthly WHERE month = 1 AND period = '1961-1990'")
    assert n["tmean"] == pytest.approx(-7.0)
    assert n["n_temp"] == 2


def test_records_pick_extremes_and_earliest_tie(city):
    insert_days(city, "testville", date(2001, 1, 1), 10, tmean=0.0, precip=1.0)
    city.execute("UPDATE daily SET tmax = 33.0 WHERE date IN ('2001-01-03', '2001-01-07')")
    city.execute("UPDATE daily SET tmin = -40.0 WHERE date = '2001-01-05'")
    city.execute("UPDATE daily SET precip_mm = 80.0 WHERE date = '2001-01-09'")
    city.commit()
    transform.run(city, start_year=2000)
    recs = {r["kind"]: (r["value"], r["date"]) for r in city.execute("SELECT * FROM records")}
    assert recs["hottest_day"] == (33.0, "2001-01-03")
    assert recs["coldest_day"] == (-40.0, "2001-01-05")
    assert recs["wettest_day"] == (80.0, "2001-01-09")
    assert "warmest_year" not in recs


def test_completeness_fills_missing_years(city):
    full_year(city, 2000, 1.0)
    insert_days(city, "testville", date(2002, 1, 1), 73, tmean=1.0, precip=None)
    transform.run(city, start_year=2000)
    rows = {r["year"]: r for r in city.execute("SELECT * FROM completeness")}
    assert rows[2000]["temp_share"] == pytest.approx(1.0)
    assert rows[2001]["temp_share"] == 0
    assert rows[2002]["temp_share"] == pytest.approx(0.2)
    assert rows[2002]["precip_share"] == 0


def test_doy_normals_shape_and_leap_day_slot(city):
    full_year(city, 1961, lambda d: float(d.month))
    full_year(city, 1964, lambda d: float(d.month))
    transform.run(city, start_year=1953)
    n = city.execute("SELECT COUNT(*) FROM doy_normals WHERE period = '1961-1990'").fetchone()[0]
    assert n == 366
    # Mar 1 is slot 61 in both leap and normal years, Feb 29 only exists in 1964
    rec = one(city, "SELECT * FROM doy_normals WHERE period = 'all' AND doy = 60")
    assert rec["rec_high_year"] == 1964
    mid = one(city, "SELECT * FROM doy_normals WHERE period = 'all' AND doy = 196")  # mid July
    assert mid["tmax_mean"] == pytest.approx(12.0)
    assert mid["p10"] == pytest.approx(7.0) and mid["p90"] == pytest.approx(7.0)


def test_percentile_linear_interpolation():
    assert transform.percentile([1, 2, 3, 4, 5], 0.5) == 3
    assert transform.percentile([1, 2, 3, 4, 5], 0.1) == pytest.approx(1.4)
    assert transform.percentile([10.0], 0.9) == 10.0
    assert transform.percentile([], 0.9) is None


def test_window_percentiles_wrap_round_new_year():
    by_doy = {366: [10.0], 1: [0.0], 8: [100.0]}
    pct = transform.window_percentiles(by_doy, half_width=7, qs=(0.0, 1.0))
    assert pct[1] == (0.0, 100.0)    # sees 366 and 8
    assert pct[359] == (10.0, 10.0)  # sees 366 but not 1
    assert pct[360] == (0.0, 10.0)   # 360 + 7 wraps to 1
    assert pct[200] == (None, None)
