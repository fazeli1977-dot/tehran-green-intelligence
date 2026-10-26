# -*- coding: utf-8 -*-
"""
Tehran Green Intelligence — Stage 6: Demo Data UI section.

This module is *additive*: it owns its own bilingual strings (so it never
touches the user's fa.json / en.json) and is called from a single block that
``install_stage6.ps1`` inserts into the existing ``main()`` of home.py, right
after the Stage 5 map tab (inside the same ``st.tabs``). Stage 4 dashboard and
Stage 5 map code are not modified by this module and keep working unchanged.

All values come from demo_data.py and are explicitly labelled SAMPLE / NON-REAL.
"""
from __future__ import annotations

import demo_data as dd

try:  # optional: reuse the project's existing layout helpers when available
    from layout import prose as _prose  # type: ignore
except Exception:  # pragma: no cover - layout.py missing/mocked
    _prose = None

TAB_LABEL = {"fa": "داده نمونه", "en": "Demo Data"}

T = {
    "fa": {
        "title": "داده نمونه مناطق ۲۲گانه (مرحله ۶)",
        "notice": ("⚠️ داده نمونه‌اند و غیرواقعی‌اند: همه اعداد به‌صورت "
                   "ساختگی، تکرارپذیر و محلی (بدون اینترنت) تولید شده‌اند. "
                   "این جدول جای داده واقعی نیست."),
        "geo": ("مراکز مناطق و نام‌ها «جغرافیای ساختگی» هستند: یک شبکه نمونه در "
                "جعبه محیطی تقریبی تهران — نه مرز رسمی مناطق."),
        "nopop": ("فرمول‌ها بدون جمعیت‌اند: هیچ جمعیتی استفاده یا ساختگی‌سازی نمی‌شود."),
        "source": "منبع داده: محلی (demo_data.py) • نسخه: {v} • تاریخ مرجع ساختگی: {d}",
        "filter_title": "فیلترها",
        "min_veg": "حداقل پوشش گیاهی (%)",
        "max_lst": "حداکثر دمای سطح (°C)",
        "min_prio": "حداقل اولویت مداخله (۰ تا ۱۰۰)",
        "shown": "{n} منطقه از ۲۲ منطقه نمایش داده می‌شود.",
        "cards": "کارت‌های تجمیعی (بی‌جمعیت)",
        "c_veg": "میانگین پوشش گیاهی (%)",
        "c_imp": "میانگین سطح نفوذناپذیر (%)",
        "c_lst": "میانگین دمای سطح (°C)",
        "c_lst_max": "بیشینه دمای سطح (°C)",
        "c_shade": "میانگین کمبود سایه (%)",
        "c_green": "میانگین امتیاز سبز (۰–۱۰۰)",
        "c_prio": "مناطق با اولویت بالا (≥۷۰)",
        "formula_caption": ("فرمول‌ها: میانگین ساده (بدون وزن جمعیت یا مساحت). "
                            "امتیاز سبز = ۰٫۵×پوشش گیاهی + ۰٫۳×(۱۰۰−نفوذناپذیر) + "
                            "۰٫۲×(۱۰۰−کمبود سایه). اولویت = رتبه‌بندی min-max نیاز "
                            "در همین ۲۲ رکورد: نیاز = ۰٫۴×(۱۰۰−امتیاز سبز) + ۰٫۳×دمای "
                            "نرمال‌شده + ۰٫۳×کمبود سایه."),
        "table": "جدول مناطق",
        "download": "دانلود CSV (UTF-8 با BOM برای اکسل)",
        "csv_name": "tehran_districts_demo_stage6.csv",
        "cols": {
            "district_no": "منطقه", "name_fa": "نام", "centroid_lat": "عرض جغرافیایی",
            "centroid_lon": "طول جغرافیایی", "vegetation_pct": "پوشش گیاهی (%)",
            "impervious_pct": "نفوذناپذیر (%)", "lst_c": "دمای سطح (°C)",
            "heat_index": "شاخص گرما", "shade_deficit_pct": "کمبود سایه (%)",
            "green_score": "امتیاز سبز", "priority_score": "اولویت",
            "intervention_fa": "مداخله پیشنهادی", "data_status": "وضعیت",
        },
        "units": "واحدها: درصدها بر مبنای درصد؛ دما سلسیوس؛ مختصات درجه اعشاری WGS84.",
        "error": "خطا در داده نمونه: {e}",
    },
    "en": {
        "title": "22-District Demo Data (Stage 6)",
        "notice": ("⚠️ SAMPLE / NON-REAL: every number is synthetic, "
                   "deterministic and generated locally (offline). This table is "
                   "not a substitute for real data."),
        "geo": ("District centroids and names are an INVENTED geography: a synthetic "
                "grid inside an approximate Tehran bounding box — not official "
                "district boundaries."),
        "nopop": ("Formulas are population-free: no real population is used and "
                  "none is fabricated."),
        "source": "Data source: local (demo_data.py) • version: {v} • fictitious reference date: {d}",
        "filter_title": "Filters",
        "min_veg": "Minimum vegetation (%)",
        "max_lst": "Maximum land-surface temperature (°C)",
        "min_prio": "Minimum intervention priority (0–100)",
        "shown": "{n} of 22 districts shown.",
        "cards": "Aggregate cards (population-free)",
        "c_veg": "Mean vegetation (%)",
        "c_imp": "Mean impervious surface (%)",
        "c_lst": "Mean land-surface temp (°C)",
        "c_lst_max": "Max land-surface temp (°C)",
        "c_shade": "Mean shade deficit (%)",
        "c_green": "Mean green score (0–100)",
        "c_prio": "High-priority districts (≥70)",
        "formula_caption": ("Formulas: simple unweighted means (no population or "
                            "area weighting). Green score = 0.5×vegetation + "
                            "0.3×(100−impervious) + 0.2×(100−shade deficit). "
                            "Priority = min-max ranking of need within these 22 demo "
                            "records: need = 0.4×(100−green score) + 0.3×normalized "
                            "temperature + 0.3×shade deficit."),
        "table": "District table",
        "download": "Download CSV (UTF-8 with BOM for Excel)",
        "csv_name": "tehran_districts_demo_stage6.csv",
        "cols": {
            "district_no": "District", "name_en": "Name", "centroid_lat": "Latitude",
            "centroid_lon": "Longitude", "vegetation_pct": "Vegetation (%)",
            "impervious_pct": "Impervious (%)", "lst_c": "LST (°C)",
            "heat_index": "Heat index", "shade_deficit_pct": "Shade deficit (%)",
            "green_score": "Green score", "priority_score": "Priority",
            "intervention_en": "Suggested intervention", "data_status": "Status",
        },
        "units": "Units: percentages are percent; temperature in Celsius; coordinates in decimal degrees (WGS84).",
        "error": "Demo data error: {e}",
    },
}


