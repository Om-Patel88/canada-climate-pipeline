import argparse
import logging
import sys
import time
from pathlib import Path

from . import clean, config, db, export, ingest, quality, transform

log = logging.getLogger("pipeline")

STAGES = ["run", "ingest", "load", "transform", "export", "check"]


def parse_args(argv):
    p = argparse.ArgumentParser(prog="python -m pipeline",
                                description="Download, clean and summarise ECCC daily climate data.")
    p.add_argument("stage", choices=STAGES)
    p.add_argument("--city", action="append", help="only this city slug (can repeat)")
    p.add_argument("--refresh", action="store_true", help="re-download files even if cached")
    p.add_argument("--db", type=Path, default=config.DB_PATH)
    p.add_argument("--raw-dir", type=Path, default=config.RAW_DIR)
    p.add_argument("--out-dir", type=Path, default=config.OUT_DIR)
    p.add_argument("--stations", type=Path, default=config.STATIONS_FILE)
    p.add_argument("--start-year", type=int, default=config.START_YEAR)
    return p.parse_args(argv)


def main(argv=None, fetch=ingest.http_fetch, today=None, now=None, sleep=time.sleep):
    args = parse_args(argv)
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                            datefmt="%H:%M:%S")

    all_cities = config.load_stations(args.stations)
    cities = all_cities
    if args.city:
        known = {c["slug"] for c in all_cities}
        unknown = set(args.city) - known
        if unknown:
            log.error("unknown city: %s (known: %s)", ", ".join(sorted(unknown)), ", ".join(sorted(known)))
            return 2
        cities = [c for c in all_cities if c["slug"] in args.city]
    slugs = [c["slug"] for c in cities]

    conn = db.connect(args.db)
    stages = ["ingest", "load", "transform", "check", "export"] if args.stage == "run" else [args.stage]
    status = 0
    try:
        for stage in stages:
            t0 = time.perf_counter()
            if stage == "ingest":
                stats = ingest.ingest(conn, cities, args.raw_dir, fetch=fetch, today=today,
                                      refresh=args.refresh, sleep=sleep, start_year=args.start_year)
                log.info("ingest: %(fetched)d fetched, %(cached)d cached, %(failed)d failed", stats)
            elif stage == "load":
                clean.load(conn, cities, args.raw_dir, args.start_year, all_cities=all_cities)
            elif stage == "transform":
                transform.run(conn, start_year=args.start_year)
            elif stage == "check":
                failures, warnings, stats = quality.run_checks(conn, slugs, today, args.start_year)
                print(quality.format_report(failures, warnings, stats))
                if failures:
                    status = 1
            elif stage == "export":
                export.export(conn, args.out_dir, slugs if args.city else None, now=now)
            log.info("stage %s took %.1fs", stage, time.perf_counter() - t0)
            if status:
                log.error("%s failed, skipping the remaining stages", stage)
                break
    finally:
        conn.close()
    return status


if __name__ == "__main__":
    sys.exit(main())
