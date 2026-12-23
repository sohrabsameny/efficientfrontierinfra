"""Guide: adding assets and your own data, and how the frontier is computed."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, guide, tr
from efrontier.webapp.languages import tabs
from efrontier.webapp.state import page_path

st.title(tr("Guide"), help=tip("guide"))
with st.container(horizontal=True):
    st.page_link(page_path("add_assets"), label=tr("Add assets"), icon=":material/add_circle:")
    st.page_link(page_path("frontier"), label=tr("Frontier"), icon=":material/show_chart:")

tab_assets, tab_method = tabs([N_("Adding assets and your own data"), N_("How the frontier is computed")], "guide_tab")
for tab, name in ((tab_assets, "adding_assets"), (tab_method, "method")):
    with tab:
        text = guide(name)
        st.markdown(text.split("\n", 1)[1] if text.startswith("# ") else text)
