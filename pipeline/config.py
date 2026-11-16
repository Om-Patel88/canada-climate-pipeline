import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIONS_FILE = ROOT / "stations.json"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "climate.db"
OUT_DIR = ROOT / "docs" / "data"
SQL_DIR = Path(__file__).resolve().parent / "sql"

START_YEAR = 1953
BASELINE = (1961, 1990)
NORMAL_PERIODS = [(1961, 1990), (1991, 2020)]
RECENT_TREND_START = 1980

# validation limits
TEMP_MIN = -60.0
TEMP_MAX = 50.0
PRECIP_MAX = 400.0

# a month counts as complete when at least this share of its days has a value
COMPLETE_FRACTION = 0.8

# quality check thresholds
MAX_DATA_AGE_DAYS = 45
MIN_YEAR_COMPLETENESS = 0.9
MAX_REJECT_RATE = 0.01

USER_AGENT = "canada-climate-pipeline/1.0"
REQUEST_PAUSE = 0.3

SOURCE = {
    "name": "Environment and Climate Change Canada, Historical Climate Data",
    "url": "https://climate.weather.gc.ca/",
    "licence": "Open Government Licence - Canada",
}


def load_stations(path=STATIONS_FILE):
    with open(path, encoding="utf-8") as f:
        cities = json.load(f)["cities"]
    for city in cities:
        # keep segments oldest first, stitching relies on it
        city["segments"].sort(key=lambda s: s["first_year"])
    return cities
