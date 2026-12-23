"""Yahoo Finance via the ``yfinance`` package.

Covers equities, ETFs, indices (``^GSPC``), mutual funds, FX pairs (``EURUSD=X``), futures
(``GC=F``) and major crypto pairs (``BTC-USD``). Prices are adjusted for splits and dividends
(``auto_adjust=True``), so returns are total returns where Yahoo has dividend data. Indices such as
``^GSPC`` are price indices and exclude dividends.
"""

from __future__ import annotations

import contextlib
import logging
from datetime import date, timedelta

from ..errors import DataUnavailableError
from ..i18n import msg, reason
from .base import DataSource, PriceSeries, require_data

_META_KEYS = (
    "symbol",
    "currency",
    "exchangeName",
    "fullExchangeName",
    "instrumentType",
    "longName",
    "shortName",
    "timezone",
    "firstTradeDate",
    "regularMarketPrice",
)


@contextlib.contextmanager
def _quiet_yfinance():
    logger = logging.getLogger("yfinance")
    level = logger.level
    logger.setLevel(logging.CRITICAL)
    try:
        yield
    finally:
        logger.setLevel(level)


def _yf():
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover - hard dependency
        raise DataUnavailableError(msg("the yahoo source needs yfinance: pip install yfinance")) from exc
    return yf


def _history_kwargs(yf) -> dict:
    """Ask yfinance to raise errors instead of only logging them (API differs across versions)."""
    debug = getattr(getattr(yf, "config", None), "debug", None)
    if debug is not None and hasattr(debug, "hide_exceptions"):
        debug.hide_exceptions = False  # yfinance >= 1.x
        return {}
    return {"raise_errors": True}  # older yfinance


class YahooSource(DataSource):
    name = "yahoo"

    def fetch(self, symbol: str, start: date | None = None, end: date | None = None) -> PriceSeries:
        yf = _yf()
        ticker = yf.Ticker(symbol)
        kwargs = {"interval": "1d", "auto_adjust": True, "actions": False, **_history_kwargs(yf)}
        try:
            with _quiet_yfinance():
                if start is None and end is None:
                    df = ticker.history(period="max", **kwargs)
                else:
                    s = (start or date(1970, 1, 2)).isoformat()
                    e = (end + timedelta(days=1)).isoformat() if end else None
                    df = ticker.history(start=s, end=e, **kwargs)
        except Exception as exc:  # yfinance raises a variety of exception types
            raise DataUnavailableError(msg("yahoo: no data for '{symbol}' ({error}: {reason})", symbol=symbol,
                                           error=exc.__class__.__name__, reason=reason(exc))) from exc
        if df is None or df.empty or "Close" not in df:
            raise DataUnavailableError(msg("yahoo returned no prices for '{symbol}'", symbol=symbol))
        meta: dict = {}
        with contextlib.suppress(Exception):
            raw = ticker.history_metadata or {}
            meta = {k: raw[k] for k in _META_KEYS if k in raw}
        currency = meta.get("currency")
        series = PriceSeries(df["Close"], currency, {"provider": "yahoo", **meta})
        return require_data(series, self.name, symbol)

    def search(self, query: str, limit: int = 8) -> list[dict]:
        yf = _yf()
        try:
            with _quiet_yfinance():
                result = yf.Search(
                    query,
                    max_results=limit,
                    news_count=0,
                    lists_count=0,
                    recommended=0,
                    include_cb=False,
                    **_history_kwargs(yf),
                )
                quotes = list(result.quotes or [])
        except TypeError:  # older yfinance without some keyword arguments
            with _quiet_yfinance():
                quotes = list(yf.Search(query, max_results=limit, news_count=0).quotes or [])
        except Exception as exc:
            raise DataUnavailableError(msg("yahoo search failed for '{query}': {reason}", query=query,
                                           reason=reason(exc))) from exc
        out = []
        for q in quotes[:limit]:
            sym = q.get("symbol")
            if not sym:
                continue
            out.append(
                {
                    "symbol": sym,
                    "name": q.get("longname") or q.get("shortname"),
                    "exchange": q.get("exchDisp") or q.get("exchange"),
                    "type": q.get("quoteType"),
                    "type_display": q.get("typeDisp"),
                }
            )
        return out
