"""Market-data sources, synthetic series, price cache and currency conversion."""

from __future__ import annotations

from pathlib import Path

from .base import DataSource, PriceSeries
from .binance import BinanceSource
from .cache import PriceCache
from .coingecko import CoinGeckoSource
from .csv_source import CSVSource
from .currency import CurrencyConverter, normalise_currency
from .fx import BASE_CURRENCIES, FxRates
from .fred import FredSource
from .manual import ManualSource, ManualStore, MemoryManualStore, parse_series, read_table
from .synthetic import SyntheticSource
from .yahoo import YahooSource

PROVIDERS = ("yahoo", "coingecko", "binance", "fred", "synthetic", "csv", "manual")
#: Providers whose prices come from the internet (the rest are computed, or your own files or data).
MARKET_PROVIDERS = ("yahoo", "coingecko", "binance", "fred")


def default_sources(base_dir: str | Path | None = None) -> dict[str, DataSource]:
    """One instance of every built-in market-data and file source, keyed by provider name.

    The ``manual`` source is added by ``Workspace``, because it reads from the workspace's store;
    a ``Workspace`` also binds the ``synthetic`` source to its own sources and price cache.
    """
    sources: dict[str, DataSource] = {
        "yahoo": YahooSource(),
        "coingecko": CoinGeckoSource(),
        "binance": BinanceSource(),
        "fred": FredSource(),
        "csv": CSVSource(base_dir),
    }
    sources["synthetic"] = SyntheticSource(sources)
    return sources


__all__ = [
    "MARKET_PROVIDERS",
    "PROVIDERS",
    "ManualSource",
    "ManualStore",
    "MemoryManualStore",
    "parse_series",
    "read_table",
    "BinanceSource",
    "CSVSource",
    "CoinGeckoSource",
    "BASE_CURRENCIES",
    "CurrencyConverter",
    "FxRates",
    "DataSource",
    "FredSource",
    "PriceCache",
    "PriceSeries",
    "SyntheticSource",
    "YahooSource",
    "default_sources",
    "normalise_currency",
]
