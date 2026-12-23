"""FRED, the database of the Federal Reserve Bank of St. Louis: official series.

There are two ways in:

* **With a free FRED API key** in ``FRED_API_KEY``, series come from the official API
  (``api.stlouisfed.org/fred/series/observations``), which answered in about half a second in
  December 2026. To get a key, see https://fred.stlouisfed.org/docs/api/api_key.html.
* **Without a key**, series come from FRED's public CSV download (``fredgraph.csv``). Since autumn
  2026 it often accepts a request from a cloud server (Streamlit Community Cloud, GitHub Actions)
  and never answers it, and now and then it does the same elsewhere. So the download is tried
  once and given up after 20 seconds, with an error that names ``FRED_API_KEY``.

The key goes to the FRED API and nowhere else. It never appears in an error message, the price
cache or a log line: a filter masks it in urllib3's own log lines, which hold the request address.

Each observation date gives one value. Gaps (holidays, missing reports) are left out. Examples:

* ``DCOILBRENTEU``: Brent crude oil, Europe spot price FOB, in US dollars per barrel, from the
  US Energy Information Administration. Daily since May 1987, about a week behind.
* ``CSUSHPINSA``: S&P CoreLogic Case-Shiller US National Home Price Index, not seasonally
  adjusted (January 2000 = 100). Monthly since 1987, about three months behind.

FRED reports no currency, so the asset's registry entry gives it. A frontier needs price or index
levels. A series of rates or percentages (a yield, an inflation rate) is not a price, and its
returns would mean nothing. To find a series id, search fred.stlouisfed.org.
"""

from __future__ import annotations

import io
import logging
import os
import re
from datetime import date

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..errors import DataUnavailableError, InputError
from ..i18n import msg, reason
from .base import DataSource, PriceSeries, require_data
from .http import USER_AGENT, HTTPStatusError

BASE_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
API_URL = "https://api.stlouisfed.org/fred/series/observations"
API_KEY_ENV = "FRED_API_KEY"
KEY_HELP_URL = "https://fred.stlouisfed.org/docs/api/api_key.html"
SERIES_ID = re.compile(r"^[A-Za-z0-9_]{1,40}$")
#: FRED API keys are 32 lowercase letters and digits.
API_KEY = re.compile(r"^[a-z0-9]{32}$")
#: (connect, read) seconds. The keyless download either answers within a few seconds or not at all.
CSV_TIMEOUT = (10, 20)
API_TIMEOUT = (10, 30)
_KEY_IN_TEXT = re.compile(r"(api_key=)[^&\s\"'#]+", re.IGNORECASE)


def series_url(series_id: str) -> str:
    return f"https://fred.stlouisfed.org/series/{series_id.upper()}"


def parse_csv(text: str, series_id: str) -> pd.Series:
    """Values of a FRED CSV download (``observation_date,<ID>``; empty or ``.`` for a gap)."""
    if text.lstrip().startswith("<"):
        raise DataUnavailableError(msg("fred: '{symbol}' did not return CSV (an error page?)", symbol=series_id))
    try:
        frame = pd.read_csv(io.StringIO(text), na_values=[".", ""], keep_default_na=True)
    except (ValueError, pd.errors.ParserError) as exc:
        raise DataUnavailableError(msg("fred: the CSV for '{symbol}' cannot be read ({reason})", symbol=series_id,
                                       reason=reason(exc))) from exc
    if frame.shape[1] < 2 or frame.empty:
        raise DataUnavailableError(msg("fred returned no values for '{symbol}'", symbol=series_id))
    return _values(frame.iloc[:, 0], frame.iloc[:, 1])


