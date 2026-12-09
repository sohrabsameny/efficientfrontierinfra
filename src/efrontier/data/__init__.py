"""Market-data sources, price cache and currency conversion."""

from __future__ import annotations

from pathlib import Path

from .base import DataSource, PriceSeries
from .binance import BinanceSource
from .cache import PriceCache
from .coingecko import CoinGeckoSource
from .csv_source import CSVSource
from .currency import CurrencyConverter, normalise_currency
from .manual import ManualSource, ManualStore, MemoryManualStore, parse_series, read_table
from .yahoo import YahooSource

PROVIDERS = ("yahoo", "coingecko", "binance", "csv", "manual")
#: Providers whose prices come from the internet (the rest are your own files or data).
MARKET_PROVIDERS = ("yahoo", "coingecko", "binance")


def default_sources(base_dir: str | Path | None = None) -> dict[str, DataSource]:
    """One instance of every built-in market-data and file source, keyed by provider name.

    The ``manual`` source is added by ``Workspace``, because it reads from the workspace's store.
    """
    return {
        "yahoo": YahooSource(),
        "coingecko": CoinGeckoSource(),
        "binance": BinanceSource(),
        "csv": CSVSource(base_dir),
    }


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
    "CurrencyConverter",
    "DataSource",
    "PriceCache",
    "PriceSeries",
    "YahooSource",
    "default_sources",
    "normalise_currency",
]
