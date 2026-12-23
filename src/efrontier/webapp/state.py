"""Workspace, mode and small helpers shared by the pages of the web app.

The mode comes from the ``EFRONTIER_APP_MODE`` environment variable:

* ``public`` (the default, for a shared host such as Streamlit Community Cloud): every browser
  session gets its own asset registry and imported data in memory, so nothing a visitor adds
  reaches the disk or another visitor; the ``csv`` source (which reads files on the server) is
  off; an LLM key is used only when the visitor pastes one, and keys in the server environment
  are never used. Public market data is cached on disk, shared by sessions.
* ``local`` (set by ``efrontier web``): the registry and your data persist in ``EFRONTIER_HOME``
  and an LLM key may also come from the environment.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Callable, Mapping

import streamlit as st

from efrontier import dsr
from efrontier.config import parse_config
from efrontier.data import BASE_CURRENCIES
from efrontier.data.base import DataSource
from efrontier.data.fx import latest_cash_rate
from efrontier.glossary import tip
from efrontier.i18n import number, tr
from efrontier.llm.providers import LLMProvider, make_provider
from efrontier.pipeline import RunResult, Workspace, run

MODE = os.environ.get("EFRONTIER_APP_MODE", "public").strip().lower()
PUBLIC = MODE != "local"
PAGES_DIR = Path(__file__).resolve().parent / "app_pages"
DEFAULT_ASSETS = ("SPY", "AGG", "GLD", "BTC")
ASSET_CLASSES = ["equity", "etf", "index", "fund", "bond", "commodity", "fx", "crypto", "real_estate", "other"]

# Tests replace this with offline sources; None means the real market-data sources.
SOURCE_FACTORY: Callable[[], Mapping[str, DataSource]] | None = None


def page_path(name: str) -> str:
    """Absolute path of a page file; st.navigation and st.page_link must use the same string."""
    return str(PAGES_DIR / f"{name}.py")


@st.cache_resource(show_spinner=False)
def _local_workspace() -> Workspace:
    return Workspace(sources=dict(SOURCE_FACTORY()) if SOURCE_FACTORY else None)


def workspace() -> Workspace:
    if not PUBLIC:
        return _local_workspace()
    ws = st.session_state.get("_workspace")
    if ws is None:
        sources = dict(SOURCE_FACTORY()) if SOURCE_FACTORY else None
        ws = Workspace.ephemeral(Path(tempfile.gettempdir()) / "efrontier-cache", sources=sources)
        st.session_state["_workspace"] = ws
    return ws


def llm_provider() -> LLMProvider | None:
    """The LLM chosen on the Add assets page, or None when no key is available.

    In public mode only a key pasted in this session counts. Raises LLMError for a key whose
    provider cannot be told from its prefix.
    """
    key = (st.session_state.get("llm_key") or "").strip()
    if PUBLIC and not key:
        return None
    provider = st.session_state.get("llm_provider") or "auto"
    model = (st.session_state.get("llm_model") or "").strip() or None
    return make_provider(provider, key or None, model, required=False)


def compute(raw: dict) -> RunResult:
    """Validate a configuration dictionary and run it without writing files."""
    return run(parse_config(raw), workspace=workspace(), write_outputs=False, use_env_llm_key=not PUBLIC)


def chosen_currency() -> str:
    """The base currency chosen on any page. Kept under a key of its own: a widget's value is not readable on
    another page until its widget is drawn there."""
    return st.session_state.get("_base_currency", "USD")


def _currency_changed() -> None:
    """Remember the choice, and let the fixed risk-free rates follow it where they are next shown."""
    base = st.session_state["set_ccy"]
    st.session_state["_base_currency"] = base
    st.session_state["_rates_to_set"] = {k: round(latest_cash_rate(base), 2) for k in ("set_rf", "roll_rf")}


def follow_currency(rate_key: str) -> None:
    """Call before drawing the risk-free rate input ``rate_key``: applies a change of base currency to it."""
    pending = st.session_state.get("_rates_to_set", {})
    if rate_key in pending:
        st.session_state[rate_key] = pending.pop(rate_key)


def currency_picker() -> str:
    """The base currency, shared by every page like the choice of assets. Outside the forms, so that the
    risk-free rate can follow it."""
    st.session_state["set_ccy"] = chosen_currency()
    return st.selectbox(
        tr("Base currency"), list(BASE_CURRENCIES), key="set_ccy", persist_state="session", width=260,
        format_func=lambda c: f"{c} · {tr(BASE_CURRENCIES[c])}", on_change=_currency_changed,
        help=tip("base_currency", tr("Every price is converted to this currency at the exchange rate of its day, so "
                                     "returns and risk are those of an investor who counts in it. Changing it also "
                                     "sets the fixed risk-free rate to that currency's latest short-term rate. The "
                                     "rates are on the Exchange rates page.")))


def queue_asset(key: str) -> None:
    """Select an asset on the Frontier page the next time it is shown."""
    queued = st.session_state.setdefault("_queued_assets", [])
    if key not in queued:
        queued.append(key)


def take_queued_assets() -> list[str]:
    return st.session_state.pop("_queued_assets", [])


def privacy_note() -> str:
    if PUBLIC:
        return tr("Assets and data you add live only in this browser session, in memory on the server; nothing is "
                  "saved, and reloading the page or closing the tab clears them. Export them on the Your assets page "
                  "to keep them.")
    return tr("Local mode: your registry, data and price cache are kept in {folder}.", folder=str(workspace().home))


def dark_mode() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:  # noqa: BLE001 - older runtimes or no context
        return False


def pct(value: float | None, digits: int = 2) -> str:
    return tr("n/a") if value is None else tr(number(value, f".{digits}%"))


def num(value: float | None, digits: int = 2) -> str:
    return tr("n/a") if value is None else tr(number(value, f".{digits}f"))


def probability(value: float | None) -> str:
    return tr(dsr.probability(value))
