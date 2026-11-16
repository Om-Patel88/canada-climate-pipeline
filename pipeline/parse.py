import csv
import io
import re
from datetime import date

from .db import MEASURES

# normalised header name for each measurement column we keep
COLUMN_NAMES = {
    "tmax": "max temp",
    "tmin": "min temp",
    "tmean": "mean temp",
    "rain_mm": "total rain",
    "snow_cm": "total snow",
    "precip_mm": "total precip",
    "snow_on_ground_cm": "snow on grnd",
    "gust_kmh": "spd of max gust",
}


def normalise(name):
    # "Max Temp (°C)" -> "max temp", "Max Temp Flag" -> "max temp flag"
    name = name.replace("﻿", "").lower()
    name = re.sub(r"\(.*?\)", " ", name)
    name = re.sub(r"[^a-z0-9]+", " ", name)
    return " ".join(name.split())


def decode(raw):
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # some older downloads come through as Windows-1252
        return raw.decode("cp1252").lstrip("﻿")


def parse_number(text):
    """Returns (value, marker, ok). marker is '<' or '>' for values like '<31'."""
    text = text.strip()
    if not text:
        return None, None, True
    marker = None
    if text[0] in "<>":
        marker, text = text[0], text[1:].strip()
    try:
        return float(text), marker, True
    except ValueError:
        return None, None, False


def _find_columns(header):
    names = [normalise(h) for h in header]
    index = {}
    for i, n in enumerate(names):
        index.setdefault(n, i)

    cols = {}
    for field, base in COLUMN_NAMES.items():
        cols[field] = (index.get(base), index.get(base + " flag"))
    cols["date"] = index.get("date time", index.get("date"))
    cols["year"] = index.get("year")
    cols["month"] = index.get("month")
    cols["day"] = index.get("day")
    cols["station"] = index.get("station name")
    return cols


def _row_date(row, cols):
    i = cols["date"]
    try:
        if i is not None and i < len(row) and row[i].strip():
            return date.fromisoformat(row[i].strip()[:10]).isoformat()
        return date(int(row[cols["year"]]), int(row[cols["month"]]), int(row[cols["day"]])).isoformat()
    except (TypeError, ValueError, IndexError):
        return None


def parse_csv(text, stn_id):
    """Parse one bulk daily CSV.

    Returns (rows, issues, station_name). rows are dicts with one key per
    measure plus a <measure>_flag key; padding rows with no values at all are
    left out. issues are reject dicts for things that could not be parsed.
    """
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None)
    if not header:
        return [], [], None
    cols = _find_columns(header)
    if cols["date"] is None and cols["year"] is None:
        raise ValueError(f"no date column in file for station {stn_id}")

    rows, issues, station_name = [], [], None
    for raw in reader:
        if not any(cell.strip() for cell in raw):
            continue
        d = _row_date(raw, cols)
        if d is None:
            issues.append(dict(stn_id=stn_id, date=None, field="date", value=",".join(raw[:8]),
                               reason="bad_date"))
            continue
        if station_name is None and cols["station"] is not None and cols["station"] < len(raw):
            station_name = raw[cols["station"]].strip() or None

        row = {"stn_id": stn_id, "date": d, "tmean_derived": 0}
        for field in MEASURES:
            vi, fi = cols[field]
            text_value = raw[vi] if vi is not None and vi < len(raw) else ""
            flag = raw[fi].strip() if fi is not None and fi < len(raw) else ""
            flag = flag or None

            value, marker, ok = parse_number(text_value)
            if not ok:
                issues.append(dict(stn_id=stn_id, date=d, field=field, value=text_value.strip(),
                                   reason="unparseable"))
            if flag == "M":
                value = None
            elif flag == "T":
                # trace amount: count it as zero but keep the flag
                value = 0.0
            if marker and not flag:
                flag = marker
            row[field] = value
            row[field + "_flag"] = flag

        if all(row[m] is None for m in MEASURES):
            continue
        rows.append(row)
    return rows, issues, station_name
