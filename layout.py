# -*- coding: utf-8 -*-
"""Tehran Green Intelligence — layout helpers (RTL/LTR + page chrome)."""
from __future__ import annotations

import streamlit as st

from service import translate, is_rtl


def apply_direction(lang: str) -> None:
    """Apply RTL for fa, LTR for en, without breaking navigation widgets."""
    rtl = is_rtl(lang)
    st.markdown(
        f"""
        <style>
        /* Directional alignment for prose and lists */
        [data-testid="stMarkdownContainer"] {{ direction: {'rtl' if rtl else 'ltr'}; }}
        .tgi-rtl {{ direction: rtl; text-align: right; }}
        .tgi-ltr {{ direction: ltr; text-align: left; }}
        .tgi-prose {{ {'text-align: right;' if rtl else 'text-align: left;'} unicode-bidi: plaintext; }}
        .tgi-prose ul {{ {'padding-right: 1.2rem;' if rtl else 'padding-left: 1.2rem;'} }}
        /* Keep sidebar navigation usable regardless of language */
        [data-testid="stSidebar"] {{ direction: {'rtl' if rtl else 'ltr'}; }}
        [data-testid="stSidebarNav"] {{ direction: ltr; }}
        .tgi-legend-item {{
            display: flex; align-items: center; gap: .5rem; margin: .2rem 0;
            {'justify-content: flex-end;' if rtl else 'justify-content: flex-start;'}
        }}
        .tgi-swatch {{ width: 1rem; height: 1rem; border-radius: .2rem; display: inline-block; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def prose(text: str) -> None:
    """Render paragraph text that aligns with the current language."""
    st.markdown(f'<p class="tgi-prose">{text}</p>', unsafe_allow_html=True)


def bullet_list(items: list[str]) -> None:
    """Render an RTL-aware bullet list."""
    lis = "".join(f"<li>{i}</li>" for i in items)
    st.markdown(f'<ul class="tgi-prose">{lis}</ul>', unsafe_allow_html=True)


def page_header(lang: str) -> None:
    st.title(translate(lang, "app_title"))
    st.caption(translate(lang, "app_subtitle"))
    apply_direction(lang)
