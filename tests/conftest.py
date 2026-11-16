import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import db  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "test.db")
    yield c
    c.close()


def add_city(conn, slug="testville"):
    conn.execute("INSERT INTO cities VALUES (?, ?, 'NS', 44.9, -63.5)", (slug, slug.title()))
    conn.execute("INSERT INTO stations VALUES (?, ?, 0, 'X', 'X', 1950, NULL)", (hash(slug) % 100000, slug))


def insert_days(conn, slug, start, n, tmean=None, tmax=None, tmin=None, precip=0.0, snow=0.0, skip=()):
    """Insert n synthetic daily rows from start. tmean/tmax/tmin can be a
    number or a function of the date."""
    rows = []
    for i in range(n):
        d = start + timedelta(days=i)
        if d in skip:
            continue
        val = lambda v: v(d) if callable(v) else v
        mean = val(tmean)
        hi = val(tmax) if tmax is not None else (mean + 5 if mean is not None else None)
        lo = val(tmin) if tmin is not None else (mean - 5 if mean is not None else None)
        rows.append({"city": slug, "date": d.isoformat(), "year": d.year, "month": d.month,
                     "tmax": hi, "tmin": lo, "tmean": mean, "rain_mm": val(precip), "snow_cm": val(snow),
                     "precip_mm": val(precip), "tmean_derived": 0, "source_stn_id": 1})
    conn.executemany(
        "INSERT INTO daily (city, date, year, month, tmax, tmin, tmean, rain_mm, snow_cm, precip_mm, "
        "tmean_derived, source_stn_id) VALUES (:city, :date, :year, :month, :tmax, :tmin, :tmean, "
        ":rain_mm, :snow_cm, :precip_mm, :tmean_derived, :source_stn_id)", rows)
    conn.commit()


def year_days(year):
    return (date(year + 1, 1, 1) - date(year, 1, 1)).days
