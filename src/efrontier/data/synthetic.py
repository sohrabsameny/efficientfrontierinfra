"""Synthetic assets: a fixed yearly growth rate, on its own, on top of another asset's price, or
as a note valued against Treasury yields.

``compound`` symbols (the rate in percent, the base date, then optionally the underlying as
``provider:symbol``):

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

``note`` symbols (the rate in percent, the maturity in years, the base date) give the same promise
the interest-rate risk it would carry as a real fixed-rate note:

* ``note:6%:2y:2000-08-30``: 1 US dollar on 30 August 2000 buys a 2-year note that pays 6% a year,
  accrued to maturity. At maturity the money buys the next such note, and so on. Between
  maturities each note is valued at the market rate: 6% plus the change in the 2-year Treasury
  yield since the note was bought. With ``M`` the maturity, ``k`` complete notes behind and ``tau``
  the years left on the current one, the value is
  ``1.06 ** (M * k) * 1.06 ** M / (1.06 + y - y_bought) ** tau``.

At every maturity the value is back on the 6% path, so over the long run it grows 6% a year; in
between it falls when Treasury yields rise and gains when they fall, less and less as maturity
nears. The yields are the constant-maturity Treasury series from FRED (``DGS1``, ``DGS2``,
``DGS3``, ``DGS5``, ``DGS7`` or ``DGS10``, matching the maturity), used for the whole remaining
life of each note. The model leaves out default and liquidity risk: a real issuer paying more than
Treasuries carries some.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Mapping

import numpy as np
import pandas as pd

from ..errors import DataUnavailableError, InputError
from ..i18n import day, listing, msg, number
from .base import DataSource, PriceSeries, require_data, utc_today

NAME = "synthetic"
DAYS_PER_YEAR = 365.25
#: Treasury constant-maturity yields on FRED, by maturity in years.
TREASURY = {1: "DGS1", 2: "DGS2", 3: "DGS3", 5: "DGS5", 7: "DGS7", 10: "DGS10"}
UNDERLYING_PROVIDERS = ("yahoo", "coingecko", "binance", "fred")
MIN_RATE, MAX_RATE = -50.0, 100.0  # percent a year
SYMBOL = re.compile(
    r"^compound:(?P<rate>[+-]?\d{1,3}(?:\.\d{1,6})?)%:(?P<base>\d{4}-\d{2}-\d{2})"
    r"(?::(?P<provider>[A-Za-z]+):(?P<symbol>[^\s:][^\s]{0,59}))?$",
    re.IGNORECASE,
)
NOTE = re.compile(
    r"^note:(?P<rate>[+-]?\d{1,3}(?:\.\d{1,6})?)%:(?P<years>\d{1,2})y:(?P<base>\d{4}-\d{2}-\d{2})$",
    re.IGNORECASE,
)
#: Either form of synthetic symbol (the same patterns, without their named groups).
SYMBOLS = re.compile("|".join(f"(?:{re.sub(r'[(][?]P<[a-z]+>', '(?:', p.pattern)})" for p in (SYMBOL, NOTE)),
                     re.IGNORECASE)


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


@dataclass(frozen=True)
class Note:
    """A parsed ``note`` symbol: notes paying ``rate`` a year for ``years`` years, bought on ``base`` and rolled."""

    rate: float
    years: int
    base: date

    provider = "fred"

    @property
    def symbol(self) -> str:
        return TREASURY[self.years]

    @property
    def underlying(self) -> str:
        return f"fred:{self.symbol}"

    def describe(self) -> str:
        return (f"{self.years}-year notes paying {100 * self.rate:g}% a year from {self.base.isoformat()}, valued "
                f"against the {self.years}-year Treasury yield (FRED {self.symbol})")

    def values(self, yields: pd.Series, last: date) -> pd.Series:
        """Value of 1 invested on the base date, on each business day up to ``last`` and the last yield.

        ``yields`` are FRED's percent figures; a missing day takes the latest yield before it.
        """
        y = (pd.Series(yields, dtype=float).dropna().sort_index() / 100.0)
        start = pd.Timestamp(self.base)
        if y.empty or y.index[0] > start:
            first = day(y.index[0]) if not y.empty else msg("never")
            raise DataUnavailableError(msg("synthetic: the {years}-year Treasury yield ({symbol}) starts on {first}, "
                                           "after the base date {date}", years=self.years, symbol=self.symbol,
                                           first=first, date=day(self.base)))
        end = min(pd.Timestamp(last), y.index[-1])
        if end < start:
            raise DataUnavailableError(msg("synthetic: no Treasury yields after the base date {date}",
                                           date=day(self.base)))
        days = pd.bdate_range(start, end)
        daily = y.reindex(y.index.union(pd.date_range(start, end))).ffill()  # the latest yield on each date
        starts = [start]
        while starts[-1] <= end:
            starts.append(start + pd.DateOffset(years=self.years * len(starts)))
        starts_idx = pd.DatetimeIndex(starts)
        k = starts_idx.searchsorted(days, side="right") - 1          # the note held on each day
        begin, finish = starts_idx[k], starts_idx[k + 1]
        tau = self.years * (finish - days).days.to_numpy(float) / (finish - begin).days.to_numpy(float)
        bought = daily.reindex(begin).to_numpy()                       # yield when the note was bought
        moved = daily.reindex(days).to_numpy() - bought
        c = self.rate
        value = (1 + c) ** (self.years * k) * (1 + c) ** self.years / (1 + c + moved) ** tau
        return pd.Series(value, index=days)


def parse_symbol(symbol: str, today: date | None = None) -> Compound | Note:
    """Read ``compound:<rate>%:<YYYY-MM-DD>[:<provider>:<symbol>]`` or ``note:<rate>%:<years>y:<YYYY-MM-DD>``.

    Raise ``InputError`` otherwise.
    """
    text = (symbol or "").strip()
    note = NOTE.match(text)
    m = note or SYMBOL.match(text)
    if not m:
        raise InputError(msg("'{symbol}' is not a synthetic symbol; write compound:<rate>%:<YYYY-MM-DD>, optionally "
                             "followed by :<provider>:<symbol> (for example compound:12%:2000-08-30:yahoo:GC=F), or "
                             "note:<rate>%:<years>y:<YYYY-MM-DD> (for example note:6%:2y:2000-08-30)", symbol=symbol))
    rate = float(m["rate"])
    if not MIN_RATE <= rate <= MAX_RATE:
        raise InputError(msg("the growth rate must lie between {low}% and {high}% a year", low=number(MIN_RATE, "g"),
                             high=number(MAX_RATE, "g")))
    try:
        base = date.fromisoformat(m["base"])
    except ValueError:
        raise InputError(msg("'{base}' is not a valid date", base=m['base'])) from None
    if base > (today or utc_today()):
        raise InputError(msg("the base date {date} is in the future", date=day(base)))
    if note:
        years = int(note["years"])
        if years not in TREASURY:
            raise InputError(msg("a note's maturity must be one of {choices} (the Treasury maturities on FRED), not "
                                 "{years}y", choices=listing(f'{y}y' for y in TREASURY), years=years))
        if rate < 0:
            raise InputError(msg("a note's rate must be zero or more"))
        return Note(rate / 100.0, years, base)
    provider = m["provider"].lower() if m["provider"] else None
    if provider is not None and provider not in UNDERLYING_PROVIDERS:
        raise InputError(msg("the underlying of a synthetic asset must come from {names}, not '{provider}'",
                             names=listing(UNDERLYING_PROVIDERS), provider=provider))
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
            raise DataUnavailableError(msg("synthetic: '{symbol}' starts on {date}, after the window", symbol=symbol,
                                           date=day(spec.base)))
        meta = {"provider": NAME, "rate": spec.rate, "base_date": spec.base.isoformat(), "formula": spec.describe()}
        if isinstance(spec, Note):
            source = self.sources.get("fred")
            if source is None:
                raise InputError(msg("the data source 'fred' for the synthetic asset '{symbol}' is not available here",
                                     symbol=symbol))
            # The whole history from the base date: each note's purchase yield must be known.
            if self.cache is not None and source.cacheable:
                yields = self.cache.get(source, spec.symbol, spec.base - timedelta(days=10), last)
            else:
                yields = source.fetch(spec.symbol, spec.base - timedelta(days=10), last)
            values = spec.values(yields.prices, last)
            meta.update({"underlying": spec.underlying, "maturity_years": spec.years})
            return require_data(PriceSeries(values, "USD", meta).window(start, end), NAME, symbol)
        if spec.provider is None:
            index = pd.bdate_range(first, last)
            values = pd.Series(spec.factor(index), index)
            currency = "USD"
        else:
            source = self.sources.get(spec.provider)
            if source is None:
                raise InputError(msg("the data source '{provider}' for the synthetic asset '{symbol}' is not "
                                     "available here", provider=spec.provider, symbol=symbol))
            if self.cache is not None and source.cacheable:
                under = self.cache.get(source, spec.symbol, first, last)
            else:
                under = source.fetch(spec.symbol, first, last)
            prices = under.prices[under.prices.index >= pd.Timestamp(spec.base)]
            values = pd.Series(prices.to_numpy(dtype=float) * spec.factor(prices.index), prices.index)
            currency = under.currency
            meta["underlying"] = spec.underlying
        return require_data(PriceSeries(values, currency, meta).window(start, end), NAME, symbol)
