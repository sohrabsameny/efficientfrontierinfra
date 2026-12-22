"""Entry point of the web app.

Run it with ``efrontier web`` (local mode: your registry and data persist on your machine) or
``streamlit run streamlit_app.py`` from the repository root (public mode, as on Streamlit
Community Cloud). ``state.py`` explains the two modes.
"""

from __future__ import annotations

import os

import streamlit as st

from efrontier import __version__
from efrontier.catalogue import REPO_URL
from efrontier.methods import METHODS, ORDER
from efrontier.webapp.learn import explain_on_hover
from efrontier.webapp.state import PUBLIC, page_path

#: Root-level secrets that the data sources read from the environment (never an LLM key).
SOURCE_SECRETS = ("FRED_API_KEY", "COINGECKO_API_KEY", "COINGECKO_PLAN")
#: Short menu titles of the method pages.
MENU_TITLES = {"regimes": "Regimes", "taxloss": "Tax harvesting", "costs": "Trading costs",
               "dfl": "Learned forecasts", "diversity": "Diversity", "signatures": "Signatures",
               "entropy": "Views and tail risk", "conformal": "Calibrated worst case",
               "shrinkage": "Covariance shrinkage",
               "hrp": "Risk tree", "causal": "Causal links", "goals": "Goal planner", "reference": "Reference portfolio",
               "audit": "Overfitting audit"}


def secrets_to_environment(names=SOURCE_SECRETS) -> None:
    """Copy data-source secrets into the environment when Streamlit has not done it already."""
    for name in names:
        if os.environ.get(name, "").strip():
            continue
        try:
            value = st.secrets.get(name)
        except Exception:  # noqa: BLE001 - no secrets file: nothing to copy
            return
        if isinstance(value, str) and value.strip():
            os.environ[name] = value.strip()


def main() -> None:
    st.set_page_config(page_title="Efficient frontier", page_icon=":material/show_chart:", layout="wide")
    secrets_to_environment()
    pages = {
        "Analyse": [
            st.Page(page_path("frontier"), title="Frontier", icon=":material/show_chart:", default=True),
            st.Page(page_path("through_time"), title="Through time", icon=":material/timeline:"),
            st.Page(page_path("inputs"), title="Direct inputs", icon=":material/tune:"),
        ],
        "Methods": [
            st.Page(page_path(METHODS[k].page), title=MENU_TITLES[k], icon=METHODS[k].icon) for k in ORDER
        ],
        "Assets": [
            st.Page(page_path("add_assets"), title="Add assets", icon=":material/add_circle:"),
            st.Page(page_path("library"), title="Your assets", icon=":material/inventory_2:"),
            st.Page(page_path("currencies"), title="Exchange rates", icon=":material/currency_exchange:"),
        ],
        "Help": [
            st.Page(page_path("guide"), title="Guide", icon=":material/menu_book:"),
            st.Page(page_path("glossary"), title="Glossary", icon=":material/dictionary:"),
        ],
    }
    nav = st.navigation(pages, position="top")
    nav.run()
    st.divider()
    explain_on_hover()
    mode = "public mode: nothing you add is stored" if PUBLIC else "local mode"
    st.caption(f"efrontier v{__version__} · {mode} · [source code]({REPO_URL}) · "
               "for analysis and education, not investment advice")


if __name__ == "__main__":
    main()
