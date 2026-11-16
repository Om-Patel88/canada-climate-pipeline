import json
from datetime import date, datetime, timezone

import pytest

from conftest import add_city, insert_days, year_days
from pipeline import export, transform

T1 = datetime(2024, 1, 1, tzinfo=timezone.utc)
T2 = datetime(2024, 2, 1, tzinfo=timezone.utc)


@pytest.fixture
def built(conn, tmp_path):
    add_city(conn)
    for year in (1961, 1962):
        insert_days(conn, "testville", date(year, 1, 1), year_days(year), tmean=lambda d: d.month - 6.0,
                    precip=1.25)
    # a gap of missing days, then a partial month
    insert_days(conn, "testville", date(1963, 1, 1), 40, tmean=2.0, skip={date(1963, 1, 5)})
    transform.run(conn, start_year=1961)
    out = tmp_path / "out"
    export.export(conn, out, now=T1)
    return conn, out


def read(out, name):
    return json.loads((out / name).read_text(encoding="utf-8"))


def test_writes_meta_and_city_file(built):
    _, out = built
    assert sorted(p.name for p in out.iterdir()) == ["meta.json", "testville.json"]


def test_columnar_arrays_have_matching_lengths(built):
    _, out = built
    data = read(out, "testville.json")
    for section in ("annual", "monthly"):
        lengths = {k: len(v) for k, v in data[section].items()}
        assert len(set(lengths.values())) == 1, lengths
    assert data["annual"]["year"] == [1961, 1962, 1963]
    assert len(data["monthly"]["year"]) == 26
    assert all(len(v) == 366 for v in data["doy"].values())
    for period in ("1961-1990", "1991-2020"):
        assert all(len(v) == 12 for v in data["normals"][period].values())


def test_daily_is_one_entry_per_calendar_day(built):
    _, out = built
    daily = read(out, "testville.json")["daily"]
    assert daily["start"] == "1961-01-01"
    n_days = (date(1963, 2, 9) - date(1961, 1, 1)).days + 1
    assert len(daily["tmax"]) == len(daily["tmin"]) == len(daily["precip"]) == n_days
    gap = (date(1963, 1, 5) - date(1961, 1, 1)).days
    assert daily["tmax"][gap] is None
    assert daily["tmax"][gap - 1] == 7.0


def test_values_rounded_and_incomplete_years_null(built):
    _, out = built
    data = read(out, "testville.json")
    assert data["annual"]["tmean"][0] == 0.5
    assert data["annual"]["anomaly"][:2] == [0.0, 0.0]
    assert data["annual"]["tmean"][2] is None
    assert data["annual"]["complete"] == [True, True, False]
    assert data["annual"]["precip"][0] == 456.2  # 365 * 1.25 rounded to 1 decimal
    # feb 1963 is partial so has no anomaly
    assert data["monthly"]["anomaly"][-1] is None
    # jan 1963 has 30 of 31 days so it counts: (-5 - 5 + 2) / 3
    assert data["normals"]["1961-1990"]["tmean"][0] == -2.7
    assert data["normals"]["1961-1990"]["tmean"][1] == -4.0
    assert data["normals"]["1991-2020"]["tmean"][0] is None


def test_meta_contents(built):
    _, out = built
    meta = read(out, "meta.json")
    assert meta["generated_at"] == "2024-01-01T00:00:00Z"
    assert meta["baseline"] == [1961, 1990]
    assert meta["source"]["licence"] == "Open Government Licence - Canada"
    city = meta["cities"][0]
    assert (city["slug"], city["first_date"], city["last_date"]) == ("testville", "1961-01-01", "1963-02-09")
    assert meta["totals"]["daily_rows"] == city["rows"]
    kinds = [r["kind"] for r in meta["records"]["testville"]]
    assert kinds[:2] == ["hottest_day", "coldest_day"]
    comp = meta["completeness"]["testville"]
    assert comp["years"] == [1961, 1962, 1963]
    assert comp["temp"][0] == 1.0


def test_rerun_on_same_data_changes_nothing(built):
    conn, out = built
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    changed = export.export(conn, out, now=T2)
    assert changed == []
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


def test_changed_data_updates_timestamp(built):
    conn, out = built
    conn.execute("UPDATE daily SET tmax = 25.0 WHERE date = '1963-01-02'")
    conn.commit()
    transform.run(conn, start_year=1961)
    changed = export.export(conn, out, now=T2)
    assert set(changed) == {"testville.json", "meta.json"}
    assert read(out, "meta.json")["generated_at"] == "2024-02-01T00:00:00Z"


def test_rnd_has_no_negative_zero():
    assert json.dumps(export.rnd(-0.04, 1)) == "0.0"
    assert export.rnd(None) is None
    assert export.rnd(12.3456, 2) == 12.35
