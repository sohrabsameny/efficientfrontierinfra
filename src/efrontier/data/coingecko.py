"""CoinGecko public API (crypto, including long-tail tokens).

Symbols are CoinGecko coin ids such as ``bitcoin`` or ``ethereum`` (not tickers). Without a key,
or with a free Demo key, CoinGecko serves at most the last 365 days of history; a Pro key
(``COINGECKO_PLAN=pro``) removes that limit. Keys are read from ``COINGECKO_API_KEY``.

Daily points are stamped at 00:00 UTC; the value for a date is the price at the start of that
UTC day.
"""

from __future__ import annotations

import os
from datetime import date

import pandas as pd

from ..errors import DataUnavailableError
from ..i18n import msg
from .base import DataSource, PriceSeries, require_data, utc_today
from .http import get_json, make_session

PUBLIC_BASE = "https://api.coingecko.com/api/v3"
PRO_BASE = "https://pro-api.coingecko.com/api/v3"
FREE_MAX_DAYS = 365


class CoinGeckoSource(DataSource):
    name = "coingecko"

    def __init__(self, api_key: str | None = None, plan: str | None = None, vs_currency: str = "usd"):
        self.api_key = api_key if api_key is not None else os.environ.get("COINGECKO_API_KEY")
        plan = (plan or os.environ.get("COINGECKO_PLAN") or ("demo" if self.api_key else "public")).lower()
        if plan not in ("public", "demo", "pro"):
            raise DataUnavailableError(msg("COINGECKO_PLAN must be public, demo or pro"))
        self.plan = plan
        self.vs_currency = vs_currency.lower()
        self.base = PRO_BASE if plan == "pro" else PUBLIC_BASE
        self.session = make_session()

    def _headers(self) -> dict:
        if not self.api_key:
            return {}
        return {"x-cg-pro-api-key" if self.plan == "pro" else "x-cg-demo-api-key": self.api_key}

    def fetch(self, symbol: str, start: date | None = None, end: date | None = None) -> PriceSeries:
        coin_id = symbol.strip().lower()
        today = utc_today()
        days = (today - start).days + 1 if start else FREE_MAX_DAYS
        truncated = False
        if self.plan != "pro" and days > FREE_MAX_DAYS:
            days, truncated = FREE_MAX_DAYS, True
        data = get_json(
            self.session,
            f"{self.base}/coins/{coin_id}/market_chart",
            params={"vs_currency": self.vs_currency, "days": max(days, 2), "interval": "daily"},
            headers=self._headers(),
            what=f"coingecko market_chart for '{coin_id}'",
        )
        points = data.get("prices") if isinstance(data, dict) else None
        if not points:
            raise DataUnavailableError(msg("coingecko returned no prices for '{symbol}'", symbol=coin_id))
        frame = pd.DataFrame(points, columns=["ts", "price"])
        stamps = pd.to_datetime(frame["ts"], unit="ms", utc=True).dt.tz_convert(None)
        frame["date"] = stamps.dt.normalize()
        daily = frame.groupby("date")["price"].first()  # the 00:00 UTC point of each day
        series = PriceSeries(
            daily,
            self.vs_currency.upper(),
            {"provider": "coingecko", "coin_id": coin_id, "plan": self.plan, "history_truncated_to_365_days": truncated},
        ).window(start, end)
        return require_data(series, self.name, coin_id)

    def search(self, query: str, limit: int = 8) -> list[dict]:
        data = get_json(
            self.session,
            f"{self.base}/search",
            params={"query": query},
            headers=self._headers(),
            what=f"coingecko search for '{query}'",
        )
        coins = data.get("coins", []) if isinstance(data, dict) else []
        return [
            {
                "symbol": c.get("id"),
                "ticker": (c.get("symbol") or "").upper(),
                "name": c.get("name"),
                "market_cap_rank": c.get("market_cap_rank"),
            }
            for c in coins[:limit]
            if c.get("id")
        ]
