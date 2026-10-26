import math
from base64 import b64encode
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import re

import pandas as pd
import pydeck as pdk
from pydeck.types import String as PydeckString
import streamlit as st

from i18n.service import translate
from src.data.landsat_analysis import (
    LandsatAnalysisError,
    LandsatAreaSummary,
    LandsatImagePreview,
    LandsatNdviSummary,
    analyze_landsat_ndvi,
    analyze_landsat_surface_temperature,
    render_landsat_true_color,
)
from src.data.landsat_download import (
    LandsatDownloadError,
    download_landsat_scene_bands,
    load_usgs_credentials,
)
from src.data.landsat_history import LandsatHistoryError, save_analysis_summary
from src.data.landsat_catalog import (
    LandsatCatalogError,
    TEHRAN_AREA_BBOX,
    search_tehran_scenes,
)


@st.cache_data(ttl=3600)
def _cached_search(start_date: date, end_date: date) -> list[dict]:
    return search_tehran_scenes(start_date, end_date)


@st.cache_data(ttl=3600)
def _cached_latest_complete_scene() -> dict | None:
    today = date.today()
    scenes = _cached_search(today - timedelta(days=90), today)
    west, south, east, north = TEHRAN_AREA_BBOX
    for scene in scenes:
        bounds = scene.get("bbox")
        if (
            scene.get("thermal")
            and scene.get("reflectance")
            and isinstance(bounds, (list, tuple))
            and len(bounds) == 4
            and all(
                isinstance(value, (int, float)) and math.isfinite(value)
                for value in bounds
            )
            and bounds[0] <= west
            and bounds[1] <= south
            and bounds[2] >= east
            and bounds[3] >= north
        ):
            return scene
    return None


def _scene_prefix(filename: str, suffix: str) -> str | None:
    stem = Path(filename).stem.upper()
    return stem[: -len(suffix)] if stem.endswith(suffix) else None


