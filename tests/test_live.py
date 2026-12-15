"""Live checks against the real market-data APIs. Run with: EFRONTIER_LIVE_TESTS=1 pytest -m live"""

import os
from datetime import date
from pathlib import Path

import pytest

from efrontier.config import parse_config
from efrontier.data import BinanceSource, CoinGeckoSource, FredSource, YahooSource
from efrontier.pipeline import Workspace, run

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("EFRONTIER_LIVE_TESTS") != "1", reason="set EFRONTIER_LIVE_TESTS=1"),
]


def test_yahoo_history_and_search():
    s = YahooSource().fetch("SPY", date(2024, 1, 1), date(2024, 12, 31))
    assert s.currency == "USD" and 240 <= len(s.prices) <= 260
    assert any(c["symbol"] == "AAPL" for c in YahooSource().search("Apple"))


def test_coingecko_history_and_search():
    s = CoinGeckoSource().fetch("bitcoin")
    assert s.currency == "USD" and len(s.prices) >= 300
    assert CoinGeckoSource().search("ethereum")[0]["symbol"] == "ethereum"


def test_binance_history_and_search():
    s = BinanceSource().fetch("BTCUSDT", date(2020, 1, 1), date(2020, 12, 31))
    assert s.currency == "USDT" and len(s.prices) == 366
    assert BinanceSource().search("ETH")[0]["symbol"].startswith("ETH")


def test_fred_history():
    """The keyless download (the tests run with no key), which can hang from cloud servers."""
    brent = FredSource().fetch("DCOILBRENTEU", date(2024, 1, 1), date(2024, 12, 31))
    assert brent.currency is None and 240 <= len(brent.prices) <= 260 and 60 < brent.prices.median() < 100
    homes = FredSource().fetch("CSUSHPINSA", date(2020, 1, 1), date(2024, 12, 31))
    assert len(homes.prices) == 60


def test_fred_api_answers_and_refuses_an_unregistered_key():
    """The official API is reachable and its refusal is reported without the key."""
    from efrontier.errors import DataUnavailableError

    key = "0123456789abcdef0123456789abcdef"  # well formed, registered to nobody
    with pytest.raises(DataUnavailableError, match="FRED refused the key in FRED_API_KEY") as refused:
        FredSource(api_key=key).fetch("DCOILBRENTEU", date(2024, 1, 1), date(2024, 1, 31))
    assert key not in str(refused.value)


def test_live_catalogue_additions(tmp_path, monkeypatch):
    """The shared catalogue's metals, oil, real estate, Treasuries and synthetic funds in one run."""
    import efrontier.assets

    shipped = Path(__file__).resolve().parents[1] / "src" / "efrontier" / "catalogue.json"
    monkeypatch.setattr(efrontier.assets, "CATALOGUE_FILE", shipped)  # the tests start from an empty catalogue
    cfg = parse_config({
        "name": "live_additions",
        "assets": ["XAU", "XAG", "BRENT", "IYR", "BIL", "EDV", "GOLD12", "USD6"],
        "risk_free_rate": 0.04,
        "period": {"lookback_years": 3},
        "estimation": {"frequency": "weekly", "covariance": "ledoit_wolf"},
        "frontier": {"points": 30},
        "plot": {"png": False, "html": False},
    })
    res = run(cfg, workspace=Workspace(tmp_path / "home"), out_dir=tmp_path / "out")
    i = res.inputs.assets.index
    assert res.estimation.diagnostics["observations"] > 100
    assert res.inputs.riskless[i("USD6")] and res.frontier.gmv.weights[i("USD6")] > 0.99
    assert abs((res.inputs.mu[i("GOLD12")] - res.inputs.mu[i("XAU")]) - 0.1133) < 0.01  # ln(1.12), weekly


def test_live_frontier(tmp_path):
    cfg = parse_config({
        "name": "live",
        "assets": ["SPY", "AGG", "GLD", "binance:BTCUSDT"],
        "risk_free_rate": 0.04,
        "period": {"lookback_years": 3},
        "estimation": {"frequency": "weekly", "covariance": "ledoit_wolf"},
        "frontier": {"points": 40},
    })
    res = run(cfg, workspace=Workspace(tmp_path / "home"), out_dir=tmp_path / "out")
    assert res.estimation.diagnostics["observations"] > 100
    assert res.frontier.tangency is not None or any("risk-free" in w for w in res.warnings)


def test_live_usd6_family(tmp_path, monkeypatch):
    """USD6, the marked-to-market notes (FRED DGS2) and JAAA side by side."""
    import efrontier.assets

    shipped = Path(__file__).resolve().parents[1] / "src" / "efrontier" / "catalogue.json"
    monkeypatch.setattr(efrontier.assets, "CATALOGUE_FILE", shipped)
    cfg = parse_config({
        "name": "live_usd6",
        "assets": ["USD6", "USD6MTM", "JAAA", "BIL", "SHY"],
        "risk_free_rate": 0.04,
        "period": {"lookback_years": 5},
        "estimation": {"frequency": "weekly", "covariance": "ledoit_wolf"},
        "frontier": {"points": 30},
        "plot": {"png": False, "html": False},
    })
    res = run(cfg, workspace=Workspace(tmp_path / "home"), out_dir=tmp_path / "out")
    i = res.inputs.assets.index
    vol = dict(zip(res.inputs.assets, res.inputs.vol))
    assert res.inputs.riskless[i("USD6")] and not res.inputs.riskless[i("USD6MTM")]
    assert 0.003 < vol["USD6MTM"] < 0.03 and 0.001 < vol["JAAA"] < 0.05
    categories = {a["key"]: a["category"] for a in res.report()["assets"]}
    assert set(categories.values()) == {"bonds"}
