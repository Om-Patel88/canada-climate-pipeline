import hashlib
import logging
from datetime import date

from . import config, db
from .db import MEASURES
from .parse import decode, parse_csv

log = logging.getLogger(__name__)

TEMPS = ("tmax", "tmin", "tmean")
AMOUNTS = ("rain_mm", "snow_cm", "precip_mm", "snow_on_ground_cm")


def _reject(stn_id, d, field, value, reason):
    return dict(stn_id=stn_id, date=d, field=field, value=None if value is None else str(value), reason=reason)


def validate(rows, stn_id):
    """Apply the validation rules to parsed rows from one file.

    Bad fields are nulled and recorded, the rest of the row is kept. Returns
    (clean_rows, rejects).
    """
    seen = set()
    out, rejects = [], []
    for row in rows:
        d = row["date"]
        if d in seen:
            # the second copy of a date can't be trusted over the first, drop it
            rejects.append(_reject(stn_id, d, "date", d, "duplicate"))
            continue
        seen.add(d)
        row = dict(row)

        for f in TEMPS:
            v = row[f]
            if v is not None and not (config.TEMP_MIN <= v <= config.TEMP_MAX):
                rejects.append(_reject(stn_id, d, f, v, "out_of_range"))
                row[f] = None

        if row["tmax"] is not None and row["tmin"] is not None and row["tmax"] < row["tmin"]:
            rejects.append(_reject(stn_id, d, "tmax", f"{row['tmax']} < {row['tmin']}", "tmax_below_tmin"))
            row["tmax"] = row["tmin"] = row["tmean"] = None

        for f in AMOUNTS:
            v = row[f]
            if v is not None and v < 0:
                rejects.append(_reject(stn_id, d, f, v, "negative"))
                row[f] = None

        if row["precip_mm"] is not None and row["precip_mm"] > config.PRECIP_MAX:
            rejects.append(_reject(stn_id, d, "precip_mm", row["precip_mm"], "too_large"))
            row["precip_mm"] = None

        if row["tmean"] is None and row["tmax"] is not None and row["tmin"] is not None:
            row["tmean"] = round((row["tmax"] + row["tmin"]) / 2, 2)
            row["tmean_derived"] = 1

        if all(row[m] is None for m in MEASURES):
            continue
        out.append(row)
    return out, rejects


def stitch(slug, stations, start_year=config.START_YEAR):
    """Merge per-station rows into one series for a city.

    stations is a list of (stn_id, {date: row}) ordered oldest first. On a date
    covered by more than one station every field comes from the newest station
    that has a value for it.
    """
    start = date(start_year, 1, 1).isoformat()
    newest_first = list(reversed(stations))
    all_dates = set()
    for _, rows in stations:
        all_dates.update(rows)

    out = []
    for d in sorted(all_dates):
        if d < start:
            continue
        present = [(sid, rows[d]) for sid, rows in newest_first if d in rows]
        merged = {"city": slug, "date": d, "year": int(d[:4]), "month": int(d[5:7])}
        for f in MEASURES:
            merged[f] = next((r[f] for _, r in present if r[f] is not None), None)

        source = next(((sid, r) for sid, r in present if r["tmean"] is not None), None)
        if source:
            merged["source_stn_id"] = source[0]
            merged["tmean_derived"] = source[1]["tmean_derived"]
        else:
            merged["source_stn_id"] = present[0][0]
            merged["tmean_derived"] = 0
        out.append(merged)
    return out


def load_station(stn_id, raw_dir, start_year=config.START_YEAR):
    """Parse and validate every cached file of one station."""
    by_date, rejects, files = {}, [], []
    folder = raw_dir / str(stn_id)
    paths = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    for path in paths:
        if not path.stem.isdigit() or int(path.stem) < start_year:
            continue
        raw = path.read_bytes()
        rows, issues, _ = parse_csv(decode(raw), stn_id)
        rows, bad = validate(rows, stn_id)
        rejects.extend(issues)
        rejects.extend(bad)
        for row in rows:
            if row["date"] in by_date:
                rejects.append(_reject(stn_id, row["date"], "date", row["date"], "duplicate"))
                continue
            by_date[row["date"]] = row
        files.append(dict(stn_id=stn_id, year=int(path.stem), sha256=hashlib.sha256(raw).hexdigest(),
                          rows=len(rows)))
    return by_date, rejects, files


def load(conn, cities, raw_dir, start_year=config.START_YEAR, all_cities=None):
    """Rebuild raw_daily, rejects and daily from the raw files.

    Only the given cities are replaced, so running it twice on the same files
    leaves the tables exactly as they were. all_cities is the full station
    list (when loading a subset) so the stations table stays complete.
    """
    db.write_stations(conn, all_cities or cities)
    summary = {}
    for city in cities:
        stations, raw_rows, rejects, files = [], [], [], []
        for seg in city["segments"]:
            by_date, bad, f = load_station(seg["stn_id"], raw_dir, start_year)
            stations.append((seg["stn_id"], by_date))
            raw_rows.extend(by_date.values())
            rejects.extend(bad)
            files.extend(f)
        daily = stitch(city["slug"], stations, start_year)
        stn_ids = [s["stn_id"] for s in city["segments"]]
        db.replace_city(conn, city["slug"], stn_ids, files, raw_rows, rejects, daily)
        summary[city["slug"]] = dict(files=len(files), raw=len(raw_rows), rejects=len(rejects), daily=len(daily))
        log.info("load %s: %d files, %d raw rows, %d daily rows, %d rejects",
                 city["slug"], len(files), len(raw_rows), len(daily), len(rejects))
    return summary