def t(lang: str, key: str, **kw) -> str:
    """Self-contained translation (never depends on fa.json/en.json)."""
    d = T.get(lang if lang in T else "en", T["en"])
    text = d.get(key, T["en"].get(key, key))
    if kw:
        try:
            return text.format(**kw)
        except Exception:
            return text
    return text


def _table_rows(rows, lang):
    cols = T["fa"]["cols"] if lang == "fa" else T["en"]["cols"]
    out = {}
    for field, label in cols.items():
        out[label] = [r.get(field) for r in rows]
    return out


def render_demo_data_section(lang: str, key_prefix: str = "stage6") -> None:
    """Render the Stage 6 demo-data section. Safe to call inside an st.tab."""
    import streamlit as st

    st.header(t(lang, "title"))
    st.warning(t(lang, "notice"))
    st.caption(t(lang, "geo") + " — " + t(lang, "nopop"))
    st.caption(t(lang, "source", v=dd.SCHEMA_VERSION, d=dd.REFERENCE_DATE))

    try:
        rows = dd.get_districts()
    except Exception as exc:  # never crash the whole app for demo data
        st.error(t(lang, "error", e=exc))
        return

    st.subheader(t(lang, "filter_title"))
    f1, f2, f3 = st.columns(3)
    min_veg = f1.slider(t(lang, "min_veg"), 0.0, 100.0, 0.0, step=1.0,
                        key=f"{key_prefix}_min_veg")
    max_lst = f2.slider(t(lang, "max_lst"), 20.0, 60.0, 60.0, step=0.5,
                        key=f"{key_prefix}_max_lst")
    min_prio = f3.slider(t(lang, "min_prio"), 0.0, 100.0, 0.0, step=5.0,
                         key=f"{key_prefix}_min_prio")
    shown = dd.filter_records(rows, min_veg, max_lst, min_prio)
    st.caption(t(lang, "shown", n=len(shown)))

    st.subheader(t(lang, "cards"))
    agg = dd.aggregate(shown)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(t(lang, "c_veg"), f"{agg['veg_mean_pct']:.1f} %")
    c2.metric(t(lang, "c_imp"), f"{agg['impervious_mean_pct']:.1f} %")
    c3.metric(t(lang, "c_lst"), f"{agg['lst_mean_c']:.1f} °C")
    c4.metric(t(lang, "c_lst_max"), f"{agg['lst_max_c']:.1f} °C")
    c5, c6, c7 = st.columns(3)
    c5.metric(t(lang, "c_shade"), f"{agg['shade_deficit_mean_pct']:.1f} %")
    c6.metric(t(lang, "c_green"), f"{agg['green_score_mean']:.1f}")
    c7.metric(t(lang, "c_prio"), f"{int(agg['priority_high_count'])}")
    st.caption(t(lang, "formula_caption"))

    st.subheader(t(lang, "table"))
    st.caption(t(lang, "units"))
    st.dataframe(_table_rows(shown, lang), use_container_width=True, hide_index=True)

    st.download_button(
        t(lang, "download"),
        data=dd.to_csv_text(shown, with_bom=True).encode("utf-8"),
        file_name=t(lang, "csv_name"),
        mime="text/csv; charset=utf-8",
        key=f"{key_prefix}_download",
    )
