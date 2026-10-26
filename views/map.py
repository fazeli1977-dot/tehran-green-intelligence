import streamlit as st

import map_view as map_data
import pydeck as pdk

from i18n.service import translate


def _polygon(feature: dict) -> list:
    return feature["geometry"]["coordinates"][0]


def render(language: str) -> None:
    def t(key: str) -> str:
        return translate(language, key)

    data = map_data.get_sample_data()
    rtl = language == "fa"

    st.header(t("map_title"))
    st.warning(t("map_sample_warning"))
    st.caption(t("map_geometry_disclaimer"))

    with st.sidebar:
        st.subheader(t("map_layers"))
        show_border = st.checkbox(t("map_layer_border"), value=True, key="map_border")
        show_districts = st.checkbox(
            t("map_layer_districts"), value=True, key="map_districts"
        )
        show_hotspots = st.checkbox(
            t("map_layer_hotspots"), value=True, key="map_hotspots"
        )
        show_vegetation = st.checkbox(
            t("map_layer_vegetation"), value=True, key="map_vegetation"
        )

    st.button(t("map_fit_view"), key="map_fit_view")

    layers = []
    if show_border:
        layers.append(
            pdk.Layer(
                "GeoJsonLayer",
                data=data["border"],
                get_fill_color=[69, 123, 157, 18],
                get_line_color=[69, 123, 157, 230],
                line_width_min_pixels=3,
                stroked=True,
                filled=True,
                pickable=True,
            )
        )
    if show_districts:
        layers.append(
            pdk.Layer(
                "GeoJsonLayer",
                data=data["districts"],
                get_fill_color=[244, 162, 97, 20],
                get_line_color=[244, 162, 97, 190],
                line_width_min_pixels=1,
                stroked=True,
                filled=True,
                pickable=True,
            )
        )

    for visible, kind, color in (
        (show_hotspots, map_data.LAYER_HOTSPOT, map_data.HOTSPOT_COLOR),
        (show_vegetation, map_data.LAYER_VEGETATION, map_data.VEGETATION_COLOR),
    ):
        if visible:
            points = [
                {
                    **point.to_dict(),
                    "position": [point.lon, point.lat],
                    "display_name": point.name_fa if rtl else point.name_en,
                }
                for point in data["points"]
                if point.kind == kind
            ]
            layers.append(
                pdk.Layer(
                    "ScatterplotLayer",
                    data=points,
                    get_position="position",
                    get_radius=220,
                    radius_min_pixels=6,
                    get_fill_color=color,
                    get_line_color=[255, 255, 255, 220],
                    line_width_min_pixels=1,
                    pickable=True,
                )
            )

    tooltip = {
        "html": (
            "<b>{display_name}</b><br/>ID: {id}<br/>"
            "LST: {lst_c} °C<br/>District: {district}"
        ),
        "style": {
            "direction": "rtl" if rtl else "ltr",
            "backgroundColor": "#17352B",
            "color": "white",
        },
    }
    view_state = pdk.ViewState(
        latitude=data["center"]["lat"],
        longitude=data["center"]["lon"],
        zoom=10.2,
        pitch=0,
    )
    deck = pdk.Deck(
        layers=layers,
        initial_view_state=view_state,
        map_style=None,
        tooltip=tooltip,
    )
    st.pydeck_chart(deck)

    legend = (
        ("#e63946", t("map_legend_hotspot")),
        ("#2a9d8f", t("map_legend_vegetation")),
        ("#f4a261", t("map_legend_districts")),
        ("#457b9d", t("map_legend_border")),
    )
    st.subheader(t("map_legend"))
    for color, label in legend:
        st.markdown(
            f'<div class="tgi-legend-item"><span class="tgi-swatch" '
            f'style="background:{color}"></span><span>{label}</span></div>',
            unsafe_allow_html=True,
        )
    st.caption(t("map_tooltip_hint"))
    st.caption(t("map_basemap_note"))

    st.subheader(t("map_select_point"))
    points = data["points"]
    no_selection = t("map_no_selection")
    point_ids: dict[str, str] = {}
    for point in points:
        name = point.name_fa if rtl else point.name_en
        kind_key = (
            "kind_hotspot"
            if point.kind == map_data.LAYER_HOTSPOT
            else "kind_vegetation"
        )
        point_ids[f"{point.id} — {name} ({t(kind_key)})"] = point.id
    options = [no_selection, *point_ids]
    choice = st.selectbox(
        t("map_select_point"),
        options,
        key="map_selected_point",
    )
    if choice == no_selection:
        st.info(t("map_select_hint"))
        return

    point_id = point_ids[choice]
    selected = map_data.get_point_by_id(point_id, points)
    if selected is None:
        raise ValueError(f"Selected sample point was not found: {point_id}")

    st.subheader(t("map_selected_details"))
    kind_key = (
        "kind_hotspot"
        if selected.kind == map_data.LAYER_HOTSPOT
        else "kind_vegetation"
    )
    details = (
        (t("map_details_id"), selected.id),
        (t("map_details_name"), selected.name_fa if rtl else selected.name_en),
        (t("map_details_coords"), f"{selected.lat}, {selected.lon}"),
        (t("map_details_district"), str(selected.district)),
        (t("map_details_kind"), t(kind_key)),
        (t("map_details_lst"), f"{selected.lst_c} °C"),
        (t("map_details_veg"), f"{selected.vegetation_pct} %"),
        (t("map_details_imp"), f"{selected.impervious_pct} %"),
        (t("map_details_heat"), str(selected.heat_index)),
        (t("map_details_shade"), str(selected.shade_deficit)),
        (
            t("map_details_intervention"),
            selected.intervention_fa if rtl else selected.intervention_en,
        ),
    )
    for label, value in details:
        st.markdown(f"**{label}:** {value}")
