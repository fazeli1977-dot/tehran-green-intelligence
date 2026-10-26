# -*- coding: utf-8 -*-
"""
Tehran Green Intelligence — Stage 6: Demo Data module (SAMPLE / NON-REAL).

This module is intentionally independent from the Stage 4/5 modules
(home.py, map_view.py, layout.py, service.py) so that installing it never
overwrites the user's local changes.

What it provides
----------------
* 22 deterministic, reproducible "district" records (district_no 1..22).
* A documented, population-free set of indicators with explicit units.
* CSV export/import (UTF-8 with BOM *only* for the exported CSV, so Excel
  opens Persian correctly; the Python file I/O here always uses plain UTF-8).
* Validation (schema, ranges, uniqueness, determinism) for tests and UI.
* ``get_districts()`` / ``Reload`` hook that is the single place where a real
  API would later plug in (see ``load_districts()`` and ``DATA_SOURCE``).

IMPORTANT DISCLAIMER
--------------------
All values are *synthetic demo values*. The district centroids are an
*invented geography*: a simple synthetic grid placed inside an approximate
Tehran bounding box. They are NOT the real administrative boundaries or the
official centroids of Tehran's 22 municipal districts, and they must never be
used for any real analysis, planning or decision making.
No real population figures are used or invented: this module deliberately has
no population field (see ``NO_POPULATION_NOTE``).

Units
-----
district_no        integer, 1..22             (label only, synthetic mapping)
name_fa / name_en  text                      (invented "نمونه/ Demo" names)
centroid_lat       decimal degrees WGS84     (invented synthetic grid)
centroid_lon       decimal degrees WGS84     (invented synthetic grid)
vegetation_pct     percent, 0..100           (share of district area)
impervious_pct     percent, 0..100           (hard/canopy-free sealed surface)
lst_c              degrees Celsius           (mean sample land-surface temperature)
heat_index         index, 0..100             (composite heat-stress index)
shade_deficit_pct  percent, 0..100           (share of pedestrian area lacking shade)
green_score        score, 0..100             (composite green-intelligence score)
priority_score     score, 0..100             (intervention priority, see below)
data_status        text                      (always "SAMPLE_NON_REAL")
"""
from __future__ import annotations

import csv
import io
import math
import os
import random
from typing import Any, Dict, List

# ---------------------------------------------------------------------------
# Constants / documentation
# ---------------------------------------------------------------------------
STAGE = 6
SCHEMA_VERSION = "stage6-demo-1"
DATA_STATUS = "SAMPLE_NON_REAL"
DATA_STATUS_FA = "نمونه — غیرواقعی"
DATA_STATUS_EN = "SAMPLE — NOT REAL"

# The single integration point for a future real data source. Set this to
# "api" (and implement ``fetch_districts_from_api``) to switch the UI to real
# data without touching home.py; the default is the local deterministic demo.
DATA_SOURCE = "demo"  # "demo" | "api"

NO_POPULATION_NOTE_FA = (
    "این ماژول هیچ داده جمعیتی ندارد و جمعیت واقعی نه استفاده و نه ساختگی‌سازی می‌شود."
)
NO_POPULATION_NOTE_EN = (
    "This module contains no population data; real population is neither used "
    "nor fabricated."
)
GEO_DISCLAIMER_FA = (
    "جغرافیا ساختگی است: مراکز مناطق و نام‌ها یک شبکه نمونه‌سازی‌شده در جعبه "
    "محیطی تقریبی تهران هستند و با مرزهای رسمی مناطق ۲۲گانه یکسان نیستند."
)
GEO_DISCLAIMER_EN = (
    "Invented geography: district centroids and names are a synthetic grid inside "
    "an approximate Tehran bounding box; they are not the official boundaries or "
    "centroids of the 22 municipal districts."
)

# Invented, deterministic dataset RNG seed and reference date.
DEMO_SEED = 20240601
REFERENCE_DATE = "1403-03-12 (2024-06-01) — fictitious demo reference date"

