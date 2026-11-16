import urllib.error
from datetime import date

import pytest

from pipeline import ingest

CSV = b'\xef\xbb\xbf"Longitude (x)","Latitude (y)"\n"1","2"\n'

CITY = {"slug": "x", "segments": [
    {"stn_id": 1, "first_year": 2018, "last_year": 2020},
    {"stn_id": 2, "first_year": 2020, "last_year": None},
]}


class FakeFetch:
    def __init__(self, failures=0, exc=None, body=CSV):
        self.calls = []
        self.failures = failures
        self.exc = exc or urllib.error.URLError("connection reset")
        self.body = body

    def __call__(self, url):
        self.calls.append(url)
        if self.failures:
            self.failures -= 1
            raise self.exc
        return self.body


def run(conn, tmp_path, fetch, today, refresh=False):
    return ingest.ingest(conn, [CITY], tmp_path / "raw", fetch=fetch, today=today, refresh=refresh,
                         pause=0, sleep=lambda s: None, start_year=1953)


def fetched(fetch):
    out = []
    for url in fetch.calls:
        q = dict(p.split("=") for p in url.split("?")[1].split("&"))
        out.append((int(q["stationID"]), int(q["Year"])))
    return out


def test_first_run_downloads_every_year(conn, tmp_path):
    fetch = FakeFetch()
    stats = run(conn, tmp_path, fetch, date(2022, 6, 1))
    assert fetched(fetch) == [(1, 2018), (1, 2019), (1, 2020), (2, 2020), (2, 2021), (2, 2022)]
    assert stats == {"fetched": 6, "cached": 0, "failed": 0}
    assert (tmp_path / "raw" / "2" / "2022.csv").read_bytes() == CSV


def test_second_run_only_refetches_current_year(conn, tmp_path):
    run(conn, tmp_path, FakeFetch(), date(2022, 6, 1))
    fetch = FakeFetch()
    stats = run(conn, tmp_path, fetch, date(2022, 6, 1))
    assert fetched(fetch) == [(2, 2022)]
    assert stats["cached"] == 5


def test_january_also_refetches_last_year(conn, tmp_path):
    run(conn, tmp_path, FakeFetch(), date(2022, 6, 1))
    fetch = FakeFetch()
    run(conn, tmp_path, fetch, date(2023, 1, 10))
    assert fetched(fetch) == [(2, 2022), (2, 2023)]


def test_refresh_downloads_everything_again(conn, tmp_path):
    run(conn, tmp_path, FakeFetch(), date(2022, 6, 1))
    fetch = FakeFetch()
    run(conn, tmp_path, fetch, date(2022, 6, 1), refresh=True)
    assert len(fetch.calls) == 6


def test_needs_fetch_rules(tmp_path):
    p = tmp_path / "2019.csv"
    today = date(2022, 3, 1)
    assert ingest.needs_fetch(p, 2019, today)
    p.write_bytes(b"x")
    assert not ingest.needs_fetch(p, 2019, today)
    assert not ingest.needs_fetch(p, 2021, today)
    assert ingest.needs_fetch(p, 2021, date(2022, 1, 31))
    assert ingest.needs_fetch(p, 2022, today)
    assert ingest.needs_fetch(p, 2019, today, refresh=True)


def test_retry_then_success(conn, tmp_path):
    fetch = FakeFetch(failures=2)
    waits = []
    data = ingest.fetch_with_retry(fetch, "u", sleep=waits.append)
    assert data == CSV
    assert len(fetch.calls) == 3
    assert waits == [2.0, 4.0]


def test_retry_gives_up_after_three_tries():
    fetch = FakeFetch(failures=5)
    with pytest.raises(urllib.error.URLError):
        ingest.fetch_with_retry(fetch, "u", sleep=lambda s: None)
    assert len(fetch.calls) == 3


def test_no_retry_on_404():
    fetch = FakeFetch(failures=1, exc=urllib.error.HTTPError("u", 404, "nope", None, None))
    with pytest.raises(urllib.error.HTTPError):
        ingest.fetch_with_retry(fetch, "u", sleep=lambda s: None)
    assert len(fetch.calls) == 1


def test_failed_fetch_is_logged_and_keeps_old_file(conn, tmp_path):
    run(conn, tmp_path, FakeFetch(), date(2022, 6, 1))
    target = tmp_path / "raw" / "2" / "2022.csv"
    stats = run(conn, tmp_path, FakeFetch(failures=99), date(2022, 6, 1))
    assert stats["failed"] == 1
    assert target.read_bytes() == CSV
    status = conn.execute("SELECT status FROM ingest_log ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert status.startswith("error")


def test_html_error_page_is_not_saved(conn, tmp_path):
    stats = run(conn, tmp_path, FakeFetch(body=b"<html>Service unavailable</html>"), date(2018, 6, 1))
    assert stats["failed"] == 1
    assert not (tmp_path / "raw" / "1" / "2018.csv").exists()


def test_ingest_log_records_hash_and_size(conn, tmp_path):
    run(conn, tmp_path, FakeFetch(), date(2018, 6, 1))
    row = conn.execute("SELECT stn_id, year, sha256, bytes, status, url FROM ingest_log").fetchone()
    assert (row["stn_id"], row["year"], row["bytes"], row["status"]) == (1, 2018, len(CSV), "ok")
    assert len(row["sha256"]) == 64
    assert "stationID=1&Year=2018" in row["url"]


def test_write_atomic_replaces_and_leaves_no_temp(tmp_path):
    p = tmp_path / "a" / "2000.csv"
    ingest.write_atomic(p, b"one")
    ingest.write_atomic(p, b"two")
    assert p.read_bytes() == b"two"
    assert [f.name for f in p.parent.iterdir()] == ["2000.csv"]
