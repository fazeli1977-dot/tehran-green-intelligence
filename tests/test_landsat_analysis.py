from io import BytesIO
import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from PIL import Image
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds
from streamlit.testing.v1 import AppTest

from src.data.landsat_analysis import (
    LandsatAnalysisError,
    SR_OFFSET,
    SR_SCALE,
    ST_OFFSET_KELVIN,
    ST_SCALE,
    analyze_landsat_ndvi,
    analyze_landsat_surface_temperature,
    render_landsat_true_color,
)

AREA_BBOX = (51.1, 35.5, 51.7, 35.9)


def _ignore_summary_save(*args):
    assert len(args) == 4


def _geotiff(
    values: np.ndarray,
    *,
    origin=(51.1, 35.9),
    nodata: int | None = 0,
) -> bytes:
    output = BytesIO()
    with rasterio.open(
        output,
        "w",
        driver="GTiff",
        height=values.shape[0],
        width=values.shape[1],
        count=1,
        dtype=values.dtype,
        crs="EPSG:4326",
        transform=from_origin(origin[0], origin[1], 0.1, 0.1),
        nodata=nodata,
    ) as dataset:
        dataset.write(values, 1)
    return output.getvalue()


def _projected_geotiff(
    values: np.ndarray,
    bounds: tuple[float, float, float, float],
    nodata: int | None,
) -> bytes:
    west, south, east, north = bounds
    output = BytesIO()
    with rasterio.open(
        output,
        "w",
        driver="GTiff",
        height=values.shape[0],
        width=values.shape[1],
        count=1,
        dtype=values.dtype,
        crs="EPSG:32639",
        transform=from_origin(
            west,
            north,
            (east - west) / values.shape[1],
            (north - south) / values.shape[0],
        ),
        nodata=nodata,
    ) as dataset:
        dataset.write(values, 1)
    return output.getvalue()


def test_analysis_applies_scale_factor_extent_and_qa_mask():
    st_values = np.full((4, 6), 45000, dtype=np.uint16)
    qa_values = np.zeros((4, 6), dtype=np.uint16)
    qa_values[0, :6] = [1, 2, 4, 8, 16, 32]

    summary = analyze_landsat_surface_temperature(
        _geotiff(st_values),
        _geotiff(qa_values, nodata=None),
        AREA_BBOX,
    )

    expected_celsius = 45000 * ST_SCALE + ST_OFFSET_KELVIN - 273.15
    assert summary.valid_pixels == 18
    assert summary.area_pixels == 24
    assert summary.valid_pixel_pct == 75.0
    assert summary.mean_c == pytest.approx(expected_celsius)
    assert summary.median_c == pytest.approx(expected_celsius)
    assert summary.min_c == pytest.approx(expected_celsius)
    assert summary.max_c == pytest.approx(expected_celsius)
    assert summary.preview_png.startswith(b"\x89PNG\r\n\x1a\n")
    assert summary.preview_bounds == pytest.approx(AREA_BBOX)
    with Image.open(BytesIO(summary.preview_png)) as preview:
        assert preview.mode == "RGBA"
        assert preview.getpixel((0, 0))[3] == 0
        assert preview.getpixel((1, 1))[3] == 255


def test_analysis_returns_geographic_preview_bounds_for_projected_landsat_grid():
    projected_bounds = transform_bounds(
        "EPSG:4326",
        "EPSG:32639",
        *AREA_BBOX,
        densify_pts=21,
    )
    temperature = _projected_geotiff(
        np.full((40, 60), 45000, dtype=np.uint16),
        projected_bounds,
        nodata=0,
    )
    qa = _projected_geotiff(
        np.zeros((40, 60), dtype=np.uint16),
        projected_bounds,
        nodata=None,
    )

    summary = analyze_landsat_surface_temperature(temperature, qa, AREA_BBOX)

    west, south, east, north = summary.preview_bounds
    assert 51.0 < west < east < 51.8
    assert 35.4 < south < north < 36.0
    assert west == pytest.approx(AREA_BBOX[0], abs=0.02)
    assert south == pytest.approx(AREA_BBOX[1], abs=0.02)
    assert east == pytest.approx(AREA_BBOX[2], abs=0.02)
    assert north == pytest.approx(AREA_BBOX[3], abs=0.02)


