import json
import logging
import os
from datetime import date, datetime, timezone

from . import config

log = logging.getLogger(__name__)

RECORD_ORDER = ["hottest_day", "coldest_day", "wettest_day", "snowiest_day", "warmest_year", "coldest_year"]


def rnd(v, digits=1):
    if v is None:
        return None
    # adding 0.0 turns -0.0 into 0.0 so it doesn't show up as "-0.0" in the JSON
    return round(v, digits) + 0.0


def col(rows, key, digits=None):
    if digits is None:
        return [r[key] for r in rows]
    return [rnd(r[key], digits) for r in rows]


def flag(rows, key):
    return [bool(r[key]) for r in rows]


def dumps(obj, pretty=False):
    if pretty:
        return json.dumps(obj, sort_keys=True, indent=1, ensure_ascii=False) + "\n"
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"


def write_if_changed(path, text):
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return True


def city_data(conn, slug):
    q = lambda sql, *args: conn.execute(sql, args).fetchall()
    b0, b1 = config.BASELINE

    annual = q("""
        SELECT a.year, a.tmean, x.anomaly, x.anomaly_rolling, a.precip, a.rain, a.snow,
               a.frost_days, a.hot_days, a.complete
        FROM annual a JOIN annual_anomaly x ON x.city = a.city AND x.year = a.year
        WHERE a.city = ? ORDER BY a.year""", slug)

    monthly = q("""
        SELECT m.year, m.month, m.tmean, m.precip, m.snow, m.complete,
               CASE WHEN m.complete THEN m.tmean - n.tmean END AS anomaly
        FROM monthly m
        LEFT JOIN normals_monthly n ON n.city = m.city AND n.month = m.month AND n.period = ?
        WHERE m.city = ? ORDER BY m.year, m.month""", f"{b0}-{b1}", slug)

    normals = {}
    for period in [r[0] for r in q("SELECT period FROM periods ORDER BY period")]:
        rows = {r["month"]: r for r in q(
            "SELECT * FROM normals_monthly WHERE city = ? AND period = ?", slug, period)}
        normals[period] = {
            k: [rnd(rows[m][k], 1) if m in rows else None for m in range(1, 13)]
            for k in ("tmean", "precip", "snow")
        }

    base = {r["doy"]: r for r in q(
        "SELECT * FROM doy_normals WHERE city = ? AND period = ?", slug, f"{b0}-{b1}")}
    allyrs = {r["doy"]: r for r in q(
        "SELECT * FROM doy_normals WHERE city = ? AND period = 'all'", slug)}

    def doy_col(src, key, digits=1):
        vals = [src[d][key] if d in src else None for d in range(1, 367)]
        return vals if digits is None else [rnd(v, digits) for v in vals]

    doy = {
        "tmax_mean": doy_col(base, "tmax_mean"),
        "tmin_mean": doy_col(base, "tmin_mean"),
        "p10": doy_col(base, "p10"),
        "p90": doy_col(base, "p90"),
        "rec_high": doy_col(allyrs, "rec_high"),
        "rec_high_year": doy_col(allyrs, "rec_high_year", None),
        "rec_low": doy_col(allyrs, "rec_low"),
        "rec_low_year": doy_col(allyrs, "rec_low_year", None),
    }

    days = q("SELECT date, tmax, tmin, precip_mm FROM daily WHERE city = ? ORDER BY date", slug)
    daily = {"start": None, "tmax": [], "tmin": [], "precip": []}
    if days:
        start = date.fromisoformat(days[0]["date"])
        end = date.fromisoformat(days[-1]["date"])
        n = (end - start).days + 1
        tmax, tmin, precip = [None] * n, [None] * n, [None] * n
        for r in days:
            i = (date.fromisoformat(r["date"]) - start).days
            tmax[i], tmin[i], precip[i] = rnd(r["tmax"]), rnd(r["tmin"]), rnd(r["precip_mm"])
        daily = {"start": start.isoformat(), "tmax": tmax, "tmin": tmin, "precip": precip}

    return {
        "slug": slug,
        "annual": {
            "year": col(annual, "year"),
            "tmean": col(annual, "tmean", 2),
            "anomaly": col(annual, "anomaly", 2),
            "anomaly_rolling": col(annual, "anomaly_rolling", 2),
            "precip": col(annual, "precip", 1),
            "rain": col(annual, "rain", 1),
            "snow": col(annual, "snow", 1),
            "frost_days": col(annual, "frost_days"),
            "hot_days": col(annual, "hot_days"),
            "complete": flag(annual, "complete"),
        },
        "monthly": {
            "year": col(monthly, "year"),
            "month": col(monthly, "month"),
            "tmean": col(monthly, "tmean", 2),
            "anomaly": col(monthly, "anomaly", 2),
            "precip": col(monthly, "precip", 1),
            "snow": col(monthly, "snow", 1),
            "complete": flag(monthly, "complete"),
        },
        "normals": normals,
        "doy": doy,
        "daily": daily,
    }


