"""Shared HTTP session with retries for public market-data APIs."""

from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .. import __version__
from ..errors import DataUnavailableError
from ..i18n import msg, reason

USER_AGENT = f"efrontier/{__version__} (+efficient frontier research tool)"
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
DEFAULT_TIMEOUT = 30


def make_session(user_agent: str = USER_AGENT, retries: int = 3) -> requests.Session:
    retry = Retry(
        total=retries,
        connect=retries,
        read=retries,
        status=retries,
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
    session.headers.update({"User-Agent": user_agent, "Accept": "application/json"})
    return session


class HTTPStatusError(DataUnavailableError):
    """The server answered with an HTTP error status."""

    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def get_json(session: requests.Session, url: str, *, params=None, headers=None, what: str = "request"):
    try:
        resp = session.get(url, params=params, headers=headers, timeout=DEFAULT_TIMEOUT)
    except requests.RequestException as exc:
        raise DataUnavailableError(msg("{what}: network error ({error}: {reason})", what=what,
                                       error=exc.__class__.__name__, reason=reason(exc))) from exc
    if resp.status_code >= 400:
        detail = " ".join(resp.text[:300].split())
        raise HTTPStatusError(msg("{what}: HTTP {status} {detail}", what=what, status=resp.status_code,
                                  detail=detail), resp.status_code)
    try:
        return resp.json()
    except ValueError as exc:
        raise DataUnavailableError(msg("{what}: response is not JSON", what=what)) from exc
