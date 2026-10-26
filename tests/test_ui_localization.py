import csv
from datetime import date
from io import StringIO
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from views.home import _filter_history, _history_export_csv, _latest_scene_comparison

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def test_dashboard_renders_in_persian_and_english(monkeypatch):
    import views.home as home

    monkeypatch.setattr(home, "load_analysis_history", lambda: [])
    app = AppTest.from_file(APP_PATH, default_timeout=20).run(timeout=20)
    assert not app.exception
    assert len(app.metric) == 4
    language_filter = next(widget for widget in app.selectbox if widget.key == "language")
    assert language_filter.label == "زبان"
    assert app.title[0].value.endswith("تهران هوش سبز")
    assert all(metric.value == "—" for metric in app.metric)
    assert any("رتبه‌بندی مکانی" in element.value for element in app.markdown)
    assert any("۱۰۰ متر" in element.value for element in app.caption)
    assert any("alirezafazeli@live.con" in element.value for element in app.markdown)

    language_filter.set_value("en").run(timeout=20)
    assert not app.exception
    assert len(app.metric) == 4
    language_filter = next(widget for widget in app.selectbox if widget.key == "language")
    assert language_filter.label == "Language"
    assert app.title[0].value.endswith("Tehran Green Intelligence")
    assert all(metric.value == "—" for metric in app.metric)
    assert any("Not provided in this version" in element.value for element in app.markdown)


def test_dashboard_displays_only_real_analyzed_temperature_and_ndvi():
    app = AppTest.from_file(APP_PATH, default_timeout=20)
    app.session_state["real_data_dashboard"] = {
        "temperature": {
            "scene_id": "LC09_L2SP_164035_20260928_20260929_02_T1",
            "acquired_at": "2026-09-28",
            "updated_at": "2026-10-26 20:00 UTC",
            "mean": 37.1299,
            "valid_pixel_pct": 99.5,
        },
        "ndvi": {
            "scene_id": "LC09_L2SP_164035_20260928_20260929_02_T1",
            "acquired_at": "2026-09-28",
            "updated_at": "2026-10-26 20:00 UTC",
            "mean": 0.1642,
            "valid_pixel_pct": 99.5,
        },
    }
    app.run()

    assert not app.exception
    assert len(app.metric) == 4
    assert app.metric[0].value == "37.13 °C"
    assert app.metric[1].value == "0.164"
    assert app.metric[2].value == "99.5%"
    assert app.metric[3].value == "99.5%"
    assert any(
        "LC09_L2SP_164035_20260928" in element.value
        for element in app.markdown
    )


def test_dashboard_loads_persisted_history_and_renders_trend_charts(monkeypatch):
    import views.home as home

    monkeypatch.setattr(
        home,
        "load_analysis_history",
        lambda: [
            {
                "scene_id": "LC09_SCENE_20261014",
                "metric": "temperature",
                "acquired_at": "2026-10-14",
                "analyzed_at": "2026-10-26T20:00:00+00:00",
                "mean": 35.8,
                "median": 35.2,
                "percentile_95": 40.1,
                "minimum": 15.0,
                "maximum": 51.0,
                "valid_pixels": 950,
                "area_pixels": 1000,
                "valid_pixel_pct": 95.0,
                "bbox": [51.1, 35.5, 51.7, 35.9],
            },
            {
                "scene_id": "LC09_SCENE_20260928",
                "metric": "temperature",
                "acquired_at": "2026-09-28",
                "analyzed_at": "2026-10-26T19:00:00+00:00",
                "mean": 37.1,
                "median": 37.0,
                "percentile_95": 42.0,
                "minimum": 16.0,
                "maximum": 53.0,
                "valid_pixels": 980,
                "area_pixels": 1000,
                "valid_pixel_pct": 98.0,
                "bbox": [51.1, 35.5, 51.7, 35.9],
            },
            {
                "scene_id": "LC09_SCENE_20261014",
                "metric": "ndvi",
                "acquired_at": "2026-10-14",
                "analyzed_at": "2026-10-26T20:00:00+00:00",
                "mean": 0.18,
                "median": 0.17,
                "percentile_95": 0.49,
                "minimum": -0.3,
                "maximum": 0.9,
                "valid_pixels": 960,
                "area_pixels": 1000,
                "valid_pixel_pct": 96.0,
                "bbox": [51.1, 35.5, 51.7, 35.9],
            },
        ],
    )
    app = AppTest.from_file(APP_PATH).run()

    assert not app.exception
    assert app.metric[0].value == "35.80 °C"
    assert app.metric[1].value == "0.180"
    assert app.subheader[-1].value == "تاریخچهٔ گذرهای تحلیل‌شده"
    assert len(app.get("vega_lite_chart")) == 2
    assert len(app.dataframe) == 1
    assert len(app.get("download_button")) == 1
    assert app.get("download_button")[0].label == "دریافت تاریخچه به‌صورت CSV"
    assert app.metric[4].value == "35.80°C"
    assert app.metric[4].delta == "-1.30°C"
    metric_filter = next(
        widget for widget in app.selectbox
        if widget.key == "dashboard_history_metric_filter"
    )
    time_filter = next(
        widget for widget in app.selectbox
        if widget.key == "dashboard_history_time_filter"
    )
    assert metric_filter.label == "فیلتر شاخص"
    assert time_filter.label == "بازهٔ تصویربرداری"

    metric_filter.set_value("ndvi").run()
    assert not app.exception
    assert len(app.get("vega_lite_chart")) == 1