def build_meta(conn, slugs):
    q = lambda sql, *args: conn.execute(sql, args).fetchall()
    cities, trends, records, completeness = [], {}, {}, {}
    for slug in slugs:
        c = q("SELECT * FROM cities WHERE slug = ?", slug)[0]
        first, last, rows = q("SELECT MIN(date), MAX(date), COUNT(*) FROM daily WHERE city = ?", slug)[0]
        stations = [
            {"stn_id": s["stn_id"], "climate_id": s["climate_id"], "name": s["name"],
             "first_date": s["first_date"], "last_date": s["last_date"], "rows": s["rows"]}
            for s in q("""
                SELECT s.stn_id, s.climate_id, s.name, MIN(r.date) AS first_date,
                       MAX(r.date) AS last_date, COUNT(r.date) AS rows
                FROM stations s LEFT JOIN raw_daily r ON r.stn_id = s.stn_id
                WHERE s.city = ? GROUP BY s.stn_id ORDER BY s.seq""", slug)
        ]
        cities.append({"slug": slug, "name": c["name"], "province": c["province"],
                       "lat": c["lat"], "lon": c["lon"], "first_date": first, "last_date": last,
                       "rows": rows, "stations": stations})

        trends[slug] = {r["period"]: {"slope_per_decade": rnd(r["slope_per_decade"], 3), "n": r["n"],
                                      "first_year": r["first_year"], "last_year": r["last_year"]}
                        for r in q("SELECT * FROM trends WHERE city = ?", slug)}

        recs = {r["kind"]: r for r in q("SELECT * FROM records WHERE city = ?", slug)}
        records[slug] = [{"kind": k, "value": rnd(recs[k]["value"], 2), "date": recs[k]["date"]}
                         for k in RECORD_ORDER if k in recs]

        comp = q("SELECT year, temp_share, precip_share FROM completeness WHERE city = ? ORDER BY year", slug)
        completeness[slug] = {"years": col(comp, "year"), "temp": col(comp, "temp_share", 3),
                              "precip": col(comp, "precip_share", 3)}

    totals = {
        "raw_rows": q("SELECT COUNT(*) FROM raw_daily")[0][0],
        "daily_rows": q("SELECT COUNT(*) FROM daily")[0][0],
        "rejects": q("SELECT COUNT(*) FROM rejects")[0][0],
        "files": q("SELECT COUNT(*) FROM raw_files")[0][0],
    }
    return {
        "baseline": list(config.BASELINE),
        "source": config.SOURCE,
        "cities": cities,
        "totals": totals,
        "trends": trends,
        "records": records,
        "completeness": completeness,
    }


def export(conn, out_dir, slugs=None, now=None):
    """Write docs/data. Files are only rewritten when their content changes,
    and meta.json keeps its old generated_at if nothing else changed."""
    if slugs is None:
        slugs = [r[0] for r in conn.execute(
            "SELECT DISTINCT c.slug FROM cities c JOIN daily d ON d.city = c.slug ORDER BY c.slug")]
    # meta always describes every city that has data, not just the ones exported now
    all_slugs = [r[0] for r in conn.execute(
        "SELECT DISTINCT c.slug FROM cities c JOIN daily d ON d.city = c.slug ORDER BY c.slug")]

    changed = []
    for slug in slugs:
        if write_if_changed(out_dir / f"{slug}.json", dumps(city_data(conn, slug))):
            changed.append(f"{slug}.json")

    meta = build_meta(conn, all_slugs)
    meta_path = out_dir / "meta.json"
    old = None
    if meta_path.exists():
        try:
            old = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError:
            old = None
    old_stamp = old.pop("generated_at", None) if old else None
    if not changed and old == json.loads(dumps(meta)) and old_stamp:
        meta["generated_at"] = old_stamp
    else:
        now = now or datetime.now(timezone.utc)
        meta["generated_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if write_if_changed(meta_path, dumps(meta, pretty=True)):
        changed.append("meta.json")
    log.info("export: %d files changed%s", len(changed), f" ({', '.join(changed)})" if changed else "")
    return changed
