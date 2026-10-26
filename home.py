# -*- coding: utf-8 -*-
"""
Tehran Green Intelligence — main app (Stage 5).

Stage 4 dashboard (welcome + sample KPI overview) is preserved and extended
with the Stage 5 interactive Tehran map section.

NOTE: This file was REBUILT in stage 5 because the original stage-4 home.py
was not available in the workspace; it is written to be compatible with the
existing service.py / layout.py / map_view.py / fa.json / en.json.

Run:  streamlit run home.py
"""
from __future__ import annotations

import streamlit as st

from service import translate, is_rtl
from layout import apply_direction, prose, bullet_list, page_header

# map_view imports are kept inside try/except so the dashboard still renders
# even before pydeck-related deps are installed (import is optional in UI).
try:
    import map_view as mv
    _MAPVIEW_OK = True
except Exception:  # pragma: no cover
    mv = None
    _MAPVIEW_OK = False

try:
    import pydeck as pdk  # noqa: F401
    _PYDECK_OK = True
except Exception:  # pragma: no cover
    pdk = None
    _PYDECK_OK = False


# ---------------------------------------------------------------------------
# Stage 4 dashboard (preserved)
# ---------------------------------------------------------------------------
def render_dashboard(lang: str) -> None:
    st.header(translate(lang, "home_welcome"))
    prose(translate(lang, "home_description"))
    rtl = is_rtl(lang)
    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("🌿" + (" " + "پوشش گیاهی" if rtl else " Vegetation"), "12.4 %",
                  translate(lang, "footer_note") if False else None)
    with c2:
        st.metric("🔥" + (" " + "نقاط داغ نمونه" if rtl else " Sample hotspots"), "8")
    with c3:
        st.metric("🌱" + (" " + "کمبود پوشش نمونه" if rtl else " Sample deficit spots"), "8")
    st.info(translate(lang, "map_sample_warning"))


# ---------------------------------------------------------------------------
# Stage 5: Tehran map section
# ---------------------------------------------------------------------------
def _hex_ring(feature: dict) -> list:
    return feature["geometry"]["coordinates"][0]


