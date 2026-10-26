import pandas as pd
import streamlit as st

import demo_data
from src.heat.analysis import summarize_heat
from i18n.service import translate


def render(language: str) -> None:
    def t(key: str) -> str:
        return translate(language, key)

    rows = demo_data.get_districts()
    errors = demo_data.validate_records(rows)
    if errors:
        raise demo_data.DemoDataError("; ".join(errors))
    result = summarize_heat(rows)
    rtl = language == "fa"

    st.header(t("heat_title"))
    st.warning(t("heat_demo_notice"))
    st.caption(t("heat_lst_explainer"))
    st.caption(t("heat_scope_note"))
    st.info(t("heat_temporal_unavailable"))

    metrics = (
        ("heat_mean_lst", result["mean_lst_c"], "°C"),
        ("heat_max_lst", result["max_lst_c"], "°C"),
        ("heat_mean_vegetation", result["mean_vegetation_pct"], "%"),
        ("heat_mean_impervious", result["mean_impervious_pct"], "%"),
    )
    for start in range(0, len(metrics), 4):
        for column, (label_key, value, unit) in zip(
            st.columns(4), metrics[start : start + 4]
        ):
            column.metric(t(label_key), f"{value:.1f} {unit}")

    st.subheader(t("heat_top_title"))
    st.caption(t("heat_top_note").format(count=result["hot_sample_count"]))
    top_rows = result["districts_by_lst"][: result["hot_sample_count"]]
    top_table = [
        {
            t("heat_district"): (
                row["name_fa"] if rtl else row["name_en"]
            ),
            t("heat_lst"): row["lst_c"],
            t("heat_vegetation"): row["vegetation_pct"],
            t("heat_impervious"): row["impervious_pct"],
        }
        for row in top_rows
    ]
    st.dataframe(top_table, hide_index=True)

    st.subheader(t("heat_district_chart"))
    district_column = "name_fa" if rtl else "name_en"
    temperature_data = pd.DataFrame(
        {
            t("heat_district"): [row[district_column] for row in result["districts_by_lst"]],
            t("heat_lst"): [row["lst_c"] for row in result["districts_by_lst"]],
        }
    ).set_index(t("heat_district"))
    st.bar_chart(temperature_data, y=t("heat_lst"))

    st.subheader(t("heat_vegetation_comparison"))
    comparison = pd.DataFrame(
        {
            t("heat_low_vegetation"): [result["low_vegetation_mean_lst_c"]],
            t("heat_high_vegetation"): [result["high_vegetation_mean_lst_c"]],
        },
        index=[t("heat_mean_lst")],
    )
    st.bar_chart(comparison)
    correlation = result["vegetation_lst_correlation"]
    correlation_text = (
        t("heat_correlation_unavailable")
        if correlation is None
        else f"{correlation:.2f}"
    )
    st.caption(t("heat_correlation_note").format(value=correlation_text))
    st.caption(t("heat_noncausal_note"))

    st.subheader(t("heat_latitude_groups"))
    region_labels = {
        "south": t("heat_south"),
        "center": t("heat_center"),
        "north": t("heat_north"),
    }
    region_table = [
        {
            t("heat_region"): region_labels[row["region"]],
            t("heat_count"): row["count"],
            t("heat_lst"): row["mean_lst_c"],
            t("heat_vegetation"): row["mean_vegetation_pct"],
            t("heat_impervious"): row["mean_impervious_pct"],
        }
        for row in result["regions"]
    ]
    st.dataframe(region_table, hide_index=True)
    st.caption(t("heat_latitude_note"))
