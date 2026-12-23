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
from efrontier.i18n import N_, msg, tr
from efrontier.methods import METHODS, ORDER
from efrontier.webapp.languages import choose_language, dress_page, language_switch
from efrontier.webapp.learn import explain_on_hover
from efrontier.webapp.state import PUBLIC, page_path

#: Root-level secrets that the data sources read from the environment (never an LLM key).
SOURCE_SECRETS = ("FRED_API_KEY", "COINGECKO_API_KEY", "COINGECKO_PLAN")
#: Short menu titles of the method pages.
MENU_TITLES = {"regimes": N_("Regimes"), "taxloss": N_("Tax harvesting"), "costs": N_("Trading costs"),
               "dfl": N_("Learned forecasts"), "diversity": N_("Diversity"), "signatures": N_("Signatures"),
               "entropy": N_("Views and tail risk"), "conformal": N_("Calibrated worst case"),
               "shrinkage": N_("Covariance shrinkage"), "hrp": N_("Risk tree"), "causal": N_("Causal links"),
               "goals": N_("Goal planner"), "reference": N_("Reference portfolio"), "audit": N_("Overfitting audit")}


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
    choose_language()
    st.set_page_config(page_title=tr("Efficient frontier"), page_icon=":material/show_chart:", layout="wide")
    secrets_to_environment()
    dress_page()
    language_switch()
    pages = {
        tr("Analyse"): [
            st.Page(page_path("frontier"), title=tr("Frontier"), icon=":material/show_chart:", default=True),
            st.Page(page_path("through_time"), title=tr("Through time"), icon=":material/timeline:"),
            st.Page(page_path("inputs"), title=tr("Direct inputs"), icon=":material/tune:"),
        ],
        tr("Methods"): [
            st.Page(page_path(METHODS[k].page), title=tr(MENU_TITLES[k]), icon=METHODS[k].icon) for k in ORDER
        ],
        tr("Assets"): [
            st.Page(page_path("add_assets"), title=tr("Add assets"), icon=":material/add_circle:"),
            st.Page(page_path("library"), title=tr("Your assets"), icon=":material/inventory_2:"),
            st.Page(page_path("currencies"), title=tr("Exchange rates"), icon=":material/currency_exchange:"),
        ],
        tr("Help"): [
            st.Page(page_path("guide"), title=tr("Guide"), icon=":material/menu_book:"),
            st.Page(page_path("glossary"), title=tr("Glossary"), icon=":material/dictionary:"),
        ],
    }
    nav = st.navigation(pages, position="top")
    nav.run()
    st.divider()
    explain_on_hover()
    mode = msg("public mode: nothing you add is stored") if PUBLIC else msg("local mode")
    st.caption(tr("efrontier v{version} · {mode} · [source code]({url}) · for analysis and education, not investment "
                  "advice", version=__version__, mode=mode, url=REPO_URL))


if __name__ == "__main__":
    main()
