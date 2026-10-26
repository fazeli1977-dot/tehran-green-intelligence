import streamlit as st

from i18n.service import translate


def render(language: str) -> None:
    st.header(translate(language, "about_title"))
    st.write(translate(language, "about_intro"))
    st.subheader(translate(language, "scope_title"))
    st.write(translate(language, "scope_text"))
    st.subheader(translate(language, "science_title"))
    st.write(translate(language, "science_text"))
    st.subheader(translate(language, "status_title"))
    st.info(translate(language, "status_text"))