def test_true_color_preview_uses_rgb_bands_qa_mask_and_geographic_bounds():
    blue = _geotiff(np.full((4, 6), 15000, dtype=np.uint16))
    green_values = np.full((4, 6), 20000, dtype=np.uint16)
    green = _geotiff(green_values)
    red_values = np.full((4, 6), 25000, dtype=np.uint16)
    red = _geotiff(red_values)
    qa_values = np.zeros((4, 6), dtype=np.uint16)
    qa_values[0, 0] = 1 << 3
    qa_pixel = _geotiff(qa_values, nodata=None)
    qa_radsat_values = np.zeros((4, 6), dtype=np.uint16)
    qa_radsat_values[0, 1] = 1 << 3
    qa_radsat = _geotiff(qa_radsat_values, nodata=None)

    preview = render_landsat_true_color(
        blue,
        green,
        red,
        qa_pixel,
        qa_radsat,
        AREA_BBOX,
    )

    assert preview.preview_bounds == pytest.approx(AREA_BBOX)
    with Image.open(BytesIO(preview.preview_png)) as image:
        assert image.mode == "RGBA"
        assert image.getpixel((0, 0))[3] == 0
        assert image.getpixel((1, 0))[3] == 0
        assert image.getpixel((2, 0))[3] == 255
        assert image.getpixel((2, 0))[0] > image.getpixel((2, 0))[2]


def test_analysis_rejects_rasters_from_different_grids():
    st_values = np.full((4, 6), 45000, dtype=np.uint16)
    qa_values = np.zeros((4, 6), dtype=np.uint16)

    with pytest.raises(LandsatAnalysisError, match="same scene"):
        analyze_landsat_surface_temperature(
            _geotiff(st_values),
            _geotiff(qa_values, origin=(51.0, 35.9), nodata=None),
            AREA_BBOX,
        )


def test_analysis_rejects_area_without_clear_pixels():
    st_values = np.full((4, 6), 45000, dtype=np.uint16)
    qa_values = np.full((4, 6), 1 << 3, dtype=np.uint16)

    with pytest.raises(LandsatAnalysisError, match="No valid clear-sky"):
        analyze_landsat_surface_temperature(
            _geotiff(st_values),
            _geotiff(qa_values, nodata=None),
            AREA_BBOX,
        )


def test_analysis_rejects_scene_outside_selected_area():
    st_values = np.full((4, 6), 45000, dtype=np.uint16)
    qa_values = np.zeros((4, 6), dtype=np.uint16)

    with pytest.raises(LandsatAnalysisError, match="cover the full"):
        analyze_landsat_surface_temperature(
            _geotiff(st_values, origin=(52.0, 35.9)),
            _geotiff(qa_values, origin=(52.0, 35.9), nodata=None),
            AREA_BBOX,
        )


def test_ndvi_applies_usgs_reflectance_scale_and_quality_masks():
    red_values = np.full((4, 6), 15000, dtype=np.uint16)
    nir_values = np.full((4, 6), 25000, dtype=np.uint16)
    qa_pixel_values = np.zeros((4, 6), dtype=np.uint16)
    qa_pixel_values[0] = [1, 2, 4, 8, 16, 32]
    qa_radsat_values = np.zeros((4, 6), dtype=np.uint16)
    qa_radsat_values[1, 0:2] = [1 << 3, 1 << 4]

    summary = analyze_landsat_ndvi(
        _geotiff(red_values),
        _geotiff(nir_values),
        _geotiff(qa_pixel_values),
        _geotiff(qa_radsat_values),
        AREA_BBOX,
    )

    red = 15000 * SR_SCALE + SR_OFFSET
    nir = 25000 * SR_SCALE + SR_OFFSET
    expected_ndvi = (nir - red) / (nir + red)
    assert summary.valid_pixels == 16
    assert summary.area_pixels == 24
    assert summary.valid_pixel_pct == pytest.approx(100 * 16 / 24)
    assert summary.mean == pytest.approx(expected_ndvi)
    assert summary.median == pytest.approx(expected_ndvi)
    assert summary.min_value == pytest.approx(expected_ndvi)
    assert summary.max_value == pytest.approx(expected_ndvi)
    assert summary.preview_png.startswith(b"\x89PNG\r\n\x1a\n")
    assert summary.preview_bounds == pytest.approx(AREA_BBOX)
    with Image.open(BytesIO(summary.preview_png)) as preview:
        assert preview.mode == "RGBA"


def test_ndvi_rejects_mismatched_band_grids():
    red_values = np.full((4, 6), 15000, dtype=np.uint16)
    nir_values = np.full((4, 6), 25000, dtype=np.uint16)
    qa_values = np.zeros((4, 6), dtype=np.uint16)

    with pytest.raises(LandsatAnalysisError, match="same scene grid"):
        analyze_landsat_ndvi(
            _geotiff(red_values),
            _geotiff(nir_values, origin=(51.0, 35.9)),
            _geotiff(qa_values),
            _geotiff(qa_values),
            AREA_BBOX,
        )


