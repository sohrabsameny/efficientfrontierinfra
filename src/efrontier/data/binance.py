"""Binance spot klines (crypto pairs such as ``BTCUSDT``), public endpoints, no key needed.

The public market-data mirror ``data-api.binance.vision`` is tried first because ``api.binance.com``
refuses some regions; both serve the same ``/api/v3`` market endpoints. Only completed daily
candles are kept; a date's value is the close of that UTC day. The quote asset (for example
USDT) is reported as the currency; stablecoins are treated as USD by the currency layer, with a
warning.
"""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone

import pandas as pd

from ..errors import DataUnavailableError
from ..i18n import msg
from .base import DataSource, PriceSeries, require_data
from .http import HTTPStatusError, get_json, make_session

BASES = ("https://data-api.binance.vision", "https://api.binance.com")
EARLIEST = date(2017, 7, 1)
DAY_MS = 86_400_000
QUOTES = ("USDT", "USDC", "FDUSD", "TUSD", "BUSD", "DAI", "BTC", "ETH", "BNB", "EUR", "GBP", "TRY", "BRL", "JPY")


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def split_pair(symbol: str) -> tuple[str, str | None]:
    for q in QUOTES:
        if symbol.endswith(q) and len(symbol) > len(q):
            return symbol[: -len(q)], q
    return symbol, None


class BinanceSource(DataSource):
    name = "binance"

    def __init__(self, base_url: str | None = None):
        self.bases = [base_url] if base_url else list(BASES)
        self.session = make_session()

    def _get(self, path: str, params: dict, what: str):
        last: Exception | None = None
        for base in self.bases:
            try:
                return get_json(self.session, base + path, params=params, what=what)
            except HTTPStatusError as exc:
                if exc.status in (400, 404):  # the request itself is wrong (for example an unknown pair)
                    raise
                last = exc
            except DataUnavailableError as exc:
                last = exc
        raise last if last else DataUnavailableError(what)

    def symbol_info(self, symbol: str) -> dict:
        data = self._get("/api/v3/exchangeInfo", {"symbol": symbol}, f"binance exchangeInfo for '{symbol}'")
        symbols = data.get("symbols") if isinstance(data, dict) else None
        if not symbols:
            raise DataUnavailableError(msg("binance does not list the pair '{symbol}'", symbol=symbol))
        return symbols[0]

    def fetch(self, symbol: str, start: date | None = None, end: date | None = None) -> PriceSeries:
        sym = symbol.upper().replace("/", "").replace("-", "").strip()
        info = self.symbol_info(sym)
        start_ms = _ms(max(start or EARLIEST, EARLIEST))
        end_ms = _ms((end or datetime.now(timezone.utc).date()) + timedelta(days=1)) - 1
        rows: list[list] = []
        cursor = start_ms
        for _ in range(100):  # 100 x 1000 days is far more than any pair's history
            batch = self._get(
                "/api/v3/klines",
                {"symbol": sym, "interval": "1d", "startTime": cursor, "endTime": end_ms, "limit": 1000},
                f"binance klines for '{sym}'",
            )
            if not batch:
                break
            rows.extend(batch)
            if len(batch) < 1000:
                break
            cursor = int(batch[-1][0]) + DAY_MS
            if cursor > end_ms:
                break
        now_ms = time.time() * 1000
        rows = [r for r in rows if float(r[6]) < now_ms]  # completed candles only
        if not rows:
            raise DataUnavailableError(msg("binance returned no completed daily candles for '{symbol}'", symbol=sym))
        index = pd.to_datetime([int(r[0]) for r in rows], unit="ms")
        closes = pd.Series([float(r[4]) for r in rows], index=index)
        meta = {
            "provider": "binance",
            "pair": sym,
            "base_asset": info.get("baseAsset"),
            "quote_asset": info.get("quoteAsset"),
            "status": info.get("status"),
        }
        series = PriceSeries(closes, info.get("quoteAsset"), meta)
        return require_data(series, self.name, sym)

    def search(self, query: str, limit: int = 8) -> list[dict]:
        q = query.upper().replace(" ", "").replace("/", "").replace("-", "")
        data = self._get("/api/v3/ticker/price", {}, "binance ticker list")
        if not isinstance(data, list):
            return []
        rank = {quote: i for i, quote in enumerate(QUOTES)}
        found = []
        for row in data:
            sym = row.get("symbol", "")
            base, quote = split_pair(sym)
            if quote is None or not (base == q or sym == q or base.startswith(q)):
                continue
            found.append(
                (
                    0 if base == q or sym == q else 1,
                    rank.get(quote, 99),
                    {"symbol": sym, "base": base, "quote": quote, "last_price": row.get("price")},
                )
            )
        found.sort(key=lambda t: (t[0], t[1], t[2]["symbol"]))
        return [f[2] for f in found[:limit]]
