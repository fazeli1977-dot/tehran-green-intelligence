from datetime import date
import math

import requests

STAC_SEARCH_URL = "https://landsatlook.usgs.gov/stac-server/search"
LANDSAT_COLLECTIONS = ("landsat-c2l2-st", "landsat-c2l2-sr")
TEHRAN_AREA_BBOX = (51.1, 35.5, 51.7, 35.9)
REQUEST_TIMEOUT_SECONDS = 45


class LandsatCatalogError(RuntimeError):
    """Raised when the official Landsat catalog cannot provide valid metadata."""


def _validate_search(start_date: date, end_date: date, bbox: tuple[float, ...]) -> None:
    if start_date > end_date:
        raise ValueError("Start date must not be later than end date.")
    if len(bbox) != 4:
        raise ValueError("Bounding box must contain west, south, east, north.")
    west, south, east, north = bbox
    if not all(math.isfinite(value) for value in bbox):
        raise ValueError("Bounding box coordinates must be finite.")
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Bounding box coordinates are outside valid ranges.")


def search_collection(
    collection: str,
    start_date: date,
    end_date: date,
    bbox: tuple[float, ...] = TEHRAN_AREA_BBOX,
) -> list[dict]:
    if collection not in LANDSAT_COLLECTIONS:
        raise ValueError(f"Unsupported Landsat collection: {collection}")
    _validate_search(start_date, end_date, bbox)

    payload = {
        "collections": [collection],
        "bbox": list(bbox),
        "datetime": (
            f"{start_date.isoformat()}T00:00:00Z/"
            f"{end_date.isoformat()}T23:59:59Z"
        ),
        "limit": 100,
    }
    try:
        response = requests.post(
            STAC_SEARCH_URL,
            json=payload,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        result = response.json()
    except requests.RequestException as exc:
        raise LandsatCatalogError(
            "Unable to reach the USGS Landsat STAC catalog."
        ) from exc
    except ValueError as exc:
        raise LandsatCatalogError(
            "The USGS Landsat STAC catalog returned invalid JSON."
        ) from exc

    features = result.get("features") if isinstance(result, dict) else None
    if not isinstance(features, list):
        raise LandsatCatalogError(
            "The USGS Landsat STAC response has no valid features list."
        )
    return [_normalize_item(item, collection) for item in features]


def _normalize_item(item: dict, collection: str) -> dict:
    if not isinstance(item, dict) or not isinstance(item.get("properties"), dict):
        raise LandsatCatalogError("The USGS catalog returned a malformed scene.")

    properties = item["properties"]
    assets = item.get("assets")
    if not isinstance(assets, dict):
        assets = {}
    try:
        cloud_cover = float(properties["eo:cloud_cover"])
    except (KeyError, TypeError, ValueError):
        cloud_cover = None
    if cloud_cover is not None and not math.isfinite(cloud_cover):
        cloud_cover = None

    return {
        "id": item.get("id", ""),
        "collection": collection,
        "datetime": properties.get("datetime", ""),
        "platform": properties.get("platform", ""),
        "cloud_cover_pct_scene": cloud_cover,
        "bbox": item.get("bbox"),
        "assets": {
            name: asset.get("href")
            for name, asset in assets.items()
            if isinstance(asset, dict) and isinstance(asset.get("href"), str)
        },
        "item_url": next(
            (
                link["href"]
                for link in item.get("links", [])
                if isinstance(link, dict)
                and link.get("rel") == "self"
                and isinstance(link.get("href"), str)
            ),
            "",
        ),
    }


def search_tehran_scenes(start_date: date, end_date: date) -> list[dict]:
    """Find real catalog scenes intersecting the Tehran-and-surroundings area."""
    thermal = search_collection("landsat-c2l2-st", start_date, end_date)
    reflectance = search_collection("landsat-c2l2-sr", start_date, end_date)
    scenes = {}
    for collection_name, items in (
        ("thermal", thermal),
        ("reflectance", reflectance),
    ):
        for item in items:
            scene_id = item["id"]
            suffix = "_ST" if collection_name == "thermal" else "_SR"
            if scene_id.endswith(suffix):
                scene_id = scene_id[: -len(suffix)]
            scene = scenes.setdefault(
                scene_id,
                {
                    "scene_id": scene_id,
                    "datetime": item["datetime"],
                    "platform": item["platform"],
                    "bbox": item["bbox"],
                    "thermal": None,
                    "reflectance": None,
                    "cloud_cover_pct_scene": item["cloud_cover_pct_scene"],
                    "thermal_item_url": "",
                    "reflectance_item_url": "",
                    "thermal_assets": {},
                    "reflectance_assets": {},
                },
            )
            scene[collection_name] = True
            scene["bbox"] = item["bbox"] or scene["bbox"]
            scene[f"{collection_name}_item_url"] = item["item_url"]
            scene[f"{collection_name}_assets"] = item["assets"]
            if item["datetime"] > scene["datetime"]:
                scene["datetime"] = item["datetime"]
            if item["cloud_cover_pct_scene"] is not None:
                scene["cloud_cover_pct_scene"] = item["cloud_cover_pct_scene"]
    return sorted(scenes.values(), key=lambda scene: scene["datetime"], reverse=True)
