from datetime import date

import pytest
import requests

from src.data.landsat_catalog import (
    LandsatCatalogError,
    TEHRAN_AREA_BBOX,
    search_collection,
    search_tehran_scenes,
)


class FakeResponse:
    def __init__(self, payload, error=None):
        self.payload = payload
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return self.payload


def _item(scene_id, cloud=5.0, asset_name="lwir11"):
    return {
        "id": scene_id,
        "properties": {
            "datetime": "2026-08-01T07:00:00Z",
            "platform": "LANDSAT_9",
            "eo:cloud_cover": cloud,
        },
        "bbox": [50.8, 34.9, 53.4, 37.1],
        "assets": {asset_name: {"href": f"https://example.test/{asset_name}.tif"}},
        "links": [{"rel": "self", "href": f"https://example.test/{scene_id}"}],
    }


def _normalized_item(scene_id, cloud=5.0, asset_name="lwir11"):
    return {
        "id": scene_id,
        "datetime": "2026-08-01T07:00:00Z",
        "platform": "LANDSAT_9",
        "cloud_cover_pct_scene": cloud,
        "bbox": [50.8, 34.9, 53.4, 37.1],
        "item_url": f"https://example.test/{scene_id}",
        "assets": {asset_name: f"https://example.test/{asset_name}.tif"},
    }


def test_search_collection_sends_stac_query_and_normalizes_real_scene(monkeypatch):
    calls = []

    def fake_post(url, *, json, timeout):
        calls.append((url, json, timeout))
        return FakeResponse({"features": [_item("LC09_SAMPLE_ST")]})

    monkeypatch.setattr("src.data.landsat_catalog.requests.post", fake_post)
    scenes = search_collection(
        "landsat-c2l2-st", date(2026, 6, 1), date(2026, 9, 30)
    )

    assert len(scenes) == 1
    assert scenes[0]["cloud_cover_pct_scene"] == 5
    assert scenes[0]["assets"]["lwir11"].endswith("lwir11.tif")
    assert calls[0][1]["collections"] == ["landsat-c2l2-st"]
    assert tuple(calls[0][1]["bbox"]) == TEHRAN_AREA_BBOX
    assert calls[0][1]["datetime"] == (
        "2026-06-01T00:00:00Z/2026-09-30T23:59:59Z"
    )


def test_search_tehran_pairs_thermal_and_reflectance_products(monkeypatch):
    responses = iter(
        (
            [_normalized_item("LC09_SCENE_ST", asset_name="lwir11")],
            [_normalized_item("LC09_SCENE_SR", asset_name="red")],
        )
    )

    monkeypatch.setattr(
        "src.data.landsat_catalog.search_collection",
        lambda *_args, **_kwargs: next(responses),
    )
    scenes = search_tehran_scenes(date(2026, 6, 1), date(2026, 9, 30))

    assert len(scenes) == 1
    assert scenes[0]["scene_id"] == "LC09_SCENE"
    assert scenes[0]["thermal"] is True
    assert scenes[0]["reflectance"] is True
    assert scenes[0]["bbox"] == [50.8, 34.9, 53.4, 37.1]


def test_search_validates_inputs_and_reports_network_errors(monkeypatch):
    with pytest.raises(ValueError, match="Start date"):
        search_collection("landsat-c2l2-st", date(2026, 9, 1), date(2026, 6, 1))

    monkeypatch.setattr(
        "src.data.landsat_catalog.requests.post",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(requests.Timeout("offline")),
    )
    with pytest.raises(LandsatCatalogError, match="Unable to reach"):
        search_collection("landsat-c2l2-st", date(2026, 6, 1), date(2026, 9, 1))


def test_auto_scene_selection_requires_latest_pair_covering_full_area(monkeypatch):
    from datetime import timedelta

    from views import real_data

    scenes = [
        {
            "scene_id": "newer-but-partial",
            "datetime": "2026-10-21T07:00:00Z",
            "thermal": True,
            "reflectance": True,
            "bbox": [50.0, 34.0, 51.2, 37.0],
        },
        {
            "scene_id": "latest-full-pair",
            "datetime": "2026-10-14T07:00:00Z",
            "thermal": True,
            "reflectance": True,
            "bbox": [50.0, 34.0, 52.0, 37.0],
        },
        {
            "scene_id": "newer-without-reflectance",
            "datetime": "2026-10-18T07:00:00Z",
            "thermal": True,
            "reflectance": False,
            "bbox": [50.0, 34.0, 52.0, 37.0],
        },
    ]
    captured = []

    def fake_search(start_date, end_date):
        captured.append((start_date, end_date))
        return scenes

    monkeypatch.setattr(real_data, "_cached_search", fake_search)
    real_data._cached_latest_complete_scene.clear()

    try:
        selected = real_data._cached_latest_complete_scene()
    finally:
        real_data._cached_latest_complete_scene.clear()

    assert selected["scene_id"] == "latest-full-pair"
    assert captured == [(date.today() - timedelta(days=90), date.today())]