def parse_observations(rows, series_id: str) -> pd.Series:
    """Values of the FRED API's ``observations`` list (``{"date", "value"}``; ``.`` for a gap)."""
    frame = pd.DataFrame([r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else [])
    if frame.empty or not {"date", "value"} <= set(frame.columns):
        raise DataUnavailableError(msg("fred returned no values for '{symbol}'", symbol=series_id))
    return _values(frame["date"], frame["value"])


def _values(dates, values) -> pd.Series:
    dates = pd.to_datetime(dates, errors="coerce")
    values = pd.to_numeric(values, errors="coerce")
    keep = dates.notna() & values.notna()
    return pd.Series(values[keep].to_numpy(dtype=float), index=pd.DatetimeIndex(dates[keep]))


def redact(text: str) -> str:
    """``text`` with every ``api_key=...`` value masked."""
    return _KEY_IN_TEXT.sub(r"\1***", text)


class _RedactKey(logging.Filter):
    """Masks the API key in log lines that hold a request address (urllib3 logs them)."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # a malformed record is not this filter's business
            return True
        if "api_key=" in message.lower():
            record.msg, record.args = redact(message), ()
        return True


_FILTER = _RedactKey()


def _protect_logs() -> None:
    for name in ("urllib3.connectionpool", "urllib3.util.retry"):
        logger = logging.getLogger(name)
        if _FILTER not in logger.filters:
            logger.addFilter(_FILTER)


def _session(read_retries: int) -> requests.Session:
    """Retries refused connections and busy answers (429, 5xx); retries a silent server ``read_retries`` times."""
    retry = Retry(
        total=4,
        connect=1,
        read=read_retries,
        status=2,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    session = requests.Session()
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT})
    return session


def _timed_out(exc: BaseException) -> bool:
    return isinstance(exc, requests.Timeout) or "timed out" in str(exc).lower()


class FredSource(DataSource):
    name = "fred"

    def __init__(self, base_url: str | None = None, api_url: str | None = None, api_key: str | None = None):
        self.base_url = base_url or BASE_URL
        self.api_url = api_url or API_URL
        #: None reads ``FRED_API_KEY`` at each fetch; "" turns the API off.
        self.api_key = api_key
        self.session = _session(read_retries=0)
        self.api_session = _session(read_retries=1)

    def key(self) -> str | None:
        """The API key in use, or None for the keyless download. A malformed key is refused, not echoed."""
        key = (self.api_key if self.api_key is not None else os.environ.get(API_KEY_ENV, "")).strip()
        if not key:
            return None
        if not API_KEY.match(key):
            raise InputError(msg("{variable} does not look like a FRED API key (32 lowercase letters and digits); "
                                 "see {link}", variable=API_KEY_ENV, link=KEY_HELP_URL))
        return key

    def fetch(self, symbol: str, start: date | None = None, end: date | None = None) -> PriceSeries:
        sid = symbol.strip().upper()
        if not SERIES_ID.match(sid):
            raise InputError(msg("'{symbol}' is not a FRED series id (letters, digits and _, for example "
                                 "DCOILBRENTEU)", symbol=symbol))
        key = self.key()
        values = self._from_api(sid, key, start, end) if key else self._from_csv(sid, start, end)
        series = PriceSeries(values, None, {"provider": "fred", "series_id": sid, "url": series_url(sid)})
        return require_data(series.window(start, end), "fred", sid)

    def _from_csv(self, sid: str, start: date | None, end: date | None) -> pd.Series:
        params = {"id": sid}
        if start is not None:
            params["cosd"] = start.isoformat()
        if end is not None:
            params["coed"] = end.isoformat()
        what = msg("fred series '{symbol}'", symbol=sid)
        try:
            resp = self.session.get(self.base_url, params=params, timeout=CSV_TIMEOUT, headers={"Accept": "text/csv"})
        except requests.RequestException as exc:
            if _timed_out(exc):
                raise DataUnavailableError(
                    msg("{what}: FRED's keyless download did not answer within {seconds} seconds. It often holds "
                        "requests from cloud servers; with a free FRED API key in {variable}, efrontier reads the "
                        "official FRED API instead (see {link})", what=what, seconds=CSV_TIMEOUT[1],
                        variable=API_KEY_ENV, link=KEY_HELP_URL)) from None
            raise DataUnavailableError(msg("{what}: network error ({error}: {reason})", what=what,
                                           error=exc.__class__.__name__, reason=reason(exc))) from exc
        if resp.status_code == 404:
            raise DataUnavailableError(msg("FRED has no series '{symbol}'", symbol=sid))
        if resp.status_code >= 400:
            raise HTTPStatusError(msg("{what}: HTTP {status}", what=what, status=resp.status_code), resp.status_code)
        return parse_csv(resp.text, sid)

    def _from_api(self, sid: str, key: str, start: date | None, end: date | None) -> pd.Series:
        _protect_logs()
        params = {"series_id": sid, "api_key": key, "file_type": "json"}
        if start is not None:
            params["observation_start"] = start.isoformat()
        if end is not None:
            params["observation_end"] = end.isoformat()
        what = msg("FRED API, series '{symbol}'", symbol=sid)
        try:
            resp = self.api_session.get(self.api_url, params=params, timeout=API_TIMEOUT,
                                        headers={"Accept": "application/json"})
        except requests.RequestException as exc:
            # The exception's text holds the request address, key included: report its kind only.
            if _timed_out(exc):
                raise DataUnavailableError(msg("{what}: no answer in time", what=what)) from None
            raise DataUnavailableError(msg("{what}: network error ({error})", what=what,
                                           error=exc.__class__.__name__)) from None
        try:
            body = resp.json()
        except ValueError:
            body = None
        message = body.get("error_message") if isinstance(body, dict) else None
        message = " ".join(redact(str(message or "")).replace(key, "***").split())
        if resp.status_code >= 400:
            lowered = message.lower()
            if "does not exist" in lowered:
                raise DataUnavailableError(msg("FRED has no series '{symbol}'", symbol=sid))
            if "api_key" in lowered or resp.status_code in (401, 403):
                raise DataUnavailableError(msg("FRED refused the key in {variable} ({why}); see {link}",
                                               variable=API_KEY_ENV, why=message or msg("no reason given"),
                                               link=KEY_HELP_URL))
            raise HTTPStatusError(msg("{what}: HTTP {status} {detail}", what=what, status=resp.status_code,
                                      detail=message)
                                  if message else msg("{what}: HTTP {status}", what=what, status=resp.status_code),
                                  resp.status_code)
        if not isinstance(body, dict):
            raise DataUnavailableError(msg("{what}: the answer is not JSON", what=what))
        return parse_observations(body.get("observations"), sid)
