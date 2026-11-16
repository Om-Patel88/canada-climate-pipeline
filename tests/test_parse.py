import pytest

from conftest import FIXTURES
from pipeline.parse import decode, normalise, parse_csv, parse_number


def load(name, stn=6358):
    return parse_csv(decode((FIXTURES / name).read_bytes()), stn)


def by_date(rows):
    return {r["date"]: r for r in rows}


def test_normalise_strips_units_and_case():
    assert normalise("Max Temp (°C)") == "max temp"
    assert normalise("﻿Longitude (x)") == "longitude"
    assert normalise("Max Temp (Â°C)") == "max temp"
    assert normalise("Spd of Max Gust(km/h)") == "spd of max gust"
    assert normalise("Date/Time") == "date time"


def test_bom_is_removed_and_station_name_read():
    text = decode((FIXTURES / "sample_6358_1953.csv").read_bytes())
    assert not text.startswith("﻿")
    _, _, name = load("sample_6358_1953.csv")
    assert name == "HALIFAX STANFIELD INT'L A"


def test_padding_rows_are_dropped():
    rows, issues, _ = load("sample_6358_1953.csv")
    dates = [r["date"] for r in rows]
    assert dates[0] == "1953-01-22"
    assert dates[-1] == "1953-01-31"
    assert len(rows) == 10
    assert issues == []


def test_plain_values_parse():
    r = by_date(load("sample_6358_1953.csv")[0])["1953-01-22"]
    assert (r["tmax"], r["tmin"], r["tmean"]) == (-2.8, -4.4, -3.6)
    assert r["precip_mm"] == 0.3
    assert r["tmax_flag"] is None


def test_trace_flag_means_zero_and_flag_kept():
    r = by_date(load("sample_6358_1953.csv")[0])["1953-01-23"]
    assert r["snow_cm"] == 0.0 and r["snow_cm_flag"] == "T"
    assert r["precip_mm"] == 0.0 and r["precip_mm_flag"] == "T"


def test_trace_with_blank_value_still_zero():
    r = by_date(load("sample_6358_1953.csv")[0])["1953-01-28"]
    assert r["snow_cm"] == 0.0 and r["snow_cm_flag"] == "T"
    assert r["snow_on_ground_cm"] == 12.0


def test_missing_flag_gives_null():
    rows = by_date(load("sample_6358_1953.csv")[0])
    assert rows["1953-01-24"]["snow_cm"] is None
    assert rows["1953-01-27"]["tmax"] is None and rows["1953-01-27"]["tmax_flag"] == "M"
    assert rows["1953-01-27"]["tmin"] == -3.3


def test_estimated_value_and_flag_kept():
    r = by_date(load("sample_6358_1953.csv")[0])["1953-01-26"]
    assert r["rain_mm"] == 12.4 and r["rain_mm_flag"] == "E"
    assert r["gust_kmh"] == 57.0


def test_less_than_gust():
    r = by_date(load("sample_6358_1953.csv")[0])["1953-01-25"]
    assert r["gust_kmh"] == 31.0
    assert r["gust_kmh_flag"] == "<"


def test_old_header_cp1252_and_reordered_columns():
    rows, issues, name = load("old_header_cp1252.csv", stn=1)
    assert name == "OLD STATION"
    assert issues == []
    assert len(rows) == 2
    first, second = rows
    assert (first["tmean"], first["tmax"], first["tmin"]) == (18.3, 24.4, 12.2)
    assert first["precip_mm"] == 3.0 and first["gust_kmh"] == 44.0
    assert second["tmean"] is None and second["tmean_flag"] == "M"
    assert second["precip_mm"] == 0.0 and second["precip_mm_flag"] == "T"


def test_unparseable_number_is_reported():
    rows, issues, _ = load("bad_values.csv", stn=1)
    assert any(i["field"] == "tmin" and i["value"] == "abc" and i["reason"] == "unparseable" for i in issues)
    assert by_date(rows)["2001-03-06"]["tmin"] is None


@pytest.mark.parametrize("text,expected", [
    ("", (None, None, True)),
    ("  -3.5 ", (-3.5, None, True)),
    ("<31", (31.0, "<", True)),
    ("x1", (None, None, False)),
])
def test_parse_number(text, expected):
    assert parse_number(text) == expected