# Approximate Tehran bbox (SAMPLE container only, not a boundary).
TEHRAN_BBOX = {"min_lat": 35.58, "max_lat": 35.81,
               "min_lon": 51.14, "max_lon": 51.60}

DEFAULT_CSV_NAME = "tehran_districts_demo_stage6.csv"

INTERVENTIONS = [
    ("Tree corridor + shade structures", "کریدور درختکاری + سازه سایه‌بان"),
    ("Pocket park on vacant lot", "پارک جیبی در زمین بلااستفاده"),
    ("Cool / reflective roofing", "بام بازتابنده (سرد)"),
    ("Permeable pavement retrofit", "کف‌سازی نفوذپذیر"),
    ("Green facade on south walls", "نمای سبز دیوارهای جنوبی"),
    ("Street-tree pit expansion", "توسعه چاله درختان خیابانی"),
    ("Urban orchard / mini forest", "باغ شهری / مینی‌جنگل"),
]

FIELDS = [
    "district_no", "name_fa", "name_en",
    "centroid_lat", "centroid_lon",
    "vegetation_pct", "impervious_pct", "lst_c",
    "heat_index", "shade_deficit_pct", "green_score", "priority_score",
    "intervention_fa", "intervention_en", "data_status",
]

# Declarative schema: (field, type, min, max, integer?) — min/max None = unbounded
SCHEMA: Dict[str, Dict[str, Any]] = {
    "district_no":       {"type": int,   "min": 1,    "max": 22},
    "name_fa":           {"type": str,   "min": None, "max": None},
    "name_en":           {"type": str,   "min": None, "max": None},
    "centroid_lat":      {"type": float, "min": TEHRAN_BBOX["min_lat"], "max": TEHRAN_BBOX["max_lat"]},
    "centroid_lon":      {"type": float, "min": TEHRAN_BBOX["min_lon"], "max": TEHRAN_BBOX["max_lon"]},
    "vegetation_pct":    {"type": float, "min": 0.0,  "max": 100.0},
    "impervious_pct":    {"type": float, "min": 0.0,  "max": 100.0},
    "lst_c":             {"type": float, "min": 20.0, "max": 60.0},
    "heat_index":        {"type": float, "min": 0.0,  "max": 100.0},
    "shade_deficit_pct": {"type": float, "min": 0.0,  "max": 100.0},
    "green_score":       {"type": float, "min": 0.0,  "max": 100.0},
    "priority_score":    {"type": float, "min": 0.0,  "max": 100.0},
    "intervention_fa":   {"type": str,   "min": None, "max": None},
    "intervention_en":   {"type": str,   "min": None, "max": None},
    "data_status":       {"type": str,   "min": None, "max": None},
}

CSV_BOM = b"\xef\xbb\xbf"


# ---------------------------------------------------------------------------
# Formulas (population-free, precisely defined)
# ---------------------------------------------------------------------------
def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def compute_green_score(vegetation_pct: float, impervious_pct: float,
                        shade_deficit_pct: float) -> float:
    """green_score = 0.5*vegetation_pct + 0.3*(100-impervious_pct)
    + 0.2*(100-shade_deficit_pct).  Range 0..100."""
    return round(_clamp(0.5 * vegetation_pct + 0.3 * (100.0 - impervious_pct)
                        + 0.2 * (100.0 - shade_deficit_pct)), 1)


