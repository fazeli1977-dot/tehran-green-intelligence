from html import escape

import streamlit as st

from config.constants import (
    DEFAULT_LANGUAGE,
    DEVELOPER_EMAIL,
    SUPPORTED_LANGUAGES,
)
from i18n.service import translate


def apply_direction(language: str) -> None:
    direction = "rtl" if language == "fa" else "ltr"
    alignment = "right" if language == "fa" else "left"
    font_family = (
        '"Vazirmatn", "Segoe UI", Tahoma, sans-serif'
        if language == "fa"
        else '"DM Sans", "Segoe UI", Arial, sans-serif'
    )
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Vazirmatn:wght@400;500;600;700&display=swap');
        :root {{
            --tgi-ink: #17352b;
            --tgi-muted: #63766d;
            --tgi-green: #16856b;
            --tgi-green-dark: #0b594b;
            --tgi-mint: #e9f4ee;
            --tgi-line: #dce7e0;
            --tgi-paper: #ffffff;
            --tgi-font-family: {font_family};
        }}
        [data-testid="stMain"],
        [data-testid="stSidebar"] {{
            direction: {direction};
            text-align: {alignment};
        }}
        [data-testid="stAppViewContainer"] {{
            background: #f5f8f6;
            color: var(--tgi-ink);
            font-family: var(--tgi-font-family) !important;
        }}
        [data-testid="stAppViewContainer"] :is(
            h1, h2, h3, h4, p, span, label, button, input, textarea, select,
            [data-testid="stMetricLabel"], [data-testid="stMetricValue"],
            [data-testid="stCaptionContainer"], [data-testid="stWidgetLabel"]
        ):not([class*="material"]):not([data-testid="stIconMaterial"]) {{
            font-family: var(--tgi-font-family) !important;
        }}
        [data-testid="stSidebar"] :is(
            p, span, label, button, input, textarea, select,
            [data-testid="stWidgetLabel"]
        ):not([class*="material"]):not([data-testid="stIconMaterial"]) {{
            font-family: var(--tgi-font-family) !important;
        }}
        [data-testid="stVegaLiteChart"] svg text {{
            font-family: var(--tgi-font-family) !important;
        }}
        [data-testid="stIconMaterial"] {{
            font-family: "Material Symbols Rounded" !important;
            font-feature-settings: "liga" !important;
        }}
        [data-testid="stMainBlockContainer"] {{
            max-width: 1440px;
            padding: 2.1rem clamp(1rem, 3vw, 2.8rem) 3rem;
        }}
        [data-testid="stMarkdownContainer"] {{
            text-align: {alignment};
            overflow-wrap: anywhere;
        }}
        [data-testid="stMarkdownContainer"] p,
        [data-testid="stCaptionContainer"],
        [data-testid="stWidgetLabel"] {{
            line-height: 1.7;
        }}
        [data-testid="stHeading"] {{
            color: var(--tgi-ink);
            letter-spacing: -0.025em;
        }}
        [data-testid="stHeadingWithActionElements"] h1 {{
            font-size: clamp(2rem, 3.5vw, 3rem);
            font-weight: 700;
        }}
        [data-testid="stHeadingWithActionElements"] h2 {{
            font-size: clamp(1.45rem, 2.4vw, 2rem);
            font-weight: 700;
        }}
        .tgi-hero {{
            position: relative;
            overflow: hidden;
            margin: 0.5rem 0 1.8rem;
            padding: clamp(1.4rem, 3vw, 2.4rem);
            border: 1px solid #d7e8dd;
            border-inline-start: 5px solid var(--tgi-green);
            border-radius: 1.25rem;
            background:
                radial-gradient(ellipse at 90% 0%, rgba(184, 222, 197, 0.55), transparent 48%),
                linear-gradient(125deg, #fff 0%, #f1f8f3 100%);
            box-shadow: 0 12px 32px rgba(23, 53, 43, 0.055);
        }}
        .tgi-hero-eyebrow {{
            margin-bottom: 0.55rem;
            color: var(--tgi-green);
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 0.09em;
            text-transform: uppercase;
        }}
        .tgi-hero h2 {{
            margin: 0;
            color: var(--tgi-ink);
            font-size: clamp(1.7rem, 3vw, 2.45rem);
            font-weight: 700;
            line-height: 1.3;
        }}
        .tgi-hero p {{
            max-width: 60rem;
            margin: 0.6rem 0 1rem;
            color: var(--tgi-muted);
            font-size: 1.02rem;
            line-height: 1.8;
        }}
        .tgi-hero-source {{
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            padding: 0.35rem 0.7rem;
            border: 1px solid #cfe2d5;
            border-radius: 999px;
            background: rgba(255, 255, 255, 0.82);
            color: var(--tgi-green-dark);
            font-size: 0.78rem;
            font-weight: 600;
        }}
        [data-testid="stSidebar"] > div:first-child {{
            background: #edf4f0;
            border-inline-end: 1px solid var(--tgi-line);
        }}
        [data-testid="stSidebar"] [role="radiogroup"] {{
            direction: {direction};
            gap: 0.35rem;
        }}
        [data-testid="stSidebar"] [data-testid="stRadioOption"] {{
            border-radius: 0.8rem;
            padding: 0.2rem 0.65rem;
        }}
        [data-testid="stMetric"] {{
            min-height: 8.4rem;
            padding: 1.1rem 1.25rem;
            border: 1px solid var(--tgi-line);
            border-radius: 1rem;
            background: linear-gradient(145deg, #fff 35%, #f7fbf8);
            box-shadow: 0 5px 20px rgba(23, 53, 43, 0.045);
            transition: transform 160ms ease, box-shadow 160ms ease;
        }}
        [data-testid="stMetric"]:hover {{
            transform: translateY(-2px);
            box-shadow: 0 10px 24px rgba(23, 53, 43, 0.085);
        }}
        [data-testid="stMetricLabel"] p {{
            color: var(--tgi-muted);
            font-weight: 600;
        }}
        [data-testid="stMetricValue"] {{
            color: var(--tgi-green-dark);
            font-variant-numeric: tabular-nums;
            font-weight: 700;
        }}
        [data-testid="stVerticalBlockBorderWrapper"] {{
            border-color: var(--tgi-line);
            border-radius: 1rem;
            background: var(--tgi-paper);
            box-shadow: 0 5px 20px rgba(23, 53, 43, 0.035);
        }}
        [data-testid="stAlert"] {{
            border-radius: 0.9rem;
        }}
        [data-testid="stBaseButton-primary"] {{
            border-radius: 0.75rem;
            background: var(--tgi-green);
            border-color: var(--tgi-green);
        }}
        [data-testid="stBaseButton-primary"]:hover {{
            background: var(--tgi-green-dark);
            border-color: var(--tgi-green-dark);
        }}
        [data-testid="stTextInputRootElement"],
        [data-testid="stSelectbox"] [data-baseweb="select"] > div {{
            border-radius: 0.7rem;
        }}
        [data-testid="stDataFrame"] {{
            border: 1px solid var(--tgi-line);
            border-radius: 0.9rem;
            overflow: hidden;
        }}
        @media (max-width: 768px) {{
            [data-testid="stMainBlockContainer"] {{
                padding: 1.2rem 0.9rem 2rem;
            }}
            [data-testid="stMetric"] {{
                min-height: 7.4rem;
                padding: 0.9rem;
            }}
        }}
        .tgi-footer {{
            direction: {direction};
            text-align: {alignment};
            color: var(--tgi-muted);
            font-size: 0.82rem;
            padding: 0.8rem 0;
            border-top: 1px solid var(--tgi-line);
        }}
        .tgi-footer a {{
            color: var(--tgi-green-dark);
            direction: ltr;
            unicode-bidi: isolate;
            display: inline-block;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar() -> tuple[str, str]:
    if "language" not in st.session_state:
        st.session_state.language = DEFAULT_LANGUAGE
    with st.sidebar:
        language = st.selectbox(
            translate(st.session_state.language, "language_label"),
            options=SUPPORTED_LANGUAGES,
            format_func=lambda value: {"fa": "فارسی", "en": "English"}[value],
            key="language",
        )
        st.divider()
        page = st.radio(
            translate(language, "navigation"),
            options=("home", "real_data", "about"),
            format_func=lambda value: translate(language, f"nav_{value}"),
            key="page",
        )
        st.divider()
        st.caption(translate(language, "sidebar_note"))
    return language, page


def render_header(language: str) -> None:
    st.title("🌿 " + translate(language, "app_title"))
    st.write(translate(language, "app_subtitle"))


def render_footer(language: str) -> None:
    st.divider()
    label = escape(translate(language, "footer"))
    email = escape(DEVELOPER_EMAIL)
    st.markdown(
        f'<footer class="tgi-footer">{label} '
        f'<a href="mailto:{email}">{email}</a></footer>',
        unsafe_allow_html=True,
    )
