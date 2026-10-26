import pandas as pd
import streamlit as st

from i18n.service import translate
from src.vegetation.land_cover import (
    CLASS_KEYS,
    IMPERVIOUS_CLASSES,
    VEGETATION_CLASSES,
    classify_demo_records,
    mean_composition,
    validate_classified_records,
)


def render(language: str) -> None:
    def t(key: str) -> str:
        return translate(language, key)

    records = classify_demo_records()
    errors = validate_classified_records(records)
    if errors:
        raise ValueError("; ".join(errors))

    rtl = language == "fa"
    st.header(t("land_cover_title"))
    st.warning(t("land_cover_demo_notice"))
    st.caption(t("land_cover_method"))
    st.caption(t("land_cover_metadata"))

    names = {
        row["district_no"]: row["name_fa"] if rtl else row["name_en"]
        for row in records
    }
    district_options = [0, *names]
    selection = st.selectbox(
        t("land_cover_select_district"),
        district_options,
        format_func=lambda district: (
            t("land_cover_all_districts")
            if district == 0
            else names[district]
        ),
        key="land_cover_district",
    )
    selected_rows = (
        records if selection == 0 else [row for row in records if row["district_no"] == selection]
    )
    composition = mean_composition(selected_rows)

    st.subheader(
        t("land_cover_average_title")
        if selection == 0
        else t("land_cover_selected_title").format(name=names[selection])
    )
    st.caption(t("land_cover_aggregation_note"))

    chart_data = pd.DataFrame(
        {
            t("land_cover_percentage"): [
                composition[class_key] for class_key in CLASS_KEYS
            ]
        },
        index=[t(class_key) for class_key in CLASS_KEYS],
    )
    st.bar_chart(chart_data, horizontal=True, color="#16856B")

    vegetation_share = sum(composition[key] for key in VEGETATION_CLASSES)
    impervious_share = sum(composition[key] for key in IMPERVIOUS_CLASSES)
    metric_columns = st.columns(2)
    metric_columns[0].metric(t("land_cover_vegetation_total"), f"{vegetation_share:.1f} %")
    metric_columns[1].metric(t("land_cover_impervious_total"), f"{impervious_share:.1f} %")

    st.subheader(t("land_cover_table"))
    rows = [
        {
            t("land_cover_class"): t(class_key),
            t("land_cover_percentage"): composition[class_key],
            t("land_cover_status"): t("land_cover_synthetic_status"),
        }
        for class_key in CLASS_KEYS
    ]
    st.dataframe(rows, hide_index=True)
    st.info(t("land_cover_confidence"))
