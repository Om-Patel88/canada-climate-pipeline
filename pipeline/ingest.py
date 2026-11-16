import hashlib
import logging
import os
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone

from . import config, db

log = logging.getLogger(__name__)

BULK_URL = ("https://climate.weather.gc.ca/climate_data/bulk_data_e.html?format=csv"
            "&stationID={stn_id}&Year={year}&Month=1&Day=14&timeframe=2&submit=Download+Data")


class BadResponse(Exception):
    pass


def build_url(stn_id, year):
    return BULK_URL.format(stn_id=stn_id, year=year)


def http_fetch(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _retryable(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500
    return isinstance(exc, (urllib.error.URLError, ConnectionError, TimeoutError))


def fetch_with_retry(fetch, url, tries=3, backoff=2.0, sleep=time.sleep):
    for attempt in range(1, tries + 1):
        try:
            return fetch(url)
        except Exception as exc:
            if attempt == tries or not _retryable(exc):
                raise
            wait = backoff * 2 ** (attempt - 1)
            log.warning("fetch failed (%s), retry %d/%d in %.0fs", exc, attempt, tries - 1, wait)
            sleep(wait)


def check_content(data):
    # the server answers errors with an HTML page and a 200, so look at the bytes
    head = data[:200].lstrip(b"\xef\xbb\xbf").lstrip()
    if not head.startswith(b'"Longitude') and not head.startswith(b"Longitude"):
        raise BadResponse("response does not look like a climate CSV")


def needs_fetch(path, year, today, refresh=False):
    if refresh or not path.exists():
        return True
    if year >= today.year:
        return True
    # late December data keeps getting filled in during January
    if year == today.year - 1 and today.month == 1:
        return True
    return False


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def segment_years(seg, today, start_year=config.START_YEAR):
    first = max(seg["first_year"], start_year)
    last = min(seg["last_year"] or today.year, today.year)
    return range(first, last + 1)


def ingest(conn, cities, raw_dir, fetch=http_fetch, today=None, refresh=False,
           pause=config.REQUEST_PAUSE, sleep=time.sleep, start_year=config.START_YEAR):
    today = today or date.today()
    stats = {"fetched": 0, "cached": 0, "failed": 0}
    for city in cities:
        for seg in city["segments"]:
            stn_id = seg["stn_id"]
            for year in segment_years(seg, today, start_year):
                path = raw_dir / str(stn_id) / f"{year}.csv"
                if not needs_fetch(path, year, today, refresh):
                    stats["cached"] += 1
                    continue
                url = build_url(stn_id, year)
                fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
                try:
                    data = fetch_with_retry(fetch, url, sleep=sleep)
                    check_content(data)
                except Exception as exc:
                    log.error("could not fetch station %s year %s: %s", stn_id, year, exc)
                    db.log_fetch(conn, stn_id, year, url, None, None, fetched_at, f"error: {exc}")
                    stats["failed"] += 1
                    continue
                write_atomic(path, data)
                db.log_fetch(conn, stn_id, year, url, hashlib.sha256(data).hexdigest(), len(data),
                             fetched_at, "ok")
                stats["fetched"] += 1
                if pause:
                    sleep(pause)
        log.info("ingest %s done", city["slug"])
    return stats