def _scene_acquired_at(scene_id: str) -> str:
    match = re.search(r"_(\d{8})_", scene_id)
    if match is None:
        try:
            return datetime.fromisoformat(scene_id.replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            return scene_id
    return datetime.strptime(match.group(1), "%Y%m%d").strftime("%Y-%m-%d")


def _store_dashboard_summary(
    kind: str,
    summary,
    scene_id: str,
    acquired_at: str,
    t,
) -> None:
    dashboard = dict(st.session_state.get("real_data_dashboard", {}))
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if kind == "temperature":
        dashboard[kind] = {
            "scene_id": scene_id,
            "acquired_at": acquired_at,
            "updated_at": updated_at,
            "mean": summary.mean_c,
            "valid_pixel_pct": summary.valid_pixel_pct,
        }
    else:
        dashboard[kind] = {
            "scene_id": scene_id,
            "acquired_at": acquired_at,
            "updated_at": updated_at,
            "mean": summary.mean,
            "valid_pixel_pct": summary.valid_pixel_pct,
        }
    st.session_state["real_data_dashboard"] = dashboard
    try:
        save_analysis_summary(kind, scene_id, acquired_at, summary)
    except LandsatHistoryError as exc:
        st.error(t("dashboard_history_error").format(error=exc))


def _render_georeferenced_preview(
    t: Callable[[str], str],
    summary: LandsatAreaSummary | LandsatImagePreview | LandsatNdviSummary,
    title_key: str = "real_data_georeferenced_map_title",
) -> None:
    st.subheader(t(title_key))
    st.pydeck_chart(_georeferenced_preview_deck(summary))


def _georeferenced_preview_deck(
    summary: LandsatAreaSummary | LandsatImagePreview | LandsatNdviSummary,
) -> pdk.Deck:
    west, south, east, north = summary.preview_bounds
    image_data = "data:image/png;base64," + b64encode(summary.preview_png).decode("ascii")
    return pdk.Deck(
        layers=[
            pdk.Layer(
                "BitmapLayer",
                image=PydeckString(f"@@='{image_data}'"),
                bounds=[west, south, east, north],
                opacity=0.85,
                pickable=False,
            )
        ],
        initial_view_state=pdk.ViewState(
            latitude=(south + north) / 2,
            longitude=(west + east) / 2,
            zoom=8,
            pitch=0,
        )
    )


def _render_surface_temperature_analysis(t, st_raster, qa_raster) -> None:
    if not st.button(t("real_data_analyze_button"), key="real_data_analyze"):
        return
    if st_raster is None or qa_raster is None:
        st.error(t("real_data_upload_required"))
        return
    if (
        _scene_prefix(st_raster.name, "_ST_B10")
        != _scene_prefix(qa_raster.name, "_QA_PIXEL")
        or _scene_prefix(st_raster.name, "_ST_B10") is None
    ):
        st.error(t("real_data_scene_mismatch"))
        return

    try:
        with st.spinner(t("real_data_processing")):
            summary = analyze_landsat_surface_temperature(
                st_raster.getvalue(),
                qa_raster.getvalue(),
                TEHRAN_AREA_BBOX,
            )
    except LandsatAnalysisError as exc:
        st.error(t("real_data_analysis_error").format(error=exc))
        return

    metric_columns = st.columns(3)
    for column, label, value in (
        (metric_columns[0], t("real_data_mean_temp"), summary.mean_c),
        (metric_columns[1], t("real_data_median_temp"), summary.median_c),
        (metric_columns[2], t("real_data_p95_temp"), summary.percentile_95_c),
    ):
        column.metric(label, f"{value:.2f} °C")
    detail_columns = st.columns(3)
    detail_columns[0].metric(t("real_data_min_temp"), f"{summary.min_c:.2f} °C")
    detail_columns[1].metric(t("real_data_max_temp"), f"{summary.max_c:.2f} °C")
    detail_columns[2].metric(
        t("real_data_valid_pixels"),
        f"{summary.valid_pixels:,} / {summary.area_pixels:,} ({summary.valid_pixel_pct:.1f}%)",
    )
    st.image(summary.preview_png, caption=t("real_data_temperature_preview"))
    _render_georeferenced_preview(t, summary)
    scene_id = _scene_prefix(st_raster.name, "_ST_B10")
    _store_dashboard_summary(
        "temperature",
        summary,
        scene_id,
        _scene_acquired_at(scene_id),
        t,
    )
    st.caption(t("real_data_analysis_scene").format(scene=scene_id))
    st.caption(t("real_data_mask_note"))


def _render_ndvi_analysis(t, qa_pixel_raster) -> None:
    st.subheader(t("real_data_ndvi_title"))
    st.write(t("real_data_ndvi_instructions"))
    red_raster = st.file_uploader(
        t("real_data_red_upload"),
        type=["tif", "tiff"],
        key="real_data_red_upload",
    )
    nir_raster = st.file_uploader(
        t("real_data_nir_upload"),
        type=["tif", "tiff"],
        key="real_data_nir_upload",
    )
    qa_radsat_raster = st.file_uploader(
        t("real_data_radsat_upload"),
        type=["tif", "tiff"],
        key="real_data_radsat_upload",
    )
    if not st.button(t("real_data_ndvi_button"), key="real_data_ndvi_analyze"):
        return
    if any(
        raster is None
        for raster in (red_raster, nir_raster, qa_pixel_raster, qa_radsat_raster)
    ):
        st.error(t("real_data_ndvi_upload_required"))
        return

    prefixes = (
        _scene_prefix(red_raster.name, "_SR_B4"),
        _scene_prefix(nir_raster.name, "_SR_B5"),
        _scene_prefix(qa_pixel_raster.name, "_QA_PIXEL"),
        _scene_prefix(qa_radsat_raster.name, "_QA_RADSAT"),
    )
    if prefixes[0] is None or len(set(prefixes)) != 1:
        st.error(t("real_data_ndvi_scene_mismatch"))
        return

    try:
        with st.spinner(t("real_data_ndvi_processing")):
            summary = analyze_landsat_ndvi(
                red_raster.getvalue(),
                nir_raster.getvalue(),
                qa_pixel_raster.getvalue(),
                qa_radsat_raster.getvalue(),
                TEHRAN_AREA_BBOX,
            )
    except LandsatAnalysisError as exc:
        st.error(t("real_data_analysis_error").format(error=exc))
        return

    metric_columns = st.columns(3)
    for column, label, value in (
        (metric_columns[0], t("real_data_ndvi_mean"), summary.mean),
        (metric_columns[1], t("real_data_ndvi_median"), summary.median),
        (metric_columns[2], t("real_data_ndvi_p95"), summary.percentile_95),
    ):
        column.metric(label, f"{value:.3f}")
    detail_columns = st.columns(3)
    detail_columns[0].metric(t("real_data_ndvi_min"), f"{summary.min_value:.3f}")
    detail_columns[1].metric(t("real_data_ndvi_max"), f"{summary.max_value:.3f}")
    detail_columns[2].metric(
        t("real_data_valid_pixels"),
        f"{summary.valid_pixels:,} / {summary.area_pixels:,} ({summary.valid_pixel_pct:.1f}%)",
    )
    st.image(summary.preview_png, caption=t("real_data_ndvi_preview"))
    _render_georeferenced_preview(t, summary)
    scene_id = prefixes[0]
    _store_dashboard_summary(
        "ndvi",
        summary,
        scene_id,
        _scene_acquired_at(scene_id),
        t,
    )
    st.caption(t("real_data_ndvi_note"))


def _render_automatic_analysis(t) -> None:
    st.subheader(t("real_data_auto_title"))
    st.caption(t("real_data_auto_refresh_note"))
    try:
        scene = _cached_latest_complete_scene()
    except LandsatCatalogError as exc:
        st.error(t("real_data_catalog_error").format(error=exc))
        return

    if scene is None:
        st.info(t("real_data_auto_no_scene"))
        return

    scene_id = scene["scene_id"]
    st.caption(
        t("real_data_auto_scene").format(
            scene=scene_id,
            acquired=scene["datetime"],
        )
    )
    try:
        credentials = load_usgs_credentials()
    except LandsatDownloadError as exc:
        st.error(t("real_data_auto_setup_error").format(error=exc))
        return
    if credentials is None:
        st.info(t("real_data_auto_setup"))
        return

    cached_result = st.session_state.get("real_data_auto_result")
    if (
        cached_result is None
        or cached_result["scene_id"] != scene_id
        or "true_color" not in cached_result
    ):
        try:
            with st.spinner(t("real_data_auto_processing")):
                bands = download_landsat_scene_bands(
                    credentials[0],
                    credentials[1],
                    scene_id,
                )
                temperature = analyze_landsat_surface_temperature(
                    bands["ST_B10"],
                    bands["QA_PIXEL"],
                    TEHRAN_AREA_BBOX,
                )
                ndvi = analyze_landsat_ndvi(
                    bands["SR_B4"],
                    bands["SR_B5"],
                    bands["QA_PIXEL"],
                    bands["QA_RADSAT"],
                    TEHRAN_AREA_BBOX,
                )
                true_color = render_landsat_true_color(
                    bands["SR_B2"],
                    bands["SR_B3"],
                    bands["SR_B4"],
                    bands["QA_PIXEL"],
                    bands["QA_RADSAT"],
                    TEHRAN_AREA_BBOX,
                )
                del bands
        except LandsatDownloadError as exc:
            st.error(t("real_data_auto_download_error").format(error=exc))
            return
        except LandsatAnalysisError as exc:
            st.error(t("real_data_analysis_error").format(error=exc))
            return

        cached_result = {
            "scene_id": scene_id,
            "acquired_at": scene["datetime"],
            "temperature": temperature,
            "ndvi": ndvi,
            "true_color": true_color,
        }
        st.session_state["real_data_auto_result"] = cached_result
        _store_dashboard_summary(
            "temperature",
            temperature,
            scene_id,
            cached_result["acquired_at"],
            t,
        )
        _store_dashboard_summary(
            "ndvi",
            ndvi,
            scene_id,
            cached_result["acquired_at"],
            t,
        )

    temperature = cached_result["temperature"]
    ndvi = cached_result["ndvi"]
    _render_georeferenced_preview(
        t,
        cached_result["true_color"],
        "real_data_rgb_map_title",
    )
    st.caption(
        t("real_data_rgb_map_note").format(
            scene=scene_id,
            acquired=cached_result["acquired_at"],
        )
    )
    st.markdown(f"**{t('real_data_auto_temperature')}**")
    temperature_columns = st.columns(3)
    for column, label, value in (
        (temperature_columns[0], t("real_data_mean_temp"), temperature.mean_c),
        (temperature_columns[1], t("real_data_median_temp"), temperature.median_c),
        (temperature_columns[2], t("real_data_p95_temp"), temperature.percentile_95_c),
    ):
        column.metric(label, f"{value:.2f} °C")
    st.metric(
        t("real_data_valid_pixels"),
        f"{temperature.valid_pixels:,} / {temperature.area_pixels:,} "
        f"({temperature.valid_pixel_pct:.1f}%)",
    )
    st.image(temperature.preview_png, caption=t("real_data_temperature_preview"))
    _render_georeferenced_preview(t, temperature)

    st.markdown(f"**{t('real_data_ndvi_title')}**")
    ndvi_columns = st.columns(3)
    for column, label, value in (
        (ndvi_columns[0], t("real_data_ndvi_mean"), ndvi.mean),
        (ndvi_columns[1], t("real_data_ndvi_median"), ndvi.median),
        (ndvi_columns[2], t("real_data_ndvi_p95"), ndvi.percentile_95),
    ):
        column.metric(label, f"{value:.3f}")
    st.metric(
        t("real_data_valid_pixels"),
        f"{ndvi.valid_pixels:,} / {ndvi.area_pixels:,} "
        f"({ndvi.valid_pixel_pct:.1f}%)",
    )
    st.image(ndvi.preview_png, caption=t("real_data_ndvi_preview"))
    _render_georeferenced_preview(t, ndvi)
    st.caption(t("real_data_mask_note"))
    st.caption(t("real_data_ndvi_note"))
    st.caption(
        t("real_data_auto_last_check").format(
            checked=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        )
    )


@st.fragment(run_every="1h")
def _render_automatic_updates(language: str) -> None:
    def t(key: str) -> str:
        return translate(language, key)

    _render_automatic_analysis(t)


def render(language: str) -> None:
    def t(key: str) -> str:
        return translate(language, key)

    st.header(t("real_data_title"))
    st.info(t("real_data_source"))
    st.caption(t("real_data_resolution"))
    st.info(t("real_data_scope_notice"))

    today = date.today()
    last_summer_start = date(today.year - 1, 6, 1) if today.month < 6 else date(today.year, 6, 1)
    last_summer_end = date(last_summer_start.year, 9, 30)
    selected_range = st.date_input(
        t("real_data_date_range"),
        value=(last_summer_start, last_summer_end),
        max_value=today,
        key="real_data_date_range",
    )
    if not isinstance(selected_range, tuple) or len(selected_range) != 2:
        st.info(t("real_data_choose_range"))
        return

    start_date, end_date = selected_range
    if start_date > end_date:
        st.error(t("real_data_invalid_range"))
        return

    st.caption(
        t("real_data_area_bbox").format(
            west=TEHRAN_AREA_BBOX[0],
            south=TEHRAN_AREA_BBOX[1],
            east=TEHRAN_AREA_BBOX[2],
            north=TEHRAN_AREA_BBOX[3],
        )
    )
    west, south, east, north = TEHRAN_AREA_BBOX
    st.subheader(t("real_data_area_map_title"))
    area_feature = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [west, south],
                            [east, south],
                            [east, north],
                            [west, north],
                            [west, south],
                        ]
                    ],
                },
            }
        ],
    }
    st.pydeck_chart(
        pdk.Deck(
            layers=[
                pdk.Layer(
                    "GeoJsonLayer",
                    data=area_feature,
                    get_fill_color=[40, 130, 95, 35],
                    get_line_color=[30, 110, 75, 220],
                    line_width_min_pixels=2,
                    stroked=True,
                    filled=True,
                    pickable=False,
                )
            ],
            initial_view_state=pdk.ViewState(
                latitude=(south + north) / 2,
                longitude=(west + east) / 2,
                zoom=8,
                pitch=0,
            ),
        )
    )
    st.caption(t("real_data_area_map_note"))
    catalog_available = True
    try:
        scenes = [
            scene
            for scene in _cached_search(start_date, end_date)
            if scene["platform"] in {"LANDSAT_8", "LANDSAT_9"}
        ]
    except LandsatCatalogError as exc:
        st.error(t("real_data_catalog_error").format(error=exc))
        scenes = []
        catalog_available = False

    st.subheader(t("real_data_scene_title"))
    if catalog_available:
        if not scenes:
            st.info(t("real_data_no_scenes"))
        else:
            st.caption(t("real_data_scene_count").format(count=len(scenes)))
            table = []
            for scene in scenes:
                cloud = scene["cloud_cover_pct_scene"]
                table.append(
                    {
                        t("real_data_scene_id"): scene["scene_id"],
                        t("real_data_acquisition"): scene["datetime"],
                        t("real_data_platform"): scene["platform"],
                        t("real_data_scene_cloud"): (
                            "—" if cloud is None else f"{cloud:.2f} %"
                        ),
                        t("real_data_thermal"): (
                            t("real_data_available")
                            if scene["thermal"]
                            else t("real_data_unavailable")
                        ),
                        t("real_data_reflectance"): (
                            t("real_data_available")
                            if scene["reflectance"]
                            else t("real_data_unavailable")
                        ),
                    }
                )
            st.dataframe(pd.DataFrame(table), hide_index=True)
            st.caption(t("real_data_cloud_note"))
    _render_automatic_updates(language)
    st.divider()
    st.warning(t("real_data_account_note"))
    st.subheader(t("real_data_analysis_title"))
    st.write(t("real_data_upload_instructions"))
    st.caption(t("real_data_upload_source"))
    st.markdown(
        f"[{t('real_data_earthexplorer_label')}]({t('real_data_earthexplorer_url')}) · "
        f"[{t('real_data_catalog_label')}]({t('real_data_usgs_url')})"
    )
    st_raster = st.file_uploader(
        t("real_data_st_upload"),
        type=["tif", "tiff"],
        key="real_data_st_upload",
    )
    qa_raster = st.file_uploader(
        t("real_data_qa_upload"),
        type=["tif", "tiff"],
        key="real_data_qa_upload",
    )
    _render_surface_temperature_analysis(t, st_raster, qa_raster)
    _render_ndvi_analysis(t, qa_raster)
