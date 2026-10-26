# -*- coding: utf-8 -*-
"""
Tehran Green Intelligence — Stage 5: Map view module.

Independent module that generates SAMPLE (non-real) Tehran data:
- city border layer
- 22 approximate districts layer
- sample points: "hotspots" and "vegetation-deficit" spots

All geometries are simple/approximate and explicitly marked as SAMPLE data
in the UI. Do NOT present this as real data.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, asdict
from typing import List, Dict, Any

# ---------------------------------------------------------------------------
# Minimal dependency note:
# We only build plain Python dicts here; the Streamlit/pydeck layer in home.py
# consumes them. No geopandas / folium needed.
# ---------------------------------------------------------------------------

# Approximate Tehran bounding box (SAMPLE, for demo purposes only)
TEHRAN_CENTER = (35.7000, 51.4000)  # lat, lon
TEHRAN_BBOX = {
    "min_lat": 35.55,
    "max_lat": 35.83,
    "min_lon": 51.10,
    "max_lon": 51.65,
}

LAYER_HOTSPOT = "hotspots"
LAYER_VEGETATION = "vegetation_deficit"
LAYER_DISTRICTS = "districts"
LAYER_BORDER = "border"

HOTSPOT_COLOR = [230, 57, 70, 180]        # red
VEGETATION_COLOR = [42, 157, 143, 180]    # teal


@dataclass
class SamplePoint:
    id: str
    name_en: str
    name_fa: str
    lat: float
    lon: float
    district: int
    kind: str  # "hotspot" | "vegetation_deficit"
    lst_c: float            # land surface temperature (sample)
    vegetation_pct: float   # sample vegetation cover %
    impervious_pct: float   # sample impervious surface %
    heat_index: float       # sample heat index 0..100
    shade_deficit: float    # sample shade deficit 0..1
    intervention_en: str
    intervention_fa: str

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return d


def _district_center(i: int) -> tuple:
    """Very rough pseudo-grid placement of 22 districts inside the bbox (SAMPLE)."""
    rng = random.Random(1000 + i)
    lat = TEHRAN_BBOX["min_lat"] + (i % 5) * 0.06 + rng.uniform(-0.01, 0.01)
    lon = TEHRAN_BBOX["min_lon"] + (i // 5) * 0.11 + rng.uniform(-0.02, 0.02)
    return lat, lon


def get_city_border() -> Dict[str, Any]:
    """Simple approximate octagonal city border polygon (SAMPLE)."""
    lat0, lon0 = TEHRAN_CENTER
    rx = (TEHRAN_BBOX["max_lon"] - TEHRAN_BBOX["min_lon"]) / 2 * 0.95
    ry = (TEHRAN_BBOX["max_lat"] - TEHRAN_BBOX["min_lat"]) / 2 * 0.95
    ring = []
    for k in range(8):
        ang = math.pi / 4 * k + math.pi / 8
        ring.append([lon0 + rx * math.cos(ang), lat0 + ry * math.sin(ang)])
    ring.append(ring[0])
    return {
        "type": "Feature",
        "properties": {"name_en": "Tehran (sample border)", "name_fa": "تهران (مرز نمونه)"},
        "geometry": {"type": "Polygon", "coordinates": [ring]},
    }


def get_districts() -> List[Dict[str, Any]]:
    """22 approximate square district polygons (SAMPLE)."""
    feats = []
    for i in range(1, 23):
        clat, clon = _district_center(i)
        dlat, dlon = 0.028, 0.05
        ring = [
            [clon - dlon, clat - dlat],
            [clon + dlon, clat - dlat],
            [clon + dlon, clat + dlat],
            [clon - dlon, clat + dlat],
            [clon - dlon, clat - dlat],
        ]
        feats.append({
            "type": "Feature",
            "properties": {"district": i, "name_en": f"District {i}", "name_fa": f"منطقه {i}"},
            "geometry": {"type": "Polygon", "coordinates": [ring]},
        })
    return feats


def get_sample_points(n_per_kind: int = 8) -> List[SamplePoint]:
    """Generate sample hotspot / vegetation-deficit points (SAMPLE data)."""
    rng = random.Random(42)
    interventions = [
        ("Tree corridor + shade structures", "کریدور درختکاری + سازه‌های سایه‌بان"),
        ("Pocket park on vacant lot", "پارک جیبی در زمین بلااستفاده"),
        ("Cool / reflective roofing", "بام بازتابنده (سرد)"),
        ("Permeable pavement retrofit", "کفسازی نفوذپذیر"),
        ("Green facade on south walls", "نمای سبز دیوارهای جنوبی"),
    ]
    points: List[SamplePoint] = []
    for k in range(n_per_kind):
        for kind in (LAYER_HOTSPOT, LAYER_VEGETATION):
            i = rng.randint(1, 22)
            clat, clon = _district_center(i)
            lat = clat + rng.uniform(-0.02, 0.02)
            lon = clon + rng.uniform(-0.035, 0.035)
            veg = rng.uniform(3, 18) if kind == LAYER_HOTSPOT else rng.uniform(4, 15)
            imp = 100 - veg - rng.uniform(20, 45)
            lst = rng.uniform(42, 52) if kind == LAYER_HOTSPOT else rng.uniform(38, 48)
            heat = min(100.0, imp * 0.7 + (lst - 35) * 2.0)
            shade = rng.uniform(0.45, 0.9)
            ie, ifa = rng.choice(interventions)
            tag = f"{kind[:3].upper()}-{k+1:02d}"
            points.append(SamplePoint(
                id=tag,
                name_en=f"Sample {kind.replace('_',' ')} {k+1}",
                name_fa=f"نقطه نمونه {kind.replace('_',' ')} {k+1}",
                lat=round(lat, 5), lon=round(lon, 5),
                district=i, kind=kind,
                lst_c=round(lst, 1),
                vegetation_pct=round(veg, 1),
                impervious_pct=round(min(95.0, imp), 1),
                heat_index=round(heat, 1),
                shade_deficit=round(shade, 2),
                intervention_en=ie, intervention_fa=ifa,
            ))
    return points


def get_points_as_features(points: List[SamplePoint] | None = None) -> List[Dict[str, Any]]:
    points = points if points is not None else get_sample_points()
    return [{
        "type": "Feature",
        "properties": p.to_dict(),
        "geometry": {"type": "Point", "coordinates": [p.lon, p.lat]},
    } for p in points]


def get_sample_data() -> Dict[str, Any]:
    """Bundle everything home.py needs."""
    return {
        "center": {"lat": TEHRAN_CENTER[0], "lon": TEHRAN_CENTER[1]},
        "bbox": TEHRAN_BBOX,
        "border": get_city_border(),
        "districts": get_districts(),
        "points": get_sample_points(),
        "point_features": get_points_as_features(),
    }


def get_point_by_id(pid: str, points: List[SamplePoint] | None = None) -> SamplePoint | None:
    points = points if points is not None else get_sample_points()
    for p in points:
        if p.id == pid:
            return p
    return None


def point_options(points: List[SamplePoint] | None = None) -> List[str]:
    """Labels for the selectbox fallback (click-select in pydeck is unreliable)."""
    points = points if points is not None else get_sample_points()
    return [f"{p.id} — {p.name_en} / {p.name_fa} ({p.kind})" for p in points]
