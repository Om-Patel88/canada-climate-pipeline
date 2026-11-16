from datetime import date

from . import config


def run_checks(conn, slugs, today=None, start_year=config.START_YEAR):
    """Returns (failures, warnings). Failures should stop the pipeline."""
    today = today or date.today()
    failures, warnings = [], []

    dupes = conn.execute(
        "SELECT city, date, COUNT(*) FROM daily GROUP BY city, date HAVING COUNT(*) > 1").fetchall()
    if dupes:
        failures.append(f"{len(dupes)} duplicate (city, date) rows in daily")

    for slug in slugs:
        n, last = conn.execute("SELECT COUNT(*), MAX(date) FROM daily WHERE city = ?", (slug,)).fetchone()
        if not n:
            failures.append(f"{slug}: no rows in daily")
            continue
        age = (today - date.fromisoformat(last)).days
        if age > config.MAX_DATA_AGE_DAYS:
            failures.append(f"{slug}: latest data is {last}, {age} days old")

        low = conn.execute(
            "SELECT year, temp_share FROM completeness WHERE city = ? AND year BETWEEN ? AND ? "
            "AND temp_share < ? ORDER BY year",
            (slug, start_year, today.year - 1, config.MIN_YEAR_COMPLETENESS)).fetchall()
        # years before the first year with data never make it into completeness
        have = {r[0] for r in conn.execute("SELECT year FROM completeness WHERE city = ?", (slug,))}
        missing = [y for y in range(start_year, today.year) if y not in have]
        bad = [f"{y}:{s:.2f}" for y, s in low] + [f"{y}:0.00" for y in missing]
        if bad:
            warnings.append(f"{slug}: temperature completeness below {config.MIN_YEAR_COMPLETENESS:.0%} "
                            f"in {len(bad)} years ({', '.join(bad[:8])}{', ...' if len(bad) > 8 else ''})")

    marks = ", ".join("?" * len(slugs))
    raw = conn.execute(
        f"SELECT COUNT(*) FROM raw_daily WHERE stn_id IN (SELECT stn_id FROM stations WHERE city IN ({marks}))",
        slugs).fetchone()[0]
    rejected = conn.execute(
        f"SELECT COUNT(*) FROM rejects WHERE stn_id IN (SELECT stn_id FROM stations WHERE city IN ({marks}))",
        slugs).fetchone()[0]
    rate = rejected / raw if raw else 0.0
    if rate >= config.MAX_REJECT_RATE:
        failures.append(f"reject rate {rate:.2%} ({rejected} of {raw} rows)")
    return failures, warnings, {"raw_rows": raw, "rejects": rejected, "reject_rate": rate}


def format_report(failures, warnings, stats):
    lines = [f"check: {stats['raw_rows']} raw rows, {stats['rejects']} rejects ({stats['reject_rate']:.3%})"]
    lines += [f"  FAIL {m}" for m in failures]
    lines += [f"  warn {m}" for m in warnings]
    lines.append("check: " + ("FAILED" if failures else "ok"))
    return "\n".join(lines)
