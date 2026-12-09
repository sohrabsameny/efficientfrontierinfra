"""Entry point of the web app.

Run it with ``efrontier web`` (local mode: your registry and data persist on your machine) or
``streamlit run streamlit_app.py`` from the repository root (public mode, as on Streamlit
Community Cloud). ``state.py`` explains the two modes.
"""

from __future__ import annotations

import streamlit as st

from efrontier import __version__
from efrontier.webapp.state import PUBLIC, page_path

REPO_URL = "https://github.com/sohrabsameny/efficientfrontierinfra"


def main() -> None:
    st.set_page_config(page_title="Efficient frontier", page_icon=":material/show_chart:", layout="wide")
    pages = {
        "Analyse": [
            st.Page(page_path("frontier"), title="Frontier", icon=":material/show_chart:", default=True),
            st.Page(page_path("inputs"), title="Direct inputs", icon=":material/tune:"),
        ],
        "Assets": [
            st.Page(page_path("add_assets"), title="Add assets", icon=":material/add_circle:"),
            st.Page(page_path("library"), title="Your assets", icon=":material/inventory_2:"),
        ],
        "Help": [
            st.Page(page_path("guide"), title="Guide", icon=":material/menu_book:"),
        ],
    }
    nav = st.navigation(pages, position="top")
    nav.run()
    st.divider()
    mode = "public mode: nothing you add is stored" if PUBLIC else "local mode"
    st.caption(f"efrontier v{__version__} · {mode} · [source code]({REPO_URL}) · "
               "for analysis and education, not investment advice")


if __name__ == "__main__":
    main()
