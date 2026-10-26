import csv
from datetime import date, timedelta
from html import escape
from io import StringIO

import streamlit as st

from i18n.service import translate
from src.data.landsat_catalog import TEHRAN_AREA_BBOX
from src.data.landsat_history import LandsatHistoryError, load_analysis_history


def _dashboard_value(record: dict) -> dict:
    return {
        "scene_id": record["scene_id"],
        "acquired_at": record["acquired_at"],
        "updated_at": record["analyzed_at"],
        "mean": record["mean"],
        "valid_pixel_pct": record["valid_pixel_pct"],
    }


def _history_export_csv(history: list[dict]) -> bytes:
    columns = (
        "scene_id",
        "metric",
        "unit",
        "acquired_at",
        "analyzed_at",
        "mean",
        "median",
        "percentile_95",
        "minimum",
        "maximum",
        "valid_pixels",
        "area_pixels",
        "valid_pixel_pct",
        "bbox_west",
        "bbox_south",
        "bbox_east",
        "bbox_north",
    )
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for record in history:
        bbox = record["bbox"]
        writer.writerow(
            {
                **record,
                "unit": "degree_celsius" if record["metric"] == "temperature" else "ndvi",
                "bbox_west": bbox[0],
                "bbox_south": bbox[1],
                "bbox_east": bbox[2],
                "bbox_north": bbox[3],
            }
        )
    return output.getvalue().encode("utf-8-sig")


def _latest_scene_comparison(history: list[dict], metric: str) -> dict | None:
    records = sorted(
        (record for record in history if record["metric"] == metric),
        key=lambda record: (
            record["acquired_at"],
            record["analyzed_at"],
            record["scene_id"],
        ),
        reverse=True,
    )
    if len(records) < 2:
        return None
    latest, previous = records[:2]
    return {
        "latest": latest,
        "previous": previous,
        "delta": latest["mean"] - previous["mean"],
    }


def _filter_history(
    history: list[dict],
    metric_filter: str,
    time_filter: str,
    today: date | None = None,
) -> list[dict]:
    if metric_filter not in {"all", "temperature", "ndvi"}:
        raise ValueError("Unsupported history metric filter.")
    day_windows = {"all": None, "90_days": 90, "180_days": 180, "365_days": 365}
    if time_filter not in day_windows:
        raise ValueError("Unsupported history time filter.")

    cutoff = None
    if day_windows[time_filter] is not None:
        cutoff = (today or date.today()) - timedelta(days=day_windows[time_filter])

    filtered = []
    for record in history:
        if metric_filter != "all" and record["metric"] != metric_filter:
            continue
        try:
            acquired_date = date.fromisoformat(record["acquired_at"])
        except (TypeError, ValueError) as exc:
            raise ValueError("History has an invalid acquisition date.") from exc
        if cutoff is None or acquired_date >= cutoff:
            filtered.append(record)
    return filtered