def compute_priority(lines: List[Dict[str, Any]]) -> None:
    """priority_score = 100 * normalized rank of need, where
    need = 0.4*(100-green_score) + 0.3*(lst_c - min_lst)/(max_lst-min_lst)*100
    + 0.3*shade_deficit_pct.
    Normalization is *relative to the current 22-record demo dataset*
    (rank-free, min-max), so the highest-need district gets 100 and the
    lowest-need gets 0. Population is never used."""
    if not lines:
        return
    needs = []
    for r in lines:
        needs.append(0.4 * (100.0 - r["green_score"])
                     + 0.3 * r["_lst_norm"]
                     + 0.3 * r["shade_deficit_pct"])
    lo, hi = min(needs), max(needs)
    span = (hi - lo) or 1.0
    for r, need in zip(lines, needs):
        r["priority_score"] = round(_clamp(100.0 * (need - lo) / span), 1)


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------
def _centroid(no: int) -> tuple:
    """Invented synthetic grid: 22 slots arranged in the Tehran bbox.

    Deliberately *not* real district geography — just a stable layout so that
    the demo table/map has distinct, reproducible coordinates.
    """
    idx = no - 1
    cols = 5
    row, col = divmod(idx, cols)
    lat0, lat1 = TEHRAN_BBOX["min_lat"], TEHRAN_BBOX["max_lat"]
    lon0, lon1 = TEHRAN_BBOX["min_lon"], TEHRAN_BBOX["max_lon"]
    # 5 rows worth of slots for 22 items -> rows 0..4
    lat = lat1 - (row + 0.5) * (lat1 - lat0) / 5.0
    lon = lon0 + (col + 0.5) * (lon1 - lon0) / cols
    return round(lat, 5), round(lon, 5)


def _build_records(seed: int = DEMO_SEED) -> List[Dict[str, Any]]:
    """Build the 22 demo records deterministically from ``seed``."""
    rows: List[Dict[str, Any]] = []
    for no in range(1, 23):
        # One independent RNG per district => adding/removing a district
        # never changes the other districts (stable determinism).
        rng = random.Random(seed + no * 7919)
        lat, lon = _centroid(no)
        # Gentle north->south gradient (north Tehran is greener in the demo).
        northness = (lat - TEHRAN_BBOX["min_lat"]) / (TEHRAN_BBOX["max_lat"] - TEHRAN_BBOX["min_lat"])
        veg = _clamp(rng.uniform(6.0, 30.0) - 8.0 * (1.0 - northness))
        imp = min(
            _clamp(rng.uniform(45.0, 88.0) + 6.0 * (1.0 - northness)),
            100.0 - veg,
        )
        lst = 36.0 + 0.20 * imp - 0.15 * veg + rng.uniform(-1.5, 1.5)
        shade = _clamp(rng.uniform(25.0, 80.0) - 15.0 * northness)
        heat = _clamp(0.45 * lst * 2 - 0.8 * veg + 12.0 + rng.uniform(-3.0, 3.0))
        inter_fa, inter_en = INTERVENTIONS[(no - 1) % len(INTERVENTIONS)][1], \
            INTERVENTIONS[(no - 1) % len(INTERVENTIONS)][0]
        if veg < 12:
            inter_fa, inter_en = INTERVENTIONS[0][1], INTERVENTIONS[0][0]
        rows.append({
            "district_no": no,
            "name_fa": f"منطقه {no} (نمونه)",
            "name_en": f"District {no} (Demo)",
            "centroid_lat": lat,
            "centroid_lon": lon,
            "vegetation_pct": round(veg, 1),
            "impervious_pct": round(imp, 1),
            "lst_c": round(lst, 1),
            "heat_index": round(heat, 1),
            "shade_deficit_pct": round(shade, 1),
            "intervention_fa": inter_fa,
            "intervention_en": inter_en,
            "data_status": DATA_STATUS,
            "_lst_norm": 0.0,
        })
    lsts = [r["lst_c"] for r in rows]
    lo, hi = min(lsts), max(lsts)
    span = (hi - lo) or 1.0
    for r in rows:
        r["_lst_norm"] = 100.0 * (r["lst_c"] - lo) / span
        r["green_score"] = compute_green_score(
            r["vegetation_pct"], r["impervious_pct"], r["shade_deficit_pct"])
    compute_priority(rows)
    for r in rows:
        r.pop("_lst_norm", None)
    return rows


_CACHE: List[Dict[str, Any]] | None = None


def get_districts(reload: bool = False) -> List[Dict[str, Any]]:
    """Return the 22 demo district records (copies, safe to mutate).

    This is the ONLY function the UI needs; it is also the future hook for a
    real API (see ``load_districts``).
    """
    return load_districts(reload=reload, source=DATA_SOURCE)