def test_real_data_page_displays_uploaded_scene_statistics(monkeypatch):
    import views.real_data as real_data

    monkeypatch.setattr(real_data, "_cached_search", lambda *_: [])
    monkeypatch.setattr(real_data, "save_analysis_summary", _ignore_summary_save)
    app_path = Path(__file__).resolve().parent.parent / "app.py"
    app = AppTest.from_file(app_path, default_timeout=20).run(timeout=20)
    app.radio[0].set_value("real_data").run(timeout=20)

    scene_prefix = "LC08_L2SP_042035_20260831_20260909_02_T1"
    st_upload = np.full((4, 6), 45000, dtype=np.uint16)
    qa_upload = np.zeros((4, 6), dtype=np.uint16)
    app.file_uploader[0].upload(
        f"{scene_prefix}_ST_B10.TIF",
        _geotiff(st_upload),
        "image/tiff",
    ).run(timeout=20)
    app.file_uploader[1].upload(
        f"{scene_prefix}_QA_PIXEL.TIF",
        _geotiff(qa_upload, nodata=None),
        "image/tiff",
    ).run(timeout=20)
    app.button[0].click().run(timeout=20)

    assert not app.exception
    assert not app.error
    mean_metric = next(metric for metric in app.metric if metric.label == "میانگین دمای سطح")
    assert mean_metric.value == "29.66 °C"
    assert any(scene_prefix in caption.value for caption in app.caption)

    app.file_uploader[2].upload(
        f"{scene_prefix}_SR_B4.TIF",
        _geotiff(np.full((4, 6), 15000, dtype=np.uint16)),
        "image/tiff",
    ).run(timeout=20)
    app.file_uploader[3].upload(
        f"{scene_prefix}_SR_B5.TIF",
        _geotiff(np.full((4, 6), 25000, dtype=np.uint16)),
        "image/tiff",
    ).run(timeout=20)
    app.file_uploader[4].upload(
        f"{scene_prefix}_QA_RADSAT.TIF",
        _geotiff(np.zeros((4, 6), dtype=np.uint16)),
        "image/tiff",
    ).run(timeout=20)
    app.button[1].click().run(timeout=20)

    assert not app.exception
    assert not app.error
    ndvi_metric = next(metric for metric in app.metric if metric.label == "میانگین NDVI")
    assert ndvi_metric.value == "0.393"
    dashboard = app.session_state["real_data_dashboard"]
    assert dashboard["temperature"]["scene_id"] == scene_prefix
    assert dashboard["temperature"]["mean"] == pytest.approx(29.66, abs=0.01)
    assert dashboard["ndvi"]["scene_id"] == scene_prefix
    assert dashboard["ndvi"]["mean"] == pytest.approx(0.39285714285714285)


def test_automatic_analysis_renders_a_true_color_scene_map(monkeypatch):
    import views.real_data as real_data

    scene_id = "LC09_L2SP_164035_20261014_20261022_02_T1"
    scene = {"scene_id": scene_id, "datetime": "2026-10-14T07:00:00Z"}
    qa = _geotiff(np.zeros((4, 6), dtype=np.uint16), nodata=None)
    bands = {
        "ST_B10": _geotiff(np.full((4, 6), 45000, dtype=np.uint16)),
        "QA_PIXEL": qa,
        "QA_RADSAT": _geotiff(np.zeros((4, 6), dtype=np.uint16), nodata=None),
        "SR_B2": _geotiff(np.full((4, 6), 15000, dtype=np.uint16)),
        "SR_B3": _geotiff(np.full((4, 6), 20000, dtype=np.uint16)),
        "SR_B4": _geotiff(np.full((4, 6), 25000, dtype=np.uint16)),
        "SR_B5": _geotiff(np.full((4, 6), 30000, dtype=np.uint16)),
    }
    monkeypatch.setattr(real_data, "_cached_search", lambda *_: [])
    monkeypatch.setattr(real_data, "_cached_latest_complete_scene", lambda: scene)
    monkeypatch.setattr(real_data, "load_usgs_credentials", lambda: ("local-user", "local-token"))
    monkeypatch.setattr(real_data, "download_landsat_scene_bands", lambda *_: bands)
    monkeypatch.setattr(real_data, "save_analysis_summary", _ignore_summary_save)

    app_path = Path(__file__).resolve().parent.parent / "app.py"
    app = AppTest.from_file(app_path, default_timeout=20).run(timeout=20)
    app.radio[0].set_value("real_data").run(timeout=20)

    assert not app.exception
    assert not app.error
    assert "تصویر رنگ طبیعی Landsat روی محدودهٔ تهران" in {
        element.value for element in app.subheader
    }
    assert any(scene_id in element.value for element in app.caption)


def test_georeferenced_preview_uses_real_image_and_geographic_bounds():
    from views.real_data import _georeferenced_preview_deck

    summary = analyze_landsat_surface_temperature(
        _geotiff(np.full((4, 6), 45000, dtype=np.uint16)),
        _geotiff(np.zeros((4, 6), dtype=np.uint16), nodata=None),
        AREA_BBOX,
    )

    deck = json.loads(_georeferenced_preview_deck(summary).to_json())
    assert deck["layers"][0]["@@type"] == "BitmapLayer"
    assert deck["layers"][0]["bounds"] == pytest.approx(AREA_BBOX)
    assert deck["layers"][0]["image"].startswith("@@='data:image/png;base64,")
