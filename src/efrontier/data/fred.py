"""FRED, the database of the Federal Reserve Bank of St. Louis: official series, no key needed.

Series are read from FRED's public CSV download (``fredgraph.csv``), one value per observation
date, with gaps (holidays, missing reports) left out. Examples:

* ``DCOILBRENTEU``: Brent crude oil, Europe spot price FOB, in US dollars per barrel, from the
  US Energy Information Administration; daily since May 1987, about a week behind;
* ``CSUSHPINSA``: S&P CoreLogic Case-Shiller US National Home Price Index, not seasonally
  adjusted (January 2000 = 100); monthly since 1987, about three months behind.

FRED reports no currency, so the asset's registry entry gives it. A frontier needs price or index
levels: a series of rates or percentages (a yield, an inflation rate) is not a price and would
give meaningless returns. There is no search without an API key; find a series id on
fred.stlouisfed.org.
"""

from __future__ import annotations

import io
import re
from datetime import date

import pandas as pd
import requests

from ..errors import DataUnavailableError, InputError
from .base import DataSource, PriceSeries, require_data
from .http import DEFAULT_TIMEOUT, HTTPStatusError, make_session

BASE_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
SERIES_ID = re.compile(r"^[A-Za-z0-9_]{1,40}$")


def series_url(series_id: str) -> str:
    return f"https://fred.stlouisfed.org/series/{series_id.upper()}"


def parse_csv(text: str, series_id: str) -> pd.Series:
    """Values of a FRED CSV download (``observation_date,<ID>``; empty or ``.`` for a gap)."""
    if text.lstrip().startswith("<"):
        raise DataUnavailableError(f"fred: '{series_id}' did not return CSV (an error page?)")
    try:
        frame = pd.read_csv(io.StringIO(text), na_values=[".", ""], keep_default_na=True)
    except (ValueError, pd.errors.ParserError) as exc:
        raise DataUnavailableError(f"fred: the CSV for '{series_id}' cannot be read ({exc})") from exc
    if frame.shape[1] < 2 or frame.empty:
        raise DataUnavailableError(f"fred returned no values for '{series_id}'")
    dates = pd.to_datetime(frame.iloc[:, 0], errors="coerce")
    values = pd.to_numeric(frame.iloc[:, 1], errors="coerce")
    keep = dates.notna() & values.notna()
    return pd.Series(values[keep].to_numpy(dtype=float), index=pd.DatetimeIndex(dates[keep]))


class FredSource(DataSource):
    name = "fred"

    def __init__(self, base_url: str | None = None):
        self.base_url = base_url or BASE_URL
        self.session = make_session()

    def fetch(self, symbol: str, start: date | None = None, end: date | None = None) -> PriceSeries:
        sid = symbol.strip().upper()
        if not SERIES_ID.match(sid):
            raise InputError(f"'{symbol}' is not a FRED series id (letters, digits and _, for example DCOILBRENTEU)")
        params = {"id": sid}
        if start is not None:
            params["cosd"] = start.isoformat()
        if end is not None:
            params["coed"] = end.isoformat()
        what = f"fred series '{sid}'"
        try:
            resp = self.session.get(self.base_url, params=params, timeout=DEFAULT_TIMEOUT, headers={"Accept": "text/csv"})
        except requests.RequestException as exc:
            raise DataUnavailableError(f"{what}: network error ({exc.__class__.__name__}: {exc})") from exc
        if resp.status_code == 404:
            raise DataUnavailableError(f"FRED has no series '{sid}'")
        if resp.status_code >= 400:
            raise HTTPStatusError(f"{what}: HTTP {resp.status_code}", resp.status_code)
        values = parse_csv(resp.text, sid)
        series = PriceSeries(values, None, {"provider": "fred", "series_id": sid, "url": series_url(sid)})
        return require_data(series.window(start, end), "fred", sid)
