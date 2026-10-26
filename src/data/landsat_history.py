from __future__ import annotations

from contextlib import contextmanager
from collections.abc import Generator
from datetime import date, datetime, timezone
import json
from pathlib import Path
import sqlite3

from src.data.landsat_catalog import TEHRAN_AREA_BBOX


HISTORY_DATABASE = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "processed"
    / "landsat_history.sqlite3"
)
HISTORY_LIMIT = 100


class LandsatHistoryError(RuntimeError):
    """Raised when validated scene statistics cannot be stored or retrieved."""


def _connect(database_path: Path) -> sqlite3.Connection:
    try:
        database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS landsat_analysis_results (
                scene_id TEXT NOT NULL,
                metric TEXT NOT NULL CHECK (metric IN ('temperature', 'ndvi')),
                acquired_at TEXT NOT NULL,
                analyzed_at TEXT NOT NULL,
                mean REAL NOT NULL,
                median REAL NOT NULL,
                percentile_95 REAL NOT NULL,
                minimum REAL NOT NULL,
                maximum REAL NOT NULL,
                valid_pixels INTEGER NOT NULL,
                area_pixels INTEGER NOT NULL,
                valid_pixel_pct REAL NOT NULL,
                bbox_json TEXT NOT NULL,
                PRIMARY KEY (scene_id, metric)
            )
            """
        )
        return connection
    except (OSError, sqlite3.Error) as exc:
        if "connection" in locals():
            connection.close()
        raise LandsatHistoryError("Unable to open the local Landsat history database.") from exc


@contextmanager
def _database_connection(
    database_path: Path,
) -> Generator[sqlite3.Connection, None, None]:
    connection = _connect(database_path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def save_analysis_summary(
    metric: str,
    scene_id: str,
    acquired_at: str,
    summary,
    database_path: Path = HISTORY_DATABASE,
) -> None:
    if metric not in {"temperature", "ndvi"}:
        raise ValueError("Metric must be 'temperature' or 'ndvi'.")
    if not scene_id.strip() or not acquired_at.strip():
        raise ValueError("Scene ID and acquisition date are required.")

    mean = summary.mean_c if metric == "temperature" else summary.mean
    median = (
        summary.median_c if metric == "temperature" else summary.median
    )
    percentile_95 = (
        summary.percentile_95_c
        if metric == "temperature"
        else summary.percentile_95
    )
    minimum = summary.min_c if metric == "temperature" else summary.min_value
    maximum = summary.max_c if metric == "temperature" else summary.max_value
    analyzed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        with _database_connection(Path(database_path)) as connection:
            connection.execute(
                """
                INSERT INTO landsat_analysis_results (
                    scene_id, metric, acquired_at, analyzed_at, mean, median,
                    percentile_95, minimum, maximum, valid_pixels, area_pixels,
                    valid_pixel_pct, bbox_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(scene_id, metric) DO UPDATE SET
                    acquired_at = excluded.acquired_at,
                    analyzed_at = excluded.analyzed_at,
                    mean = excluded.mean,
                    median = excluded.median,
                    percentile_95 = excluded.percentile_95,
                    minimum = excluded.minimum,
                    maximum = excluded.maximum,
                    valid_pixels = excluded.valid_pixels,
                    area_pixels = excluded.area_pixels,
                    valid_pixel_pct = excluded.valid_pixel_pct,
                    bbox_json = excluded.bbox_json
                """,
                (
                    scene_id,
                    metric,
                    acquired_at,
                    analyzed_at,
                    float(mean),
                    float(median),
                    float(percentile_95),
                    float(minimum),
                    float(maximum),
                    int(summary.valid_pixels),
                    int(summary.area_pixels),
                    float(summary.valid_pixel_pct),
                    json.dumps(TEHRAN_AREA_BBOX),
                ),
            )
    except sqlite3.Error as exc:
        raise LandsatHistoryError("Unable to save Landsat analysis history.") from exc


def load_analysis_history(
    metric: str | None = None,
    limit: int = HISTORY_LIMIT,
    database_path: Path = HISTORY_DATABASE,
) -> list[dict]:
    if metric is not None and metric not in {"temperature", "ndvi"}:
        raise ValueError("Metric must be 'temperature' or 'ndvi'.")
    if not 1 <= limit <= HISTORY_LIMIT:
        raise ValueError(f"History limit must be between 1 and {HISTORY_LIMIT}.")
    database_path = Path(database_path)
    if not database_path.exists():
        return []
    try:
        with _database_connection(database_path) as connection:
            if metric is None:
                rows = connection.execute(
                    """
                    SELECT scene_id, metric, acquired_at, analyzed_at, mean,
                           median, percentile_95, minimum, maximum,
                           valid_pixels, area_pixels, valid_pixel_pct, bbox_json
                    FROM landsat_analysis_results
                    ORDER BY acquired_at DESC, analyzed_at DESC,
                             CASE metric WHEN 'temperature' THEN 0 ELSE 1 END,
                             scene_id
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT scene_id, metric, acquired_at, analyzed_at, mean,
                           median, percentile_95, minimum, maximum,
                           valid_pixels, area_pixels, valid_pixel_pct, bbox_json
                    FROM landsat_analysis_results
                    WHERE metric = ?
                    ORDER BY acquired_at DESC, analyzed_at DESC, scene_id
                    LIMIT ?
                    """,
                    (metric, limit),
                ).fetchall()
    except sqlite3.Error as exc:
        raise LandsatHistoryError("Unable to read Landsat analysis history.") from exc

    results = []
    for row in rows:
        result = dict(row)
        try:
            result["bbox"] = json.loads(result.pop("bbox_json"))
            date.fromisoformat(result["acquired_at"])
            datetime.fromisoformat(result["analyzed_at"])
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise LandsatHistoryError(
                "The local Landsat history contains an invalid record."
            ) from exc
        results.append(result)
    return results
