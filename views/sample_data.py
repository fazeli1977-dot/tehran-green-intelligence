import streamlit as st

import demo_data

from i18n.service import translate


def _table_rows(rows: list[dict], language: str) -> list[dict]:
    fields = (
        ("district_no", "sample_col_district"),
        ("name_fa" if language == "fa" else "name_en", "sample_col_name"),
        ("centroid_lat", "sample_col_lat"),
        ("centroid_lon", "sample_col_lon"),
        ("vegetation_pct", "sample_col_vegetation"),
        ("impervious_pct", "sample_col_impervious"),
        ("lst_c", "sample_col_lst"),
        ("shade_deficit_pct", "sample_col_shade"),
        ("green_score", "sample_col_green_score"),
        ("priority_score", "sample_col_priority"),
        ("intervention_fa" if language == "fa" else "intervention_en",
         "sample_col_intervention"),
    )
    return [
        {translate(language, label): row[field] for field, label in fields}
        for row in rows
    ]


def render(language: str) -> None:
    def t(key: str) -> str:
        return translate(language, key)

    st.header(t("sample_title"))
    st.warning(t("sample_notice"))
    st.caption(t("sample_geo_disclaimer"))
    st.caption(t("sample_population_disclaimer"))

    rows = demo_data.get_districts()
    validation_errors = demo_data.validate_records(rows)
    if validation_errors:
        raise demo_data.DemoDataError("; ".join(validation_errors))

    st.subheader(t("sample_metadata"))
    metadata = (
        ("sample_source", "sample_source_value"),
        ("sample_date", "sample_date_value"),
        ("sample_resolution", "sample_resolution_value"),
        ("sample_method", "sample_method_value"),
        ("sample_quality", "sample_quality_value"),
    )
    for column, (label_key, value_key) in zip(st.columns(3), metadata[:3]):
        with column:
            st.markdown(f"**{t(label_key)}**")
            st.write(t(value_key))
    for column, (label_key, value_key) in zip(st.columns(2), metadata[3:]):
        with column:
            st.markdown(f"**{t(label_key)}**")
            st.write(t(value_key))

    st.subheader(t("sample_filters"))
    vegetation = st.slider(
        t("sample_filter_vegetation"),
        min_value=0.0,
        max_value=100.0,
        value=0.0,
        step=1.0,
        key="sample_min_vegetation",
    )
    max_temperature = st.slider(
        t("sample_filter_temperature"),
        min_value=20.0,
        max_value=60.0,
        value=60.0,
        step=0.5,
        key="sample_max_temperature",
    )
    priority = st.slider(
        t("sample_filter_priority"),
        min_value=0.0,
        max_value=100.0,
        value=0.0,
        step=5.0,
        key="sample_min_priority",
    )
    visible = demo_data.filter_records(rows, vegetation, max_temperature, priority)
    st.caption(t("sample_rows_shown").format(count=len(visible)))

    st.subheader(t("sample_indicators"))
    aggregates = demo_data.aggregate(visible)
    metric_specs = (
        ("sample_mean_vegetation", "veg_mean_pct", "%"),
        ("sample_mean_impervious", "impervious_mean_pct", "%"),
        ("sample_mean_lst", "lst_mean_c", "°C"),
        ("sample_max_lst", "lst_max_c", "°C"),
        ("sample_mean_shade", "shade_deficit_mean_pct", "%"),
        ("sample_mean_green_score", "green_score_mean", "/100"),
        ("sample_high_priority", "priority_high_count", ""),
    )
    for start in range(0, len(metric_specs), 4):
        specs = metric_specs[start : start + 4]
        for column, (label_key, value_key, unit) in zip(st.columns(4), specs):
            value = aggregates[value_key]
            display = "—" if not visible else f"{value:.1f}{unit}"
            if visible and value_key == "priority_high_count":
                display = f"{int(value)}"
            column.metric(t(label_key), display)

    st.caption(t("sample_aggregation_note"))
    st.subheader(t("sample_table"))
    st.dataframe(_table_rows(visible, language), use_container_width=True, hide_index=True)
    st.download_button(
        t("sample_download"),
        data=demo_data.to_csv_text(visible, with_bom=True).encode("utf-8"),
        file_name=t("sample_csv_name"),
        mime="text/csv; charset=utf-8",
        key="sample_data_download",
    )
