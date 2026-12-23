"""Exchange rates and short-term interest rates of the base currencies.

**Exchange rates.** ``fx_history.csv`` ships with the package: the Federal Reserve's H.10 noon
buying rates in New York (FRED ``DEXUSEU``, ``DEXUSUK``, ``DEXJPUS`` and ``DEXCHUS``), daily since
1986 for the yen, the pound and the yuan and since January 1999 for the euro, which did not exist
before. They are official and free of the bad ticks in Yahoo's currency history (up to 15% in
December 2008). Days after the last shipped rate come from Yahoo. Every conversion goes through the
US dollar, so all rates agree with each other: CNY to JPY is CNY to USD times USD to JPY.

**Short-term rates.** ``cash_rates.csv`` holds what cash earns in each currency, in percent a year:

* USD: 3-month Treasury bill (``DTB3``), daily;
* GBP: SONIA, the overnight rate (``IUDSOIA``), daily;
* EUR: overnight interbank rate (``IRSTCI01EZM156N``), monthly, and from October 2019 the euro
  short-term rate (``ECBESTRVOLWGTTRMDMNRT``), daily;
* JPY: overnight call rate (``IRSTCI01JPM156N``), monthly;
* CNY: 3-month interbank rate (``IR3TIB01CNM156N``), monthly since June 1997.

``scripts/update_currency_data.py`` rebuilds both files from FRED.
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import pandas as pd

from ..errors import DataUnavailableError, EfrontierError
from ..i18n import N_, day, msg, reason
from .base import DataSource
from .cache import PriceCache

#: The base currencies the app offers, in menu order.
BASE_CURRENCIES = {"USD": N_("US dollar"), "CNY": N_("Chinese yuan"), "JPY": N_("Japanese yen"), "EUR": N_("Euro"),
                   "GBP": N_("British pound")}
FX_FILE = Path(__file__).with_name("fx_history.csv")
CASH_FILE = Path(__file__).with_name("cash_rates.csv")
#: Column of the shipped file, Yahoo symbol, and whether both quote units per dollar rather than dollars per unit.
_PAIRS = {"EUR": ("EURUSD", "EURUSD=X", False), "GBP": ("GBPUSD", "GBPUSD=X", False),
          "JPY": ("USDJPY", "JPY=X", True), "CNY": ("USDCNY", "CNY=X", True)}
#: Quote currencies that Yahoo lists as crypto pairs (BTC-USD).
CRYPTO = {"BTC", "ETH", "BNB", "SOL"}
#: Days a price may lie beyond the last known rate before the conversion is refused.
MAX_STALE_DAYS = 7
#: A shipped short-term rate older than this is refreshed from FRED.
CASH_STALE_DAYS = 75
#: currency -> (FRED series that continues the shipped history, description)
CASH_SERIES = {
    "GBP": ("IUDSOIA", msg("SONIA overnight rate (FRED IUDSOIA)")),
    "EUR": ("ECBESTRVOLWGTTRMDMNRT", msg("euro overnight rate (€STR; FRED)")),
    "JPY": ("IRSTCI01JPM156N", msg("yen overnight call rate (FRED IRSTCI01JPM156N)")),
    "CNY": ("IR3TIB01CNM156N", msg("3-month yuan interbank rate (FRED IR3TIB01CNM156N)")),
}


@lru_cache(maxsize=2)
def _read(path: str) -> pd.DataFrame:
    return pd.read_csv(path, index_col="date", parse_dates=["date"]).sort_index()


def shipped_usd_per(ccy: str) -> pd.Series:
    """US dollars per unit of EUR, GBP, JPY or CNY, from the shipped Federal Reserve rates."""
    column, _, inverse = _PAIRS[ccy]
    s = _read(str(FX_FILE))[column].dropna()
    return 1.0 / s if inverse else s


class FxRates:
    """US dollars per unit of any currency: shipped history first, then ``source`` (Yahoo)."""

    def __init__(self, source: DataSource | None = None, cache: PriceCache | None = None):
        self.source = source
        self.cache = cache
        self._live: dict[str, pd.Series] = {}
        self._failed: dict[str, str] = {}

    def _fetch(self, symbol: str, start: date | None) -> pd.Series:
        if symbol in self._failed:
            raise DataUnavailableError(self._failed[symbol])
        if symbol not in self._live:
            try:
                if self.source is None:
                    raise DataUnavailableError(msg("no source of current exchange rates"))
                series = (self.cache.get(self.source, symbol, start, None) if self.cache is not None
                          else self.source.fetch(symbol, start, None))
            except DataUnavailableError as exc:
                self._failed[symbol] = reason(exc)
                raise
            self._live[symbol] = series.prices
        return self._live[symbol]

    def usd_per(self, ccy: str, start: date | None = None, until: date | None = None) -> pd.Series:
        """Daily US dollars per unit of ``ccy``. ``until`` is the last date a rate is needed for (None: today)."""
        if ccy not in _PAIRS:
            return self._fetch(f"{ccy}-USD" if ccy in CRYPTO else f"{ccy}USD=X", start)
        shipped = shipped_usd_per(ccy)
        last = shipped.index[-1]
        need = pd.Timestamp(until or date.today())
        if need <= last:
            return shipped
        _, symbol, inverse = _PAIRS[ccy]
        try:
            live = self._fetch(symbol, last.date())
        except DataUnavailableError as exc:
            if (need - last).days > MAX_STALE_DAYS:
                raise DataUnavailableError(msg("the shipped {currency} rates end on {date} and newer ones are not "
                                               "available: {reason}", currency=ccy, date=day(last),
                                               reason=reason(exc))) from exc
            return shipped
        live = live[live.index > last]
        return pd.concat([shipped, 1.0 / live if inverse else live])

    def cross(self, ccy: str, base: str, start: date | None = None, until: date | None = None) -> pd.Series:
        """Units of ``base`` per unit of ``ccy``, through the US dollar."""
        if base == "USD":
            return self.usd_per(ccy, start, until)
        below = self.usd_per(base, start, until)
        if ccy == "USD":
            return 1.0 / below
        above = self.usd_per(ccy, start, until)
        index = above.index.union(below.index)
        both = pd.DataFrame({"a": above.reindex(index).ffill(limit=5), "b": below.reindex(index).ffill(limit=5)}).dropna()
        return both["a"] / both["b"]

    def table(self, base: str, years: float = 25, until: date | None = None) -> pd.DataFrame:
        """Units of ``base`` per unit of each other base currency, daily over the last ``years``."""
        frame = pd.DataFrame({c: self.cross(c, base, until=until) for c in BASE_CURRENCIES if c != base})
        frame = frame.ffill(limit=5).dropna(how="all")
        end = pd.Timestamp(until or date.today())
        frame = frame[(frame.index >= end - pd.DateOffset(days=round(years * 365.25))) & (frame.index <= end)]
        frame.index.name = "date"
        return frame

    def all_pairs(self, years: float = 25, until: date | None = None) -> pd.DataFrame:
        """Every conversion between the base currencies: a column ``CNYJPY`` holds yen per yuan."""
        return pd.concat([self.table(b, years, until).rename(columns=lambda c, b=b: f"{c}{b}")
                          for b in BASE_CURRENCIES], axis=1)


def latest_cash_rate(ccy: str) -> float:
    """The latest shipped short-term rate of a base currency, in percent a year."""
    return float(_read(str(CASH_FILE))[ccy].dropna().iloc[-1])


def cash_rates(workspace, base: str | None, start: date, end: date) -> tuple[pd.Series, str]:
    """Short-term rate of ``base`` (fractions a year) covering the window, and what it is.

    Raises ``EfrontierError`` when there is none; callers then use a fixed rate. Pricing in
    dollars, or in no single currency, uses the 3-month Treasury bill straight from FRED.
    """
    base = (base or "USD").upper()
    if base == "USD":
        rates = workspace.cache.get(workspace.source("fred"), "DTB3", start, end).prices
        return rates / 100.0, msg("3-month T-bill (FRED DTB3)")
    if base not in CASH_SERIES:
        raise DataUnavailableError(msg("there is no short-term {base} rate here", base=base))
    series_id, label = CASH_SERIES[base]
    rates = _read(str(CASH_FILE))[base].dropna()
    last = rates.index[-1]
    if (pd.Timestamp(end) - last).days > CASH_STALE_DAYS:
        try:
            newer = workspace.cache.get(workspace.source("fred"), series_id, last.date() - timedelta(days=5), end).prices
            rates = pd.concat([rates, newer[newer.index > last]])
        except EfrontierError:
            pass  # the last known rate carries forward
    before = rates[rates.index <= pd.Timestamp(start)]
    first = before.index[-1] if len(before) else rates.index[0]
    return rates[(rates.index >= first) & (rates.index <= pd.Timestamp(end))] / 100.0, label