def test_history_csv_is_utf8_bom_and_contains_units_and_extent():
    csv_bytes = _history_export_csv(
        [
            {
                "scene_id": "LC09_SCENE_20261014",
                "metric": "temperature",
                "acquired_at": "2026-10-14",
                "analyzed_at": "2026-10-26T20:00:00+00:00",
                "mean": 35.8,
                "median": 35.2,
                "percentile_95": 40.1,
                "minimum": 15.0,
                "maximum": 51.0,
                "valid_pixels": 950,
                "area_pixels": 1000,
                "valid_pixel_pct": 95.0,
                "bbox": [51.1, 35.5, 51.7, 35.9],
            }
        ]
    )

    assert csv_bytes.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(StringIO(csv_bytes.decode("utf-8-sig"))))
    assert rows[0]["scene_id"] == "LC09_SCENE_20261014"
    assert rows[0]["unit"] == "degree_celsius"
    assert rows[0]["valid_pixel_pct"] == "95.0"
    assert rows[0]["bbox_east"] == "51.7"


def test_scene_comparison_uses_latest_two_records_for_same_metric():
    comparison = _latest_scene_comparison(
        [
            {
                "scene_id": "scene-old",
                "metric": "temperature",
                "acquired_at": "2026-09-28",
                "analyzed_at": "2026-10-26T19:00:00+00:00",
                "mean": 37.1,
            },
            {
                "scene_id": "scene-new",
                "metric": "temperature",
                "acquired_at": "2026-10-14",
                "analyzed_at": "2026-10-26T20:00:00+00:00",
                "mean": 35.8,
            },
            {
                "scene_id": "ndvi-only",
                "metric": "ndvi",
                "acquired_at": "2026-10-21",
                "analyzed_at": "2026-10-26T20:00:00+00:00",
                "mean": 0.2,
            },
        ],
        "temperature",
    )

    assert comparison is not None
    assert comparison["latest"]["scene_id"] == "scene-new"
    assert comparison["previous"]["scene_id"] == "scene-old"
    assert comparison["delta"] == pytest.approx(-1.3)
    assert _latest_scene_comparison(
        [
            {
                "metric": "ndvi",
                "acquired_at": "2026-10-21",
                "analyzed_at": "2026-10-26T20:00:00+00:00",
                "scene_id": "ndvi-only",
            }
        ],
        "ndvi",
    ) is None


def test_history_filters_metric_and_acquisition_window():
    history = [
        {"metric": "temperature", "acquired_at": "2026-10-20"},
        {"metric": "ndvi", "acquired_at": "2026-10-01"},
        {"metric": "temperature", "acquired_at": "2026-06-01"},
    ]

    recent_temperature = _filter_history(
        history,
        metric_filter="temperature",
        time_filter="90_days",
        today=date(2026, 10, 26),
    )

    assert recent_temperature == [history[0]]
    assert _filter_history(
        history,
        metric_filter="all",
        time_filter="all",
        today=date(2026, 10, 26),
    ) == history
    with pytest.raises(ValueError, match="Unsupported history metric"):
        _filter_history(history, "land_cover", "all")


def test_about_page_renders_in_both_languages():
    app = AppTest.from_file(APP_PATH).run()
    app.radio[0].set_value("about").run()
    assert not app.exception
    assert app.header[0].value == "درباره پروژه"

    app.selectbox[0].set_value("en").run()
    assert not app.exception
    assert app.header[0].value == "About the project"


def test_only_real_data_pages_are_exposed_in_navigation():
    app = AppTest.from_file(APP_PATH).run()
    assert app.radio[0].options == ["خانه", "داده ماهواره‌ای واقعی", "درباره"]


def test_real_catalog_page_renders_in_both_languages(monkeypatch):
    import views.real_data as real_data

    monkeypatch.setattr(real_data, "_cached_search", lambda *_: [])
    app = AppTest.from_file(APP_PATH, default_timeout=15).run()
    app.radio[0].set_value("real_data").run(timeout=15)
    assert not app.exception
    assert app.header[0].value == "داده‌های ماهواره‌ای واقعی"
    assert any("کادر مستطیلی" in element.value for element in app.info)
    assert any("نمای نقشه" in element.value for element in app.subheader)
    assert any("فقط کادر محدوده را نشان می‌دهد" in element.value for element in app.caption)
    assert any("محاسبهٔ دمای سطح" in element.value for element in app.subheader)
    assert any("محاسبهٔ دمای واقعی محدوده" in element.label for element in app.button)
    assert app.info[0].value.startswith("منبع انتخاب‌شده")

    language = next(widget for widget in app.selectbox if widget.key == "language")
    language.set_value("en").run(timeout=15)
    assert not app.exception
    assert app.header[0].value == "Real satellite data"
    assert any("Calculate surface temperature" in element.value for element in app.subheader)
    assert any("only the study-area outline" in element.value for element in app.caption)
