"""Conversion of price series into one base currency, using FX rates from Yahoo Finance.

Returns computed in different currencies are not comparable, so every asset is converted to the
base currency before estimation. Yahoo quotes ``EURUSD=X`` as US dollars per euro, so a EUR price
times that rate is a USD price. Minor units (GBp, ZAc, ILA, and USX for US futures quoted in
cents, such as CBOT wheat) are scaled to major units first.
Stablecoin quotes (USDT, USDC and similar) are treated as USD, which is an approximation and is
reported as such.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from ..errors import DataUnavailableError
from .base import DataSource
from .cache import PriceCache

MINOR_UNITS = {
    "GBp": ("GBP", 0.01), "GBX": ("GBP", 0.01), "ZAc": ("ZAR", 0.01), "ZAC": ("ZAR", 0.01), "ILA": ("ILS", 0.01),
    "USX": ("USD", 0.01),  # Yahoo's code for US cents, e.g. KE=F and ZW=F wheat futures
}
STABLECOINS = {"USDT", "USDC", "FDUSD", "TUSD", "BUSD", "DAI", "USDP", "PYUSD"}
CRYPTO_QUOTES = {"BTC", "ETH", "BNB", "SOL"}
FFILL_DAYS = 5
#: Minimum share of an asset's price dates that the FX series must cover.
MIN_FX_COVERAGE = 0.8
#: ISO 4217 codes of currencies with liquid FX quotes; others are attempted but flagged.
ISO_CODES = {
    "USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD", "CNY", "CNH", "HKD", "SGD", "SEK", "NOK", "DKK",
    "PLN", "CZK", "HUF", "RON", "BGN", "TRY", "ILS", "ZAR", "MXN", "BRL", "ARS", "CLP", "COP", "PEN", "INR",
    "IDR", "MYR", "THB", "PHP", "KRW", "TWD", "VND", "PKR", "BDT", "LKR", "AED", "SAR", "QAR", "KWD", "BHD",
    "OMR", "JOD", "EGP", "MAD", "NGN", "KES", "GHS", "RUB", "UAH", "KZT", "ISK", "IRR", "IQD",
}


def normalise_currency(code: str | None) -> tuple[str | None, float, str | None]:
    """Return (ISO code, multiplier to reach it, note)."""
    if code is None or str(code).strip() == "":
        return None, 1.0, None
    code = str(code).strip()
    if code in MINOR_UNITS:
        major, mult = MINOR_UNITS[code]
        return major, mult, f"prices quoted in {code} were scaled to {major}"
    up = code.upper()
    if up in STABLECOINS:
        return "USD", 1.0, f"{up} prices were treated as USD"
    return up, 1.0, None


def fx_symbol(from_ccy: str, to_ccy: str) -> str:
    """Yahoo symbol quoting units of ``to_ccy`` per one ``from_ccy``."""
    if from_ccy in CRYPTO_QUOTES:
        return f"{from_ccy}-{to_ccy}"
    return f"{from_ccy}{to_ccy}=X"


def apply_fx(prices: pd.Series, fx: pd.Series) -> pd.Series:
    """Multiply prices by the FX rate in force on each date (rates forward-filled up to 5 days)."""
    fx = fx.sort_index()
    union = fx.index.union(prices.index)
    aligned = fx.reindex(union).ffill(limit=FFILL_DAYS).reindex(prices.index)
    out = (prices * aligned).dropna()
    return out


class CurrencyConverter:
    def __init__(self, base: str, fx_source: DataSource, cache: PriceCache | None = None):
        self.base = base.upper()
        self.fx_source = fx_source
        self.cache = cache
        self._fx: dict[str, pd.Series] = {}

    def rate(self, ccy: str, start: date | None, end: date | None) -> pd.Series:
        key = ccy
        if key not in self._fx:
            symbol = fx_symbol(ccy, self.base)
            try:
                series = (
                    self.cache.get(self.fx_source, symbol, start, end)
                    if self.cache is not None
                    else self.fx_source.fetch(symbol, start, end)
                )
            except DataUnavailableError as exc:
                raise DataUnavailableError(f"no FX rate {symbol} to convert {ccy} into {self.base}: {exc}") from exc
            self._fx[key] = series.prices
        return self._fx[key]

    def to_base(
        self, prices: pd.Series, currency: str | None, start: date | None = None, end: date | None = None
    ) -> tuple[pd.Series, str | None, list[str]]:
        """Return (converted prices, original ISO currency, notes)."""
        iso, mult, note = normalise_currency(currency)
        notes = [note] if note else []
        if iso is None:
            notes.append(f"currency unknown; prices are assumed to be in {self.base}")
            return prices, None, notes
        scaled = prices * mult
        if iso == self.base:
            return scaled, iso, notes
        if iso not in ISO_CODES and iso not in CRYPTO_QUOTES:
            notes.append(f"'{iso}' is not a common ISO 4217 currency code; check the currency of this asset")
        fx = self.rate(iso, start, end)
        converted = apply_fx(scaled, fx)
        coverage = len(converted) / max(len(scaled), 1)
        if coverage < MIN_FX_COVERAGE:
            span = f"{fx.index[0].date()} to {fx.index[-1].date()}" if len(fx) else "no dates"
            raise DataUnavailableError(
                f"the FX series {fx_symbol(iso, self.base)} ({len(fx)} rates, {span}) covers only "
                f"{coverage:.0%} of the {len(scaled)} price dates; check that '{iso}' is the right currency, "
                "or set base_currency to none to skip conversion"
            )
        notes.append(f"converted from {iso} to {self.base} with {fx_symbol(iso, self.base)}")
        return converted, iso, notes