def load_districts(reload: bool = False, source: str | None = None) -> List[Dict[str, Any]]:
    """Load records from the configured data source.

    ``source="demo"``  -> deterministic local generator (default, offline)
    ``source="api"``   -> not implemented yet; raises DemoDataError with a
                          clear message so a failure is never silent.
    """
    global _CACHE
    source = source or DATA_SOURCE
    if source == "api":
        return fetch_districts_from_api()
    if _CACHE is None or reload:
        _CACHE = _build_records()
        errors = validate_records(_CACHE)
        if errors:  # never hand invalid data to the UI
            raise DemoDataError("; ".join(errors))
    return [dict(r) for r in _CACHE]


def fetch_districts_from_api(*_args, **_kwargs) -> List[Dict[str, Any]]:
    """Placeholder for the future real-API connection.

    To connect real data later: implement this function to return a list of
    dicts with exactly ``FIELDS`` (see SCHEMA) and set ``DATA_SOURCE = "api"``.
    No dependency on this project's Stage 4/5 modules is required.
    """
    raise DemoDataError(
        "DATA_SOURCE='api' is not implemented yet. Replace "
        "fetch_districts_from_api() with your real data adapter that returns "
        f"the fields {FIELDS}."
    )


class DemoDataError(RuntimeError):
    """Raised when demo data is invalid or the configured source is missing."""


# ---------------------------------------------------------------------------
# Aggregations (population-free)
# ---------------------------------------------------------------------------
def aggregate(rows: List[Dict[str, Any]]) -> Dict[str, float]:
    """Simple indicators over the given rows. Population is never used.

    district_count            number of rows included
    veg_mean_pct              arithmetic mean of vegetation_pct (district mean,
                              unweighted — NO population or area weighting)
    impervious_mean_pct       arithmetic mean of impervious_pct
    lst_mean_c                arithmetic mean of lst_c (°C)
    lst_max_c                 max lst_c (°C)
    shade_deficit_mean_pct    arithmetic mean of shade_deficit_pct
    green_score_mean          arithmetic mean of green_score
    priority_high_count       number of rows with priority_score >= 70 (demo scale)
    """
    n = len(rows)
    if n == 0:
        return {"district_count": 0, "veg_mean_pct": 0.0, "impervious_mean_pct": 0.0,
                "lst_mean_c": 0.0, "lst_max_c": 0.0, "shade_deficit_mean_pct": 0.0,
                "green_score_mean": 0.0, "priority_high_count": 0.0}

    def mean(key: str) -> float:
        return round(sum(float(r[key]) for r in rows) / n, 1)

    return {
        "district_count": n,
        "veg_mean_pct": mean("vegetation_pct"),
        "impervious_mean_pct": mean("impervious_pct"),
        "lst_mean_c": mean("lst_c"),
        "lst_max_c": round(max(float(r["lst_c"]) for r in rows), 1),
        "shade_deficit_mean_pct": mean("shade_deficit_pct"),
        "green_score_mean": mean("green_score"),
        "priority_high_count": sum(1 for r in rows if float(r["priority_score"]) >= 70.0),
    }


# ---------------------------------------------------------------------------
# Filtering (used by the UI and tests)
# ---------------------------------------------------------------------------
def filter_records(rows: List[Dict[str, Any]], min_vegetation: float = 0.0,
                   max_lst: float = 60.0, min_priority: float = 0.0) -> List[Dict[str, Any]]:
    return [r for r in rows
            if float(r["vegetation_pct"]) >= float(min_vegetation)
            and float(r["lst_c"]) <= float(max_lst)
            and float(r["priority_score"]) >= float(min_priority)]


