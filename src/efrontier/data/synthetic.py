"""Synthetic assets: a fixed yearly growth rate, on its own or on top of another asset's price.

Symbols (the word ``compound``, the rate in percent, the base date, then optionally the
underlying as ``provider:symbol``):

* ``compound:6%:2000-08-30``: a unit worth 1 (US dollar) on 30 August 2000 that grows 6% a year,
  compounded over calendar time: value = 1.06 ** (n / 365.25) on the day n days after the base
  date. It is quoted on business days (Monday to Friday).
* ``compound:12%:2000-08-30:yahoo:GC=F``: the price of another asset times the same factor, for
  example an account that pays 12% a year in gold: value = 1.12 ** (n / 365.25) x the gold price
  in US dollars on that day. On the base date one unit is worth one unit of the underlying (here
  one troy ounce of gold); it is quoted on the underlying's dates and in its currency.

The growth is exact and nothing is estimated: the only market data is the underlying's own
prices, fetched from its provider through the price cache. The series starts on the base date
(or the underlying's first price after it). The underlying must be public market data (Yahoo
Finance, CoinGecko, Binance or FRED); synthetic assets do not nest.

A unit with no underlying has (almost) no risk: its returns differ only by the number of calendar
days between quotes (three over a weekend). With weekly or monthly returns it is riskless, and the
frontier treats it as such.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Mapping

import numpy as np
import pandas as pd

from ..errors import DataUnavailableError, InputError
from .base import DataSource, PriceSeries, require_data, utc_today

NAME = "synthetic"
DAYS_PER_YEAR = 365.25
UNDERLYING_PROVIDERS = ("yahoo", "coingecko", "binance", "fred")
MIN_RATE, MAX_RATE = -50.0, 100.0  # percent a year
SYMBOL = re.compile(
    r"^compound:(?P<rate>[+-]?\d{1,3}(?:\.\d{1,6})?)%:(?P<base>\d{4}-\d{2}-\d{2})"
    r"(?::(?P<provider>[A-Za-z]+):(?P<symbol>[^\s:][^\s]{0,59}))?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Compound:
    """A parsed synthetic symbol: growth ``rate`` a year (0.12 for 12%) from ``base``, on an underlying or not."""

    rate: float
    base: date
    provider: str | None = None
    symbol: str | None = None

    @property
    def underlying(self) -> str | None:
        return f"{self.provider}:{self.symbol}" if self.provider else None

    def factor(self, index: pd.DatetimeIndex) -> np.ndarray:
        """(1 + rate) ** (calendar days since the base date / 365.25) on each date of ``index``."""
        days = (pd.DatetimeIndex(index) - pd.Timestamp(self.base)).days.to_numpy(dtype=float)
        return (1.0 + self.rate) ** (days / DAYS_PER_YEAR)

    def describe(self) -> str:
        rate = f"{100 * self.rate:g}%"
        if self.provider is None:
            return f"a unit worth 1 on {self.base.isoformat()} growing {rate} a year"
        return f"{self.underlying} times (1 + {rate}) ** (days since {self.base.isoformat()} / 365.25)"


def parse_symbol(symbol: str, today: date | None = None) -> Compound:
    """Read ``compound:<rate>%:<YYYY-MM-DD>[:<provider>:<symbol>]``; raise ``InputError`` otherwise."""
    m = SYMBOL.match((symbol or "").strip())
    if not m:
        raise InputError(f"'{symbol}' is not a synthetic symbol; write compound:<rate>%:<YYYY-MM-DD>, optionally "
                         "followed by :<provider>:<symbol>, for example compound:12%:2000-08-30:yahoo:GC=F")
    rate = float(m["rate"])
    if not MIN_RATE <= rate <= MAX_RATE:
        raise InputError(f"the growth rate must lie between {MIN_RATE:g}% and {MAX_RATE:g}% a year")
    try:
        base = date.fromisoformat(m["base"])
    except ValueError:
        raise InputError(f"'{m['base']}' is not a valid date") from None
    if base > (today or utc_today()):
        raise InputError(f"the base date {base.isoformat()} is in the future")
    provider = m["provider"].lower() if m["provider"] else None
    if provider is not None and provider not in UNDERLYING_PROVIDERS:
        raise InputError(f"the underlying of a synthetic asset must come from {', '.join(UNDERLYING_PROVIDERS)}, "
                         f"not '{provider}'")
    return Compound(rate / 100.0, base, provider, m["symbol"] if provider else None)


def format_symbol(rate_percent: float, base: date, underlying: str | None = None) -> str:
    """The synthetic symbol for a rate in percent, a base date and an optional ``provider:symbol``."""
    head = f"compound:{rate_percent:g}%:{base.isoformat()}"
    return f"{head}:{underlying}" if underlying else head


class SyntheticSource(DataSource):
    """Computes synthetic series; ``sources`` (and ``cache``, if given) supply the underlying's prices."""

    name = NAME
    cacheable = False  # cheap to compute again; the underlying is cached in its own right

    def __init__(self, sources: Mapping[str, DataSource], cache=None):
        self.sources = sources
        self.cache = cache

    def fetch(self, symbol: str, start: date | None = None, end: date | None = None) -> PriceSeries:
        spec = parse_symbol(symbol)
        first = max(start, spec.base) if start is not None else spec.base
        last = end or utc_today()
        if last < first:
            raise DataUnavailableError(f"synthetic: '{symbol}' starts on {spec.base.isoformat()}, after the window")
        meta = {"provider": NAME, "rate": spec.rate, "base_date": spec.base.isoformat(), "formula": spec.describe()}
        if spec.provider is None:
            index = pd.bdate_range(first, last)
            values = pd.Series(spec.factor(index), index)
            currency = "USD"
        else:
            source = self.sources.get(spec.provider)
            if source is None:
                raise InputError(f"the data source '{spec.provider}' for the synthetic asset '{symbol}' is not available here")
            if self.cache is not None and source.cacheable:
                under = self.cache.get(source, spec.symbol, first, last)
            else:
                under = source.fetch(spec.symbol, first, last)
            prices = under.prices[under.prices.index >= pd.Timestamp(spec.base)]
            values = pd.Series(prices.to_numpy(dtype=float) * spec.factor(prices.index), prices.index)
            currency = under.currency
            meta["underlying"] = spec.underlying
        return require_data(PriceSeries(values, currency, meta).window(start, end), NAME, symbol)
