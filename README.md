# canada-climate-pipeline

A small data pipeline that pulls seventy years of daily weather observations for five Canadian cities from Environment and Climate Change Canada, cleans them, loads them into SQLite, and publishes a static dashboard.

**Dashboard:** https://om-patel88.github.io/canada-climate-pipeline/

![dashboard screenshot](docs/screenshot.png)

Cities: Halifax, Montreal, Toronto, Calgary and Vancouver, all from 1953 to the latest day ECCC has published. That is about 132,000 station-days across 375 source files.

## Why

I wanted a pipeline project where the data was real and a bit awkward, not a tidy Kaggle CSV. The ECCC archive is good for that: one file per station per year, quality flags on every value, airports that swapped to a new station id around 2012, and a few holes that you only find once you chart it.

## How it works

```
ECCC bulk CSV  ->  data/raw/<station>/<year>.csv   ingest   (cached, only the current year is re-fetched)
               ->  raw_daily, rejects              load     (parse, validate, one row per station-day)
               ->  daily                           load     (stations stitched into one series per city)
               ->  monthly, annual, normals, ...   transform (plain SQL files, run in order)
               ->  quality report                  check    (fails the run before anything is published)
               ->  docs/data/*.json                export   (what the dashboard reads)
```

Everything is in the Python standard library, so there is nothing to install to run it. SQLite does the heavy lifting: the summary tables are `CREATE TABLE AS` queries in [pipeline/sql](pipeline/sql), including the least-squares trend and the day-of-year records.

A few decisions worth explaining:

- **Re-runnable.** Every stage can be run again without changing the result. Load rebuilds a city's rows from the raw files, the SQL drops and recreates its tables, and the export only rewrites a file when its contents change. A second run downloads five files and produces a byte-identical `docs/data`.
- **Bad values are nulled, not dropped.** If a day has an impossible maximum temperature, the precipitation reading for that day is still fine. Each rejected field goes into a `rejects` table with the reason.
- **Incomplete periods are not averaged.** A month counts only if 80% of its days have a reading, and a year only if all twelve months do. Otherwise a year with a missing winter would look like a heat record.
- **Station changes.** Each city is two stations at the same airport. Where they overlap, the newer station wins field by field and the older one fills its gaps.
- **Trace amounts.** ECCC marks trace precipitation with a `T` flag and a blank or zero value. I store 0.0 and keep the flag.

## Running it

```bash
python -m pipeline run
```

The first run downloads everything (about four minutes, it waits between requests on purpose). After that it takes a few seconds. Stages can be run on their own:

```bash
python -m pipeline ingest --city halifax
python -m pipeline load
python -m pipeline transform
python -m pipeline check
python -m pipeline export
```

To look at the dashboard locally:

```bash
python -m http.server 8000 --directory docs
```

The database ends up at `data/climate.db` if you want to poke at it with `sqlite3`.

## Tests

```bash
python -m pytest -q
```

70 tests, no network. They use small hand-written CSVs in the real ECCC format and cover the parser, each validation rule, station stitching, the caching rules, the SQL (against hand-computed values) and one run of the whole pipeline end to end.

## Keeping it fresh

[.github/workflows/refresh.yml](.github/workflows/refresh.yml) runs the pipeline once a week and commits `docs/data` if anything changed. The raw files are cached between runs so it only fetches the current year.

## Things the data taught me

- Halifax has almost no daily readings from 1954 to 1960. The files exist, the rows are just empty. So the Halifax trend really starts in 1961 and the dashboard shows those years as a gap.
- The old and new stations barely overlap. Calgary is missing nine days in July 2012 between the two, and only Toronto has a day reported by both.
- Vancouver's warmest year is 1958. I assumed that was a bug in my stitching. It is a strong El Niño year and the number is right.
- Halifax's wettest day is 15 August 1971 with 218 mm, which is Hurricane Beth.
- Across 132,000 rows my validation rules rejected nothing. ECCC has clearly already cleaned the archive, so the rules are there as a guard for future runs, and the tests are what prove they work.

## Layout

```
stations.json      cities and their station ids
pipeline/          ingest, parse, clean, db, transform, quality, export
pipeline/sql/      the summary tables
tests/             pytest suite and fixtures
docs/              the dashboard (plain HTML, CSS and D3) and its data
```

## Data source

[Historical Climate Data](https://climate.weather.gc.ca/), Environment and Climate Change Canada, used under the Open Government Licence - Canada. This project is not affiliated with ECCC.
