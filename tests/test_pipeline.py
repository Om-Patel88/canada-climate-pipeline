import json
from datetime import date, datetime, timezone

import pytest

from conftest import FIXTURES
from pipeline import clean, config, db
from pipeline.__main__ import main

E2E = FIXTURES / "e2e"
TODAY = date(2001, 2, 15)


class FixtureFetch:
    """Serves the e2e fixture files as if they came from the server."""

    def __init__(self):
        self.calls = []

    def __call__(self, url):
        q = dict(p.split("=") for p in url.split("?")[1].split("&"))
        self.calls.append((int(q["stationID"]), int(q["Year"])))
        path = E2E / "raw" / q["stationID"] / f"{q['Year']}.csv"
        if not path.exists():
            import urllib.error
            raise urllib.error.HTTPError(url, 404, "not found", None, None)
        return path.read_bytes()


def args(tmp_path, stage="run", *extra):
    return [stage, "--db", str(tmp_path / "climate.db"), "--raw-dir", str(tmp_path / "raw"),
            "--out-dir", str(tmp_path / "out"), "--stations", str(E2E / "stations.json"),
            "--start-year", "2000", *extra]


def run(tmp_path, stage="run", today=TODAY, now=datetime(2001, 2, 15, tzinfo=timezone.utc), fetch=None, extra=()):
    fetch = fetch or FixtureFetch()
    code = main(args(tmp_path, stage, *extra), fetch=fetch, today=today, now=now, sleep=lambda s: None)
    return code, fetch


def test_end_to_end_run(tmp_path, capsys):
    code, fetch = run(tmp_path)
    assert code == 0
    assert fetch.calls == [(100, 2000), (200, 2000), (200, 2001)]
    assert "check: ok" in capsys.readouterr().out

    data = json.loads((tmp_path / "out" / "testville.json").read_text(encoding="utf-8"))
    meta = json.loads((tmp_path / "out" / "meta.json").read_text(encoding="utf-8"))
    city = meta["cities"][0]
    assert (city["first_date"], city["last_date"]) == ("2000-01-01", "2001-01-31")
    assert city["rows"] == 31 + 29 + 31  # all of Jan 2000, Feb 2000, Jan 2001
    assert [s["rows"] for s in city["stations"]] == [31, 32 + 31]
    assert meta["totals"] == {"raw_rows": 94, "daily_rows": 91, "rejects": 0, "files": 3}
    assert len(data["daily"]["tmax"]) == (date(2001, 1, 31) - date(2000, 1, 1)).days + 1


def test_end_to_end_stitching_on_overlap(tmp_path):
    run(tmp_path)
    conn = db.connect(tmp_path / "climate.db")
    rows = {r["date"]: r for r in conn.execute("SELECT * FROM daily WHERE date BETWEEN '2000-01-28' AND '2000-01-31'")}
    assert rows["2000-01-28"]["source_stn_id"] == 100
    assert rows["2000-01-30"]["source_stn_id"] == 200
    assert rows["2000-01-30"]["tmax"] == 3.5  # new station value, old one had 3.0
    # new station has tmax and tmean missing on the 29th: both come from the old station
    jan29 = rows["2000-01-29"]
    assert jan29["tmin"] == 1.0 and jan29["tmax"] == 2.0
    assert jan29["tmean"] == -2.0 and jan29["source_stn_id"] == 100
    conn.close()


def test_load_twice_gives_identical_tables(tmp_path):
    run(tmp_path, "ingest")
    conn = db.connect(tmp_path / "climate.db")
    cities = config.load_stations(E2E / "stations.json")
    tables = ["raw_daily", "rejects", "daily", "stations", "raw_files"]
    clean.load(conn, cities, tmp_path / "raw", start_year=2000)
    first = {t: (db.table_hash(conn, t), conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in tables}
    clean.load(conn, cities, tmp_path / "raw", start_year=2000)
    second = {t: (db.table_hash(conn, t), conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]) for t in tables}
    assert first == second
    assert first["daily"][1] == 91
    conn.close()


def test_second_run_refetches_only_current_year_and_output_is_identical(tmp_path):
    run(tmp_path)
    before = {p.name: p.read_bytes() for p in (tmp_path / "out").iterdir()}
    code, fetch = run(tmp_path, now=datetime(2001, 2, 16, tzinfo=timezone.utc))
    assert code == 0
    assert fetch.calls == [(200, 2001)]
    assert {p.name: p.read_bytes() for p in (tmp_path / "out").iterdir()} == before


def test_stale_data_fails_check_and_skips_export(tmp_path, capsys):
    code, _ = run(tmp_path, today=date(2001, 6, 1))
    assert code == 1
    assert "FAIL testville: latest data is 2001-01-31" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def test_high_reject_rate_fails_check(tmp_path, capsys):
    run(tmp_path, "ingest")
    run(tmp_path, "load")
    run(tmp_path, "transform")
    conn = db.connect(tmp_path / "climate.db")
    conn.executemany("INSERT INTO rejects VALUES (200, '2001-01-01', 'tmax', '99', 'out_of_range')", [()] * 5)
    conn.commit()
    conn.close()
    code, _ = run(tmp_path, "check")
    assert code == 1
    assert "FAIL reject rate" in capsys.readouterr().out


def test_unknown_city_is_an_error(tmp_path):
    code, _ = run(tmp_path, "ingest", extra=("--city", "nowhere"))
    assert code == 2
