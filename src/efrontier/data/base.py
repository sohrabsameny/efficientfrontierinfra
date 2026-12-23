"""Market-data source interface.

A source returns daily closing prices as a ``PriceSeries``: a float ``pandas.Series`` indexed by
naive, normalised dates (one row per day, sorted, no duplicates), plus the quote currency and
provider metadata. New providers plug in by subclassing ``DataSource`` and registering an
instance under a short name (see ``efrontier.data.default_sources``).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

import pandas as pd

from ..errors import DataUnavailableError
from ..i18n import msg


@dataclass
class PriceSeries:
    prices: pd.Series
    currency: str | None
    meta: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.prices = normalise_prices(self.prices)

    @property
    def first_date(self) -> date | None:
        return None if self.prices.empty else self.prices.index[0].date()

    @property
    def last_date(self) -> date | None:
        return None if self.prices.empty else self.prices.index[-1].date()

    def window(self, start: date | None, end: date | None) -> PriceSeries:
        s = self.prices
        if start is not None:
            s = s[s.index >= pd.Timestamp(start)]
        if end is not None:
            s = s[s.index <= pd.Timestamp(end)]
        return PriceSeries(s, self.currency, dict(self.meta))

    def summary(self) -> dict:
        """Compact description, also used by the LLM agent to check that a symbol is the right one."""
        s = self.prices
        if s.empty:
            return {"observations": 0}
        rets = s.pct_change().dropna()
        recent = s.iloc[-5:]
        span_years = max((s.index[-1] - s.index[0]).days / 365.25, 1e-9)
        ppy = (len(s) - 1) / span_years if len(s) > 1 else float("nan")
        return {
            "first_date": s.index[0].date().isoformat(),
            "last_date": s.index[-1].date().isoformat(),
            "observations": int(len(s)),
            "currency": self.currency,
            "last_close": round(float(s.iloc[-1]), 6),
            "min_close": round(float(s.min()), 6),
            "max_close": round(float(s.max()), 6),
            "recent_closes": {d.date().isoformat(): round(float(v), 6) for d, v in recent.items()},
            "annualised_volatility_estimate": round(float(rets.std() * (ppy**0.5)), 4) if len(rets) > 2 else None,
            "observations_per_year": round(ppy, 1),
        }


def normalise_prices(prices: pd.Series) -> pd.Series:
    s = pd.Series(prices, dtype=float, copy=True)
    idx = pd.DatetimeIndex(s.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    s.index = idx.normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    s = s[s.notna() & (s > 0)]
    s.name = "close"
    s.index.name = "date"
    return s


class DataSource(ABC):
    """A provider of daily closing prices."""

    name: str = "base"
    #: Whether fetched data should be stored in the price cache.
    cacheable: bool = True

    @abstractmethod
    def fetch(self, symbol: str, start: date | None = None, end: date | None = None) -> PriceSeries:
        """Daily closes for ``symbol`` between ``start`` and ``end`` (inclusive, None = open)."""

    def search(self, query: str, limit: int = 8) -> list[dict]:
        """Candidate instruments for a free-text query. Sources without search return []."""
        return []

    def describe(self) -> str:
        return self.name


def require_data(series: PriceSeries, provider: str, symbol: str) -> PriceSeries:
    if series.prices.empty:
        raise DataUnavailableError(msg("{provider} returned no prices for '{symbol}'", provider=provider,
                                       symbol=symbol))
    return series


def utc_today() -> date:
    return datetime.now(timezone.utc).date()
