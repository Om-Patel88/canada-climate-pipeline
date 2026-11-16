import logging
import math
from collections import defaultdict

from . import config

log = logging.getLogger(__name__)


def write_params(conn, start_year=config.START_YEAR):
    # the SQL files read their settings from these two tables so config.py
    # stays the only place the numbers live
    params = {
        "complete_fraction": config.COMPLETE_FRACTION,
        "baseline_start": config.BASELINE[0],
        "baseline_end": config.BASELINE[1],
        "start_year": start_year,
        "recent_start": config.RECENT_TREND_START,
    }
    conn.executescript("""
        DROP TABLE IF EXISTS params;
        CREATE TABLE params (key TEXT PRIMARY KEY, value NUMERIC);
        DROP TABLE IF EXISTS periods;
        CREATE TABLE periods (period TEXT PRIMARY KEY, y0 INTEGER, y1 INTEGER);
    """)
    conn.executemany("INSERT INTO params VALUES (?, ?)", params.items())
    conn.executemany("INSERT INTO periods VALUES (?, ?, ?)",
                     [(f"{a}-{b}", a, b) for a, b in config.NORMAL_PERIODS])
    conn.commit()


def percentile(values, q):
    """Linear interpolation between closest ranks (same as numpy's default)."""
    if not values:
        return None
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo = math.floor(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def window_percentiles(by_doy, half_width=7, qs=(0.1, 0.9)):
    """For each day of year 1..366 pool the values from doy-half_width to
    doy+half_width (wrapping round the year) and take the percentiles."""
    out = {}
    for doy in range(1, 367):
        pooled = []
        for k in range(-half_width, half_width + 1):
            pooled.extend(by_doy.get((doy - 1 + k) % 366 + 1, ()))
        out[doy] = tuple(percentile(pooled, q) for q in qs)
    return out


def fill_doy_percentiles(conn):
    periods = [r[0] for r in conn.execute("SELECT DISTINCT period FROM doy_normals")]
    b0, b1 = config.BASELINE
    for period in periods:
        y0, y1 = (b0, b1) if period == f"{b0}-{b1}" else (0, 9999)
        groups = defaultdict(lambda: defaultdict(list))
        rows = conn.execute(
            "SELECT city, CAST(strftime('%j', '2000' || substr(date, 5)) AS INTEGER), tmean "
            "FROM daily WHERE tmean IS NOT NULL AND year BETWEEN ? AND ?", (y0, y1))
        for city, doy, tmean in rows:
            groups[city][doy].append(tmean)
        for city, by_doy in groups.items():
            pct = window_percentiles(by_doy)
            conn.executemany(
                "UPDATE doy_normals SET p10 = ?, p90 = ? WHERE city = ? AND period = ? AND doy = ?",
                [(p10, p90, city, period, doy) for doy, (p10, p90) in pct.items()])
    conn.commit()


def run(conn, sql_dir=config.SQL_DIR, start_year=config.START_YEAR):
    write_params(conn, start_year)
    for path in sorted(sql_dir.glob("*.sql")):
        conn.executescript(path.read_text(encoding="utf-8"))
        log.info("transform %s", path.name)
    fill_doy_percentiles(conn)
