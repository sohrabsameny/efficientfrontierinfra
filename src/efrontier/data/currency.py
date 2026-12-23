"""Conversion of price series into one base currency.

Returns computed in different currencies are not comparable, so every asset is converted to the
base currency before estimation: a price in euros times the dollars per euro is a price in dollars.
``efrontier.data.fx`` holds the exchange rates. Minor units (GBp, ZAc, ILA, and USX for US futures quoted in
cents, such as CBOT wheat) are scaled to major units first.
Stablecoin quotes (USDT, USDC and similar) are treated as USD, which is an approximation and is
reported as such.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from ..errors import DataUnavailableError
from ..i18n import day, msg, number, reason
from .base import DataSource
from .cache import PriceCache
from .fx import CRYPTO, FxRates

MINOR_UNITS = {
    "GBp": ("GBP", 0.01), "GBX": ("GBP", 0.01), "ZAc": ("ZAR", 0.01), "ZAC": ("ZAR", 0.01), "ILA": ("ILS", 0.01),
    "USX": ("USD", 0.01),  # Yahoo's code for US cents, e.g. KE=F and ZW=F wheat futures
}
STABLECOINS = {"USDT", "USDC", "FDUSD", "TUSD", "BUSD", "DAI", "USDP", "PYUSD"}
CRYPTO_QUOTES = CRYPTO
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
        return major, mult, msg("prices quoted in {code} were scaled to {currency}", code=code, currency=major)
    up = code.upper()
    if up in STABLECOINS:
        return "USD", 1.0, msg("{currency} prices were treated as USD", currency=up)
    return up, 1.0, None


def apply_fx(prices: pd.Series, fx: pd.Series) -> pd.Series:
    """Multiply prices by the FX rate in force on each date (rates forward-filled up to 5 days)."""
    fx = fx.sort_index()
    union = fx.index.union(prices.index)
    aligned = fx.reindex(union).ffill(limit=FFILL_DAYS).reindex(prices.index)
    out = (prices * aligned).dropna()
    return out


class CurrencyConverter:
    """Converts prices into ``base``. Rates go through the US dollar: see ``efrontier.data.fx``."""

    def __init__(self, base: str, fx_source: DataSource | None = None, cache: PriceCache | None = None):
        self.base = base.strip().upper()
        self.rates = FxRates(fx_source, cache)

    def rate(self, ccy: str, start: date | None, end: date | None) -> pd.Series:
        """Units of the base currency per unit of ``ccy``, up to ``end`` at least."""
        try:
            return self.rates.cross(ccy, self.base, start, end)
        except DataUnavailableError as exc:
            raise DataUnavailableError(msg("no exchange rate to convert {currency} into {base}: {reason}", currency=ccy,
                                           base=self.base, reason=reason(exc))) from exc

    def to_base(
        self, prices: pd.Series, currency: str | None, start: date | None = None, end: date | None = None
    ) -> tuple[pd.Series, str | None, list[str]]:
        """Return (converted prices, original ISO currency, notes)."""
        iso, mult, note = normalise_currency(currency)
        notes = [note] if note else []
        if iso is None:
            notes.append(msg("currency unknown; prices are assumed to be in {base}", base=self.base))
            return prices, None, notes
        scaled = prices * mult
        if iso == self.base or scaled.empty:
            return scaled, iso, notes
        if iso not in ISO_CODES and iso not in CRYPTO_QUOTES:
            notes.append(msg("'{currency}' is not a common ISO 4217 currency code; check the currency of this asset",
                             currency=iso))
        # rates are needed up to the last price, which can be long before the end of the window
        fx = self.rate(iso, start, scaled.index[-1].date())
        span = msg("{start} to {end}", start=day(fx.index[0]), end=day(fx.index[-1])) if len(fx) else msg("no dates")
        covered = scaled[scaled.index >= fx.index[0]] if len(fx) else scaled
        converted = apply_fx(covered, fx)
        coverage = len(converted) / max(len(covered), 1)
        if coverage < MIN_FX_COVERAGE or not len(converted):
            raise DataUnavailableError(
                msg("the {currency} to {base} exchange rate ({n} rates, {span}) covers only {coverage} of the "
                    "{dates} price dates; check that '{currency}' is the right currency, or set base_currency to "
                    "none to skip conversion", currency=iso, base=self.base, n=len(fx), span=span,
                    coverage=number(coverage, ".0%"), dates=len(covered))
            )
        if len(covered) < len(scaled):
            notes.append(msg("prices before {date}, the first {currency} to {base} rate, were left out",
                             date=day(fx.index[0]), currency=iso, base=self.base))
        notes.append(msg("converted from {currency} to {base} at the daily exchange rate", currency=iso,
                         base=self.base))
        return converted, iso, notes
