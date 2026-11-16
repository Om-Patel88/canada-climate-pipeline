import hashlib
import sqlite3
from pathlib import Path

MEASURES = ("tmax", "tmin", "tmean", "rain_mm", "snow_cm", "precip_mm",
            "snow_on_ground_cm", "gust_kmh")

RAW_COLUMNS = (["stn_id", "date"]
               + [c for m in MEASURES for c in (m, m + "_flag")]
               + ["tmean_derived"])

DAILY_COLUMNS = ["city", "date", "year", "month"] + list(MEASURES) + ["tmean_derived", "source_stn_id"]

REJECT_COLUMNS = ["stn_id", "date", "field", "value", "reason"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS ingest_log (
    id INTEGER PRIMARY KEY,
    stn_id INTEGER NOT NULL,
    year INTEGER NOT NULL,
    url TEXT NOT NULL,
    sha256 TEXT,
    bytes INTEGER,
    fetched_at TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cities (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    province TEXT NOT NULL,
    lat REAL,
    lon REAL
);

CREATE TABLE IF NOT EXISTS stations (
    stn_id INTEGER PRIMARY KEY,
    city TEXT NOT NULL REFERENCES cities(slug),
    seq INTEGER NOT NULL,
    climate_id TEXT,
    name TEXT,
    first_year INTEGER,
    last_year INTEGER
);

CREATE TABLE IF NOT EXISTS raw_files (
    stn_id INTEGER NOT NULL,
    year INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    rows INTEGER NOT NULL,
    PRIMARY KEY (stn_id, year)
);

CREATE TABLE IF NOT EXISTS raw_daily (
    stn_id INTEGER NOT NULL,
    date TEXT NOT NULL,
    tmax REAL, tmax_flag TEXT,
    tmin REAL, tmin_flag TEXT,
    tmean REAL, tmean_flag TEXT,
    rain_mm REAL, rain_mm_flag TEXT,
    snow_cm REAL, snow_cm_flag TEXT,
    precip_mm REAL, precip_mm_flag TEXT,
    snow_on_ground_cm REAL, snow_on_ground_cm_flag TEXT,
    gust_kmh REAL, gust_kmh_flag TEXT,
    tmean_derived INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (stn_id, date)
);

CREATE TABLE IF NOT EXISTS rejects (
    stn_id INTEGER NOT NULL,
    date TEXT,
    field TEXT NOT NULL,
    value TEXT,
    reason TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily (
    city TEXT NOT NULL,
    date TEXT NOT NULL,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL,
    tmax REAL,
    tmin REAL,
    tmean REAL,
    rain_mm REAL,
    snow_cm REAL,
    precip_mm REAL,
    snow_on_ground_cm REAL,
    gust_kmh REAL,
    tmean_derived INTEGER NOT NULL DEFAULT 0,
    source_stn_id INTEGER,
    PRIMARY KEY (city, date)
);
"""


def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def log_fetch(conn, stn_id, year, url, sha256, size, fetched_at, status):
    conn.execute(
        "INSERT INTO ingest_log (stn_id, year, url, sha256, bytes, fetched_at, status) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (stn_id, year, url, sha256, size, fetched_at, status),
    )
    conn.commit()


def write_stations(conn, cities):
    with conn:
        conn.execute("DELETE FROM stations")
        conn.execute("DELETE FROM cities")
        for city in cities:
            conn.execute("INSERT INTO cities VALUES (?, ?, ?, ?, ?)",
                         (city["slug"], city["name"], city["province"], city["lat"], city["lon"]))
            for seq, seg in enumerate(city["segments"]):
                conn.execute("INSERT INTO stations VALUES (?, ?, ?, ?, ?, ?, ?)",
                             (seg["stn_id"], city["slug"], seq, seg.get("climate_id"),
                              seg.get("name"), seg.get("first_year"), seg.get("last_year")))


def _insert(conn, table, columns, rows):
    sql = "INSERT INTO {} ({}) VALUES ({})".format(table, ", ".join(columns), ", ".join("?" * len(columns)))
    conn.executemany(sql, ([row.get(c) for c in columns] for row in rows))


def replace_city(conn, slug, stn_ids, files, raw_rows, rejects, daily_rows):
    """Swap out everything loaded for one city in a single transaction.

    Rows are inserted in sorted order so two loads of the same files give
    byte-for-byte identical tables.
    """
    marks = ", ".join("?" * len(stn_ids))
    with conn:
        conn.execute(f"DELETE FROM raw_files WHERE stn_id IN ({marks})", stn_ids)
        conn.execute(f"DELETE FROM raw_daily WHERE stn_id IN ({marks})", stn_ids)
        conn.execute(f"DELETE FROM rejects WHERE stn_id IN ({marks})", stn_ids)
        conn.execute("DELETE FROM daily WHERE city = ?", (slug,))
        _insert(conn, "raw_files", ["stn_id", "year", "sha256", "rows"],
                sorted(files, key=lambda f: (f["stn_id"], f["year"])))
        _insert(conn, "raw_daily", RAW_COLUMNS, sorted(raw_rows, key=lambda r: (r["stn_id"], r["date"])))
        _insert(conn, "rejects", REJECT_COLUMNS,
                sorted(rejects, key=lambda r: (r["stn_id"], r["date"] or "", r["field"], r["reason"], str(r["value"]))))
        _insert(conn, "daily", DAILY_COLUMNS, daily_rows)


def table_hash(conn, table):
    """sha256 over every row of a table in a fixed order, used to compare loads."""
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    h = hashlib.sha256()
    for row in conn.execute(f"SELECT * FROM {table} ORDER BY {', '.join(cols)}"):
        h.update(repr(tuple(row)).encode())
    return h.hexdigest()