# ---------------------------------------------------------------------------
# CSV
# ---------------------------------------------------------------------------
def to_csv_text(rows: List[Dict[str, Any]], with_bom: bool = True) -> str:
    """Serialize rows to CSV text. ``with_bom`` prepends U+FEFF so that Excel
    detects UTF-8; the rest of the project's Python file I/O stays BOM-free."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\r\n",
                            extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r.get(k, "") for k in FIELDS})
    text = buf.getvalue()
    return ("\ufeff" + text) if with_bom else text


def write_csv(path: str, rows: List[Dict[str, Any]] | None = None) -> str:
    """Write the CSV to ``path`` as UTF-8 **with BOM** (Excel-friendly)."""
    rows = get_districts() if rows is None else rows
    text = to_csv_text(rows, with_bom=True)
    parent = os.path.dirname(os.path.abspath(path))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    # utf-8-sig writes exactly one BOM at the start and nothing else changes.
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(text[1:])  # BOM is added by the codec itself
    return path


def read_csv(path: str) -> List[Dict[str, Any]]:
    """Read a CSV produced by ``write_csv`` (BOM tolerated, plain UTF-8 ok)."""
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        out = []
        for row in reader:
            rec: Dict[str, Any] = {}
            for k in FIELDS:
                v = row.get(k, "")
                if k == "district_no":
                    rec[k] = int(float(v))
                elif SCHEMA[k]["type"] is float:
                    rec[k] = float(v)
                else:
                    rec[k] = v
            out.append(rec)
    return out


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate_records(rows: List[Dict[str, Any]]) -> List[str]:
    """Return a list of human-readable errors (empty list == valid).

    Checks: exact 22 records, unique district_no 1..22, field schema and
    numeric ranges, data_status labelling, the green_score formula and the
    priority range. Does not raise, so both tests and UI can use it.
    """
    errors: List[str] = []
    if not isinstance(rows, list):
        return ["records must be a list"]
    if len(rows) != 22:
        errors.append(f"expected 22 district records, got {len(rows)}")
    seen = []
    for i, r in enumerate(rows):
        tag = f"row[{i}]"
        missing = [f for f in FIELDS if f not in r]
        if missing:
            errors.append(f"{tag}: missing fields {missing}")
            continue
        no = r["district_no"]
        if not isinstance(no, int) or not (1 <= no <= 22):
            errors.append(f"{tag}: district_no {no!r} outside 1..22")
        seen.append(no)
        for field, spec in SCHEMA.items():
            v = r[field]
            if spec["type"] is int:
                if not isinstance(v, int) or isinstance(v, bool):
                    errors.append(f"{tag}.{field}: not int ({v!r})")
            elif spec["type"] is float:
                if isinstance(v, bool) or not isinstance(v, (int, float)) or \
                        math.isnan(float(v)) or math.isinf(float(v)):
                    errors.append(f"{tag}.{field}: not finite number ({v!r})")
                    continue
                lo, hi = spec["min"], spec["max"]
                if lo is not None and float(v) < lo - 1e-9:
                    errors.append(f"{tag}.{field}: {v} < {lo}")
                if hi is not None and float(v) > hi + 1e-9:
                    errors.append(f"{tag}.{field}: {v} > {hi}")
            else:
                if not isinstance(v, str) or not v.strip():
                    errors.append(f"{tag}.{field}: empty/non-string")
        if r.get("data_status") != DATA_STATUS:
            errors.append(f"{tag}.data_status must be {DATA_STATUS!r}")
        if not all(isinstance(r.get(f), str) and r.get(f).strip() for f in
                   ("name_fa", "name_en", "intervention_fa", "intervention_en")):
            errors.append(f"{tag}: bilingual name/intervention missing")
        if "population" in r or any("population" in str(k).lower() for k in r):
            errors.append(f"{tag}: population field is forbidden in this module")
        # formula check
        expect = compute_green_score(r["vegetation_pct"], r["impervious_pct"],
                                     r["shade_deficit_pct"])
        if abs(float(r["green_score"]) - expect) > 0.051:
            errors.append(f"{tag}: green_score {r['green_score']} != formula {expect}")
    if sorted(seen) != list(range(1, 23)):
        errors.append(f"district_no values are not exactly 1..22 unique: {sorted(seen)}")
    return errors


def is_deterministic() -> bool:
    """True if a fresh generation equals the cached/default dataset exactly."""
    return _build_records() == _build_records() and _build_records() == get_districts()
