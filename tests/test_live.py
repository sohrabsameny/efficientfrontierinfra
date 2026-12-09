"""Live checks against the real market-data APIs. Run with: EFRONTIER_LIVE_TESTS=1 pytest -m live"""

import os
from datetime import date

import pytest

from efrontier.config import parse_config
from efrontier.data import BinanceSource, CoinGeckoSource, YahooSource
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
