"""Shared fixtures: synthetic market inputs and an offline data source."""

from __future__ import annotations

import json
import re
import zlib

import numpy as np
import pandas as pd
import pytest

from efrontier import MarketInputs
from efrontier.data.base import DataSource, PriceSeries
from efrontier.pipeline import Workspace

# Variables that would point a test at your real registry and price cache, your API keys or the app mode.
ISOLATED_ENV = ("EFRONTIER_HOME", "EFRONTIER_APP_MODE", "EFRONTIER_API_TOKEN", "EFRONTIER_LLM_API_KEY",
                "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "COINGECKO_API_KEY", "COINGECKO_PLAN", "FRED_API_KEY")


@pytest.fixture(autouse=True)
def _isolated_environment(tmp_path_factory, monkeypatch):
    """Run every test in a throwaway home with no keys and an empty shared catalogue.

    Running the tests inside your own project folder then never reads or writes its .efrontier
    registry, and never sends a request with a key from your shell. The shared catalogue that
    ships with the package grows over time, so tests start from an empty one and do not depend on
    its contents; test_catalogue.py checks the shipped file itself.
    """
    import efrontier.assets

    for name in ISOLATED_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EFRONTIER_HOME", str(tmp_path_factory.mktemp("efrontier-home")))
    monkeypatch.setattr(efrontier.assets, "CATALOGUE_FILE", tmp_path_factory.mktemp("catalogue") / "catalogue.json")


# symbol -> (annual drift, annual volatility, trades at weekends, quote currency, long name)
SYNTHETIC = {
    "SPY": (0.10, 0.17, False, "USD", "SPDR S&P 500 ETF Trust"),
    "AGG": (0.03, 0.06, False, "USD", "iShares Core US Aggregate Bond ETF"),
    "GLD": (0.06, 0.15, False, "USD", "SPDR Gold Shares"),
    "EEM": (0.07, 0.22, False, "USD", "iShares MSCI Emerging Markets ETF"),
    "BTC-USD": (0.45, 0.65, True, "USD", "Bitcoin USD"),
    "SAP.DE": (0.09, 0.25, False, "EUR", "SAP SE"),
    "EURUSD=X": (0.0, 0.07, False, "USD", "EUR/USD"),
    "TSLA": (0.20, 0.55, False, "USD", "Tesla, Inc."),
    "VWRL.L": (0.08, 0.15, False, "GBp", "Vanguard FTSE All-World UCITS ETF"),
    "GBPUSD=X": (0.0, 0.08, False, "USD", "GBP/USD"),
    "GC=F": (0.06, 0.15, False, "USD", "Gold Futures"),
}


def synthetic_prices(symbol: str, start="2018-01-01", end="2026-11-30") -> pd.Series:
    mu, vol, weekend, _, _ = SYNTHETIC[symbol]
    rng = np.random.default_rng(zlib.crc32(symbol.encode()))
    idx = pd.date_range(start, end, freq="D" if weekend else "B")
    ppy = 365 if weekend else 252
    r = (mu - 0.5 * vol**2) / ppy + vol / np.sqrt(ppy) * rng.standard_normal(len(idx))
    return pd.Series(100 * np.exp(np.cumsum(r)), idx)


class FakeYahoo(DataSource):
    """Offline stand-in for Yahoo: deterministic synthetic prices and a tiny search index."""

    name = "yahoo"

    def __init__(self):
        self.fetches: list[str] = []

    def fetch(self, symbol, start=None, end=None):
        self.fetches.append(symbol)
        if symbol not in SYNTHETIC:
            from efrontier.errors import DataUnavailableError

            raise DataUnavailableError(f"yahoo returned no prices for '{symbol}'")
        _, _, _, ccy, name = SYNTHETIC[symbol]
        return PriceSeries(synthetic_prices(symbol), ccy, {"provider": "yahoo", "longName": name}).window(start, end)

    def search(self, query, limit=8):
        q = query.lower()
        return [
            {"symbol": s, "name": v[4], "exchange": "TEST", "type": "EQUITY"}
            for s, v in SYNTHETIC.items()
            if q in s.lower() or q in v[4].lower()
        ][:limit]


@pytest.fixture
def fake_yahoo():
    return FakeYahoo()


@pytest.fixture
def workspace(tmp_path, fake_yahoo):
    return Workspace(tmp_path / "home", sources={"yahoo": fake_yahoo})


@pytest.fixture
def inputs6():
    rng = np.random.default_rng(1)
    n = 6
    a = rng.normal(size=(n, n))
    cov = a @ a.T / n * 0.04 + np.diag(rng.uniform(0.01, 0.05, n))
    mu = rng.uniform(0.02, 0.15, n)
    return MarketInputs(tuple(f"A{i}" for i in range(n)), mu, cov)


@pytest.fixture
def inputs3():
    return MarketInputs.from_vol_corr(
        ["Bonds", "Stocks", "Gold"],
        [0.03, 0.08, 0.05],
        [0.05, 0.18, 0.15],
        [[1.0, 0.1, 0.2], [0.1, 1.0, 0.05], [0.2, 0.05, 1.0]],
    )


# --------------------------------------------------------------------------- phrases of the web app

#: Elements with Streamlit's own tooltip. The others (buttons, tabs, expanders) are explained by the hover cards.
WITH_HELP = {"slider", "select_slider", "number_input", "text_input", "text_area", "selectbox", "multiselect", "radio",
             "checkbox", "toggle", "date_input", "file_uploader", "button_group", "metric", "title", "subheader"}


def _chart_phrases(spec: str):
    fig = json.loads(spec)
    layout = fig.get("layout", {})
    for trace in fig.get("data", []):
        if trace.get("showlegend") is not False and len(fig["data"]) > 1:
            yield trace.get("name")
    yield (layout.get("title") or {}).get("text")
    for name, part in layout.items():
        if name.startswith(("xaxis", "yaxis")) and part.get("visible", True):
            yield (part.get("title") or {}).get("text")


def unexplained(at, own: tuple[str, ...] = ()) -> list[str]:
    """What a rendered page shows without an explanation: phrases that the glossary does not know, and settings,
    figures and table columns whose tooltip has less than two paragraphs. ``own`` are names the test made up."""
    from efrontier.glossary import find, index

    pages = {"", *index()["pages"], *(page for _, _, page in index()["patterns"])}
    out = []

    def check(kind: str, phrase) -> None:
        text = re.sub(r"<[^>]+>|\*\*|:material/\w+:", " ", str(phrase or "")).strip()
        if re.search(r"[^\W\d_]", text) and text not in own and not any(find(text, p) for p in pages):
            out.append(f"{kind}: {text}")

    for node in at.main:
        proto, kind = getattr(node, "proto", None), getattr(node, "type", "")
        if proto is None:
            continue
        fields = {f.name for f in proto.DESCRIPTOR.fields} if hasattr(proto, "DESCRIPTOR") else set()
        label = proto.body if kind in ("title", "subheader") else proto.label if "label" in fields else ""
        check(kind, label)
        if kind in ("radio", "selectbox", "button_group"):
            for o in proto.options:
                check(f"option of {label}", getattr(o, "content", o))
        if kind in WITH_HELP and proto.help.count("\n\n") < 3:
            out.append(f"no tooltip on {kind}: {label}")
        if kind == "dataframe":
            columns = json.loads(proto.columns or "{}")
            shown = [str(c) for c in node.value.columns]
            for name in shown:
                cfg = columns.get(name, {})
                if cfg.get("hidden"):
                    continue
                check("column", cfg.get("label") or name)
                if (cfg.get("help") or "").count("\n\n") < 3:
                    out.append(f"no tooltip on column: {cfg.get('label') or name}")
        if kind == "plotly_chart":
            for phrase in _chart_phrases(proto.spec):
                check("chart", phrase)
    return sorted(set(out))
