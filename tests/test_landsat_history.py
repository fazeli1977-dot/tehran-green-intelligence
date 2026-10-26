from datetime import date
from types import SimpleNamespace

import pytest

from src.data.landsat_history import (
    LandsatHistoryError,
    load_analysis_history,
    save_analysis_summary,
)


def _temperature_summary(mean: float):
    return SimpleNamespace(
        mean_c=mean,
        median_c=mean - 1,
        percentile_95_c=mean + 2,
        min_c=mean - 5,
        max_c=mean + 5,
        valid_pixels=95,
        area_pixels=100,
        valid_pixel_pct=95.0,
    )


def _ndvi_summary(mean: float):
    return SimpleNamespace(
        mean=mean,
        median=mean - 0.05,
        percentile_95=mean + 0.1,
        min_value=-0.2,
        max_value=0.8,
        valid_pixels=90,
        area_pixels=100,
        valid_pixel_pct=90.0,
    )


def test_history_persists_scene_summaries_and_orders_latest_first(tmp_path):
    database = tmp_path / "data" / "history.sqlite3"
    save_analysis_summary(
        "temperature",
        "LC09_SCENE_20260928",
        date(2026, 9, 28).isoformat(),
        _temperature_summary(37.1),
        database,
    )
    save_analysis_summary(
        "ndvi",
        "LC09_SCENE_20260928",
        date(2026, 9, 28).isoformat(),
        _ndvi_summary(0.16),
        database,
    )
    save_analysis_summary(
        "temperature",
        "LC09_SCENE_20261014",
        date(2026, 10, 14).isoformat(),
        _temperature_summary(35.8),
        database,
    )

    all_history = load_analysis_history(database_path=database)
    assert (all_history[0]["scene_id"], all_history[0]["metric"]) == (
        "LC09_SCENE_20261014",
        "temperature",
    )
    assert {
        (row["scene_id"], row["metric"]) for row in all_history[1:]
    } == {
        ("LC09_SCENE_20260928", "temperature"),
        ("LC09_SCENE_20260928", "ndvi"),
    }
    assert all_history[0]["mean"] == 35.8
    assert all_history[0]["valid_pixel_pct"] == 95.0
    assert all_history[0]["bbox"] == [51.1, 35.5, 51.7, 35.9]
    assert "analyzed_at" in all_history[0]
    assert len(load_analysis_history(metric="ndvi", database_path=database)) == 1


def test_reanalysis_of_same_scene_updates_existing_row(tmp_path):
    database = tmp_path / "history.sqlite3"
    scene_id = "LC09_SCENE_20260928"
    acquired_at = date(2026, 9, 28).isoformat()

    save_analysis_summary(
        "temperature",
        scene_id,
        acquired_at,
        _temperature_summary(37.1),
        database,
    )
    save_analysis_summary(
        "temperature",
        scene_id,
        acquired_at,
        _temperature_summary(36.5),
        database,
    )

    history = load_analysis_history(database_path=database)
    assert len(history) == 1
    assert history[0]["mean"] == 36.5


def test_history_returns_empty_when_local_database_is_not_created(tmp_path):
    assert load_analysis_history(
        database_path=tmp_path / "not-created.sqlite3"
    ) == []


@pytest.mark.parametrize(
    ("metric", "limit"),
    [("land_cover", 10), ("temperature", 0), ("temperature", 101)],
)
def test_history_validates_metric_and_limit(tmp_path, metric, limit):
    with pytest.raises(ValueError):
        load_analysis_history(
            metric=metric,
            limit=limit,
            database_path=tmp_path / "history.sqlite3",
        )


def test_invalid_database_reports_an_explicit_history_error(tmp_path):
    database = tmp_path / "invalid.sqlite3"
    database.write_text("not a sqlite database", encoding="utf-8")

    with pytest.raises(LandsatHistoryError, match="Unable to open"):
        load_analysis_history(database_path=database)
