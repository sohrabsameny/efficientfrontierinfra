"""Guide: adding assets and your own data, and how the frontier is computed."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.webapp.state import DOCS_DIR, page_path

st.title("Guide", help=tip("guide"))
with st.container(horizontal=True):
    st.page_link(page_path("add_assets"), label="Add assets", icon=":material/add_circle:")
    st.page_link(page_path("frontier"), label="Frontier", icon=":material/show_chart:")

tab_assets, tab_method = st.tabs(["Adding assets and your own data", "How the frontier is computed"])
for tab, name in ((tab_assets, "adding_assets.md"), (tab_method, "method.md")):
    with tab:
        text = (DOCS_DIR / name).read_text(encoding="utf-8")
        st.markdown(text.split("\n", 1)[1] if text.startswith("# ") else text)