def render(language: str) -> None:
    def t(key: str) -> str:
        return translate(language, key)

    dashboard = dict(st.session_state.get("real_data_dashboard", {}))
    try:
        history = load_analysis_history()
    except LandsatHistoryError as exc:
        st.error(t("dashboard_history_error").format(error=exc))
        history = []
    for record in history:
        if record["metric"] not in dashboard:
            dashboard[record["metric"]] = _dashboard_value(record)
    temperature = dashboard.get("temperature")
    ndvi = dashboard.get("ndvi")
    has_real_metrics = temperature is not None or ndvi is not None

    st.markdown(
        f"""
        <section class="tgi-hero">
            <div class="tgi-hero-eyebrow">{escape(t("dashboard_hero_eyebrow"))}</div>
            <h2>{escape(t("home_title"))}</h2>
            <p>{escape(t("home_intro"))}</p>
            <div class="tgi-hero-source">{escape(t("dashboard_catalog_source"))}</div>
        </section>
        """,
        unsafe_allow_html=True,
    )
    if not has_real_metrics:
        st.info(t("dashboard_empty"))

    st.subheader(t("dashboard_indicators"))
    indicators = (
        (
            "metric_lst",
            "metric_lst_note",
            "\u2014" if temperature is None else f"{temperature['mean']:.2f} °C",
        ),
        (
            "metric_ndvi",
            "metric_ndvi_note",
            "\u2014" if ndvi is None else f"{ndvi['mean']:.3f}",
        ),
        (
            "dashboard_coverage_temperature",
            "dashboard_quality_note",
            "\u2014" if temperature is None else f"{temperature['valid_pixel_pct']:.1f}%",
        ),
        (
            "dashboard_coverage_ndvi",
            "dashboard_quality_note",
            "\u2014" if ndvi is None else f"{ndvi['valid_pixel_pct']:.1f}%",
        ),
    )
    for column, (label_key, note_key, value) in zip(st.columns(4), indicators):
        with column:
            st.metric(label=t(label_key), value=value)
            st.caption(t(note_key))

    st.subheader(t("dashboard_scope"))
    with st.container(border=True):
        scope_columns = st.columns((1, 1.4))
        west, south, east, north = TEHRAN_AREA_BBOX
        with scope_columns[0]:
            st.markdown("**" + t("dashboard_scope") + "**")
            st.write(t("dashboard_scope_note"))
            st.caption(
                f"{west:.2f}, {south:.2f} — {east:.2f}, {north:.2f}"
            )
        with scope_columns[1]:
            st.markdown("**" + t("dashboard_source") + "**")
            st.write(t("dashboard_catalog_source"))
            st.caption(t("dashboard_resolution_detail"))

    st.subheader(t("dashboard_data_status"))
    source_scene_ids = {
        value["scene_id"]
        for value in (temperature, ndvi)
        if value is not None
    }
    if not source_scene_ids:
        source_value = t("dashboard_source_value")
        update_value = t("dashboard_update_value")
        quality_value = t("dashboard_quality_value")
    else:
        source_value = (
            t("dashboard_source_scene").format(scene=next(iter(source_scene_ids)))
            if len(source_scene_ids) == 1
            else t("dashboard_source_mixed")
        )
        updated_values = [
            value["updated_at"]
            for value in (temperature, ndvi)
            if value is not None
        ]
        acquired_values = [
            value["acquired_at"]
            for value in (temperature, ndvi)
            if value is not None
        ]
        update_value = t("dashboard_update_scene").format(
            acquired=max(acquired_values),
            updated=max(updated_values)
        )
        quality_value = t("dashboard_quality_scene").format(
            temperature=(
                "—" if temperature is None else f"{temperature['valid_pixel_pct']:.1f}%"
            ),
            ndvi="—" if ndvi is None else f"{ndvi['valid_pixel_pct']:.1f}%",
        )
    status = (
        ("dashboard_source", source_value),
        ("dashboard_update", update_value),
        ("dashboard_quality", quality_value),
    )
    for column, (title_key, value) in zip(st.columns(3), status):
        with column:
            with st.container(border=True):
                st.markdown("**" + t(title_key) + "**")
                st.write(value)

    st.subheader(t("dashboard_capability_title"))
    available_features = (
        "dashboard_available_catalog",
        "dashboard_available_analysis",
        "dashboard_available_map",
        "dashboard_available_history",
    )
    pending_features = (
        "dashboard_pending_regions",
        "dashboard_pending_landcover",
        "dashboard_pending_green",
        "dashboard_pending_scenarios",
        "dashboard_pending_3d",
        "dashboard_pending_weather",
    )
    feature_columns = st.columns(2)
    with feature_columns[0]:
        with st.container(border=True):
            st.markdown("#### " + t("dashboard_available_title"))
            for key in available_features:
                st.markdown(f"**✓** {t(key)}")
    with feature_columns[1]:
        with st.container(border=True):
            st.markdown("#### " + t("dashboard_pending_title"))
            for key in pending_features:
                st.markdown(f"**—** {t(key)}")
            st.caption(t("dashboard_pending_note"))

    with st.expander(t("dashboard_methods"), expanded=False):
        for key in (
            "dashboard_lst_definition",
            "dashboard_ndvi_definition",
            "dashboard_hotspot_definition",
            "dashboard_vulnerability_definition",
            "dashboard_date_definition",
        ):
            st.write(t(key))

    if history:
        st.subheader(t("dashboard_history_title"))
        st.caption(t("dashboard_history_note"))
        filter_columns = st.columns(2)
        with filter_columns[0]:
            metric_filter = st.selectbox(
                t("dashboard_history_metric_filter"),
                options=("all", "temperature", "ndvi"),
                format_func=lambda value: t(
                    {
                        "all": "dashboard_history_filter_all",
                        "temperature": "dashboard_history_temperature_metric",
                        "ndvi": "dashboard_history_ndvi_metric",
                    }[value]
                ),
                key="dashboard_history_metric_filter",
            )
        with filter_columns[1]:
            time_filter = st.selectbox(
                t("dashboard_history_time_filter"),
                options=("all", "90_days", "180_days", "365_days"),
                format_func=lambda value: t(
                    {
                        "all": "dashboard_history_filter_all_time",
                        "90_days": "dashboard_history_filter_90_days",
                        "180_days": "dashboard_history_filter_180_days",
                        "365_days": "dashboard_history_filter_365_days",
                    }[value]
                ),
                key="dashboard_history_time_filter",
            )
        try:
            filtered_history = _filter_history(history, metric_filter, time_filter)
        except ValueError as exc:
            st.error(t("dashboard_history_error").format(error=exc))
            return
        if not filtered_history:
            st.info(t("dashboard_history_filter_empty"))
            return
        display_rows = []
        for record in filtered_history:
            is_temperature = record["metric"] == "temperature"
            display_rows.append(
                {
                    t("dashboard_history_scene"): record["scene_id"],
                    t("dashboard_history_date"): record["acquired_at"],
                    t("dashboard_history_metric"): t(
                        "dashboard_history_temperature_metric"
                        if is_temperature
                        else "dashboard_history_ndvi_metric"
                    ),
                    t("dashboard_history_mean"): (
                        f"{record['mean']:.2f} °C"
                        if is_temperature
                        else f"{record['mean']:.3f}"
                    ),
                    t("dashboard_history_median"): (
                        f"{record['median']:.2f}"
                        if is_temperature
                        else f"{record['median']:.3f}"
                    ),
                    t("dashboard_history_p95"): (
                        f"{record['percentile_95']:.2f}"
                        if is_temperature
                        else f"{record['percentile_95']:.3f}"
                    ),
                    t("dashboard_history_valid_pct"): (
                        f"{record['valid_pixel_pct']:.1f}%"
                    ),
                }
            )
        st.dataframe(display_rows, hide_index=True)
        st.download_button(
            label=t("dashboard_history_download"),
            data=_history_export_csv(filtered_history),
            file_name="tehran_landsat_analysis_history.csv",
            mime="text/csv",
            key="dashboard_history_download_csv",
        )
        st.markdown(f"**{t('dashboard_scene_comparison_title')}**")
        st.caption(t("dashboard_scene_comparison_note"))
        comparisons = (
            (
                "temperature",
                "dashboard_history_temperature",
                "dashboard_scene_comparison_temperature",
                2,
                "°C",
            ),
            (
                "ndvi",
                "dashboard_history_ndvi",
                "dashboard_scene_comparison_ndvi",
                3,
                "",
            ),
        )
        comparison_columns = st.columns(2)
        for column, (metric, title_key, label_key, precision, unit) in zip(
            comparison_columns,
            comparisons,
        ):
            if metric_filter not in {"all", metric}:
                continue
            comparison = _latest_scene_comparison(filtered_history, metric)
            if comparison is None:
                continue
            latest = comparison["latest"]
            previous = comparison["previous"]
            delta = comparison["delta"]
            with column:
                st.markdown(f"**{t(title_key)}**")
                st.metric(
                    label=t(label_key).format(
                        date=latest["acquired_at"],
                        previous_date=previous["acquired_at"],
                    ),
                    value=f"{latest['mean']:.{precision}f}{unit}",
                    delta=f"{delta:+.{precision}f}{unit}",
                )
                st.caption(
                    t("dashboard_scene_comparison_coverage").format(
                        latest=latest["valid_pixel_pct"],
                        previous=previous["valid_pixel_pct"],
                    )
                )
        for metric, title_key, axis_key in (
            (
                "temperature",
                "dashboard_history_temperature",
                "dashboard_history_temperature_axis",
            ),
            ("ndvi", "dashboard_history_ndvi", "dashboard_history_ndvi_axis"),
        ):
            metric_history = [
                record
                for record in filtered_history
                if record["metric"] == metric
            ]
            if not metric_history:
                continue
            st.markdown(f"**{t(title_key)}**")
            chart_data = [
                {
                    t("dashboard_history_date"): record["acquired_at"],
                    t("dashboard_history_value"): record["mean"],
                }
                for record in reversed(metric_history)
            ]
            st.line_chart(
                chart_data,
                x=t("dashboard_history_date"),
                y=t("dashboard_history_value"),
                x_label=t("dashboard_history_date"),
                y_label=t(axis_key),
            )