def render_map_section(lang: str) -> None:
    st.header(translate(lang, "map_title"))
    st.warning(translate(lang, "map_sample_warning"))

    if not _MAPVIEW_OK:
        st.error("map_view.py import failed.")
        return

    data = mv.get_sample_data()
    points = data["points"]

    if not _PYDECK_OK:
        st.error(translate(lang, "map_pydeck_unavailable"))

    rtl = is_rtl(lang)

    # --- layer toggles -----------------------------------------------------
    st.sidebar.subheader(translate(lang, "map_title"))
    show_border = st.sidebar.checkbox(translate(lang, "map_layer_border"), value=True)
    show_districts = st.sidebar.checkbox(translate(lang, "map_layer_districts"), value=True)
    show_hotspots = st.sidebar.checkbox(translate(lang, "map_layer_hotspots"), value=True)
    show_vegetation = st.sidebar.checkbox(translate(lang, "map_layer_vegetation"), value=True)

    # --- point selection (reliable selectbox; click-select is unreliable) ---
    st.subheader(translate(lang, "map_select_point"))
    st.caption(translate(lang, "map_select_hint"))
    options = ["—"] + mv.point_options(points)
    choice = st.selectbox(translate(lang, "map_select_point"), options, index=0,
                          label_visibility="collapsed")
    selected = None
    if choice != "—":
        pid = choice.split(" — ")[0]
        selected = mv.get_point_by_id(pid, points)

    # --- legend ------------------------------------------------------------
    st.subheader(translate(lang, "map_legend"))
    legend_items = [
        ("#e63946", translate(lang, "map_legend_hotspot")),
        ("#2a9d8f", translate(lang, "map_legend_vegetation")),
        ("#f4a261", translate(lang, "map_legend_districts")),
        ("#457b9d", translate(lang, "map_legend_border")),
    ]
    cls = "tgi-legend-item" if not rtl else "tgi-legend-item"
    st.markdown(
        "".join(
            f'<div class="{cls}"><span class="tgi-swatch" style="background:{c}"></span>'
            f'<span>{t}</span></div>'
            for c, t in legend_items
        ),
        unsafe_allow_html=True,
    )
    st.caption(translate(lang, "map_tooltip_hint"))

    # --- pydeck layers -----------------------------------------------------
    layers = []
    if show_border:
        layers.append(pdk.Layer(
            "PolygonLayer",
            data=[data["border"]],
            get_polygon=_hex_ring,
            get_fill_color=[69, 123, 157, 20],
            get_line_color=[69, 123, 157, 220],
            line_width_min_pixels=2,
            pickable=False,
        ))
    if show_districts:
        layers.append(pdk.Layer(
            "PolygonLayer",
            data=data["districts"],
            get_polygon=_hex_ring,
            get_fill_color=[244, 162, 97, 12],
            get_line_color=[244, 162, 97, 200],
            line_width_min_pixels=1,
            pickable=True,
            tooltip=True,
        ))
    if show_hotspots:
        hot = [f for f in data["point_features"]
               if f["properties"]["kind"] == mv.LAYER_HOTSPOT]
        layers.append(pdk.Layer(
            "ScatterplotLayer", data=hot,
            get_position="geometry.coordinates",
            get_radius=220, radius_min_pixels=6,
            get_fill_color=mv.HOTSPOT_COLOR,
            pickable=True,
        ))
    if show_vegetation:
        veg = [f for f in data["point_features"]
               if f["properties"]["kind"] == mv.LAYER_VEGETATION]
        layers.append(pdk.Layer(
            "ScatterplotLayer", data=veg,
            get_position="geometry.coordinates",
            get_radius=220, radius_min_pixels=6,
            get_fill_color=mv.VEGETATION_COLOR,
            pickable=True,
        ))

    tooltip = {
        "html": "<b>{name_fa}</b><br/>{name_en}<br/>ID: {id}<br/>LST: {lst_c} °C",
        "style": {"direction": "rtl" if rtl else "ltr",
                  "backgroundColor": "#1d3557", "color": "white"},
    }

    if _PYDECK_OK:
        view_state = pdk.ViewState(
            latitude=data["center"]["lat"],
            longitude=data["center"]["lon"],
            zoom=10.2, pitch=0,
        )
        st.pydeck_chart(
            pdk.Deck(layers=layers, initial_view_state=view_state,
                     map_style="mapbox://styles/mapbox/light-v9", tooltip=tooltip),
            use_container_width=True,
        )
    else:
        st.table({
            "id": [p.id for p in points],
            "lat": [p.lat for p in points],
            "lon": [p.lon for p in points],
            "kind": [p.kind for p in points],
        })

    # --- fit-view control ---------------------------------------------------
    if _PYDECK_OK and st.button(translate(lang, "map_fit_view")):
        view_state.latitude = data["center"]["lat"]
        view_state.longitude = data["center"]["lon"]
        view_state.zoom = 10.2
        st.rerun()

    # --- selected point details --------------------------------------------
    if selected is None:
        st.info(translate(lang, "map_no_selection"))
        return
    st.subheader(translate(lang, "map_selected_details"))
    kind_label = translate(lang, "kind_hotspot" if selected.kind == mv.LAYER_HOTSPOT
                           else "kind_vegetation")
    rows = [
        (translate(lang, "map_details_id"), selected.id),
        (translate(lang, "map_details_name"),
         selected.name_fa if rtl else selected.name_en),
        (translate(lang, "map_details_coords"), f"{selected.lat}, {selected.lon}"),
        (translate(lang, "map_details_district"), str(selected.district)),
        (translate(lang, "map_details_kind"), kind_label),
        (translate(lang, "map_details_lst"), f"{selected.lst_c} °C"),
        (translate(lang, "map_details_veg"), f"{selected.vegetation_pct} %"),
        (translate(lang, "map_details_imp"), f"{selected.impervious_pct} %"),
        (translate(lang, "map_details_heat"), str(selected.heat_index)),
        (translate(lang, "map_details_shade"), str(selected.shade_deficit)),
        (translate(lang, "map_details_intervention"),
         selected.intervention_fa if rtl else selected.intervention_en),
    ]
    st.table({k: [v] for k, v in rows})


def main() -> None:
    st.set_page_config(page_title="Tehran Green Intelligence", layout="wide")
    lang = st.sidebar.selectbox(translate("en", "language_label"),
                                ("fa", "en"), format_func=lambda x: "فارسی" if x == "fa" else "English")
    page_header(lang)

# --- Stage 6 tab label (inserted by stage6_patch/install_stage6.py) ---
try:
    import stage6_ui as _stage6_ui
    _STAGE6_TAB_LABEL = _stage6_ui.TAB_LABEL.get(lang, _stage6_ui.TAB_LABEL["en"])
except Exception:
    _stage6_ui = None
    _STAGE6_TAB_LABEL = "Demo Data"
# --- end Stage 6 tab label ---
    tab_dash, tab_map, tab_demo6 = st.tabs([translate(lang, "nav_home"), translate(lang, "nav_map"), _STAGE6_TAB_LABEL])
    with tab_dash:
        render_dashboard(lang)
    with tab_map:
        render_map_section(lang)
    if _stage6_ui is not None:
        with tab_demo6:
            try:
                _stage6_ui.render_demo_tab(lang)
            except Exception as _e:  # pragma: no cover
                st.error(f"Stage 6 demo tab error: {_e}")
# --- end Stage 6 demo data tab ---
    st.caption(translate(lang, "footer_note"))


if __name__ == "__main__":
    main()
