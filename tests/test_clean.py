from conftest import FIXTURES
from pipeline.clean import stitch, validate
from pipeline.db import MEASURES
from pipeline.parse import decode, parse_csv


def bad_values():
    rows, issues, _ = parse_csv(decode((FIXTURES / "bad_values.csv").read_bytes()), 1)
    clean, rejects = validate(rows, 1)
    return {r["date"]: r for r in clean}, rejects


def reasons_for(rejects, d):
    return {(r["field"], r["reason"]) for r in rejects if r["date"] == d}


def test_temperature_out_of_range_nulls_field_only():
    rows, rejects = bad_values()
    r = rows["2001-03-01"]
    assert r["tmax"] is None
    assert r["tmin"] == 1.0 and r["tmean"] == 5.0
    assert ("tmax", "out_of_range") in reasons_for(rejects, "2001-03-01")


def test_low_tmin_out_of_range_and_no_tmean_derived():
    rows, rejects = bad_values()
    r = rows["2001-03-02"]
    assert r["tmin"] is None and r["tmean"] is None and r["tmean_derived"] == 0
    assert ("tmin", "out_of_range") in reasons_for(rejects, "2001-03-02")


def test_tmax_below_tmin_nulls_all_temps():
    rows, rejects = bad_values()
    r = rows["2001-03-03"]
    assert r["tmax"] is None and r["tmin"] is None and r["tmean"] is None
    assert r["precip_mm"] == 0.0
    assert ("tmax", "tmax_below_tmin") in reasons_for(rejects, "2001-03-03")


def test_negative_rain():
    rows, rejects = bad_values()
    assert rows["2001-03-04"]["rain_mm"] is None
    assert ("rain_mm", "negative") in reasons_for(rejects, "2001-03-04")


def test_precip_too_large():
    rows, rejects = bad_values()
    r = rows["2001-03-05"]
    assert r["precip_mm"] is None
    assert r["rain_mm"] == 450.0
    assert ("precip_mm", "too_large") in reasons_for(rejects, "2001-03-05")


def test_duplicate_date_keeps_first_and_is_rejected():
    rows, rejects = bad_values()
    assert rows["2001-03-07"]["tmax"] == 6.0
    assert ("date", "duplicate") in reasons_for(rejects, "2001-03-07")


def test_tmean_derived_from_max_and_min():
    rows, _ = bad_values()
    r = rows["2001-03-07"]
    assert r["tmean"] == 3.5
    assert r["tmean_derived"] == 1
    assert rows["2001-03-08"]["tmean_derived"] == 0


def test_reject_count_matches_problems():
    _, rejects = bad_values()
    assert len(rejects) == 6
    assert all(r["stn_id"] == 1 for r in rejects)


def test_row_with_every_value_rejected_is_dropped():
    row = {"stn_id": 1, "date": "2001-01-01", "tmean_derived": 0}
    for m in MEASURES:
        row[m] = None
        row[m + "_flag"] = None
    row["tmax"] = 99.0
    clean, rejects = validate([row], 1)
    assert clean == []
    assert len(rejects) == 1


def day(d, **values):
    row = {m: None for m in MEASURES}
    row.update(date=d, tmean_derived=0)
    row.update(values)
    return row


def test_stitch_newer_station_wins_on_overlap():
    old = {"2012-09-10": day("2012-09-10", tmax=20.0, tmin=10.0, tmean=15.0, precip_mm=1.0),
           "2012-09-09": day("2012-09-09", tmax=19.0, tmin=9.0, tmean=14.0)}
    new = {"2012-09-10": day("2012-09-10", tmax=21.0, tmin=11.0, tmean=16.0, precip_mm=2.0),
           "2012-09-11": day("2012-09-11", tmax=22.0, tmin=12.0, tmean=17.0)}
    out = {r["date"]: r for r in stitch("hfx", [(6358, old), (50620, new)], start_year=2000)}
    assert list(out) == ["2012-09-09", "2012-09-10", "2012-09-11"]
    assert out["2012-09-10"]["tmean"] == 16.0
    assert out["2012-09-10"]["precip_mm"] == 2.0
    assert out["2012-09-10"]["source_stn_id"] == 50620
    assert out["2012-09-09"]["source_stn_id"] == 6358


def test_stitch_falls_back_to_older_station_when_newer_is_null():
    old = {"2012-09-10": day("2012-09-10", tmax=20.0, tmin=10.0, tmean=15.0, snow_cm=3.0)}
    new = {"2012-09-10": day("2012-09-10", tmax=21.0, precip_mm=2.0)}
    r = stitch("hfx", [(6358, old), (50620, new)], start_year=2000)[0]
    assert r["tmax"] == 21.0
    assert r["tmin"] == 10.0
    assert r["tmean"] == 15.0 and r["source_stn_id"] == 6358
    assert r["snow_cm"] == 3.0 and r["precip_mm"] == 2.0


def test_stitch_drops_dates_before_start_year():
    old = {"1950-06-01": day("1950-06-01", tmean=1.0), "1953-01-01": day("1953-01-01", tmean=2.0)}
    out = stitch("hfx", [(1, old)], start_year=1953)
    assert [r["date"] for r in out] == ["1953-01-01"]
    assert out[0]["year"] == 1953 and out[0]["month"] == 1
