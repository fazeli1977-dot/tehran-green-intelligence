import streamlit as st

from config.settings import (
    INITIAL_SIDEBAR_STATE,
    PAGE_ICON,
    PAGE_LAYOUT,
    PAGE_TITLE,
)
from ui.layout import (
    apply_direction,
    render_footer,
    render_header,
    render_sidebar,
)
from views import about, home, real_data

st.set_page_config(
    page_title=PAGE_TITLE,
    page_icon=PAGE_ICON,
    layout=PAGE_LAYOUT,
    initial_sidebar_state=INITIAL_SIDEBAR_STATE,
)

language, page = render_sidebar()
apply_direction(language)
render_header(language)

if page == "home":
    home.render(language)
elif page == "real_data":
    real_data.render(language)
else:
    about.render(language)

render_footer(language)
