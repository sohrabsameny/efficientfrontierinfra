"""FRED and synthetic sources, riskless assets in a run, and the catalogue rules for both."""

from __future__ import annotations

import json
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest
import requests

from conftest import FakeYahoo, synthetic_prices
from efrontier import MarketInputs
from efrontier import catalogue as cat
from efrontier.assets import AssetSpec, parse_reference
from efrontier.config import parse_config
from efrontier.data import FredSource, SyntheticSource, default_sources
from efrontier.data.base import DataSource, PriceSeries
from efrontier.data.fred import parse_csv
from efrontier.data.synthetic import Compound, format_symbol, parse_symbol
from efrontier.errors import DataUnavailableError, InputError
from efrontier.estimation import estimate_covariance, riskless_columns
from efrontier.model import Constraints, Portfolio
from efrontier.optimize import compute_frontier, inverse_volatility, max_diversification, risk_parity
from efrontier.pipeline import Workspace, run

FRED_CSV = "observation_date,DCOILBRENTEU\n2026-12-01,98.28\n2026-12-02,\n2026-12-03,.\n2026-12-04,96.89\n"


class _Response:
    def __init__(self, status: int, text: str):
        self.status_code, self.text = status, text


class _Session:
    def __init__(self, response: _Response):
        self.response, self.calls = response, []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append((url, dict(params or {})))
        return self.response


class FakeFred(DataSource):
    """Offline FRED: a smoothed monthly index and a daily price."""

    name = "fred"

    def fetch(self, symbol, start=None, end=None):
        if symbol == "CSUSHPINSA":
            idx = pd.date_range("2010-01-01", "2026-09-01", freq="MS")
            rng = np.random.default_rng(3)
            shocks = pd.Series(rng.normal(0.003, 0.004, len(idx))).rolling(3, min_periods=1).mean().to_numpy()
            values = 150 * np.exp(np.cumsum(shocks))
        elif symbol == "DCOILBRENTEU":
            values = synthetic_prices("SPY").to_numpy() * 0.8
            idx = synthetic_prices("SPY").index
        else:
            raise DataUnavailableError(f"FRED has no series '{symbol}'")
        return PriceSeries(pd.Series(values, idx), None, {"provider": "fred"}).window(start, end)


# --------------------------------------------------------------------------- FRED


def test_fred_csv_skips_gaps_and_refuses_error_pages():
    s = parse_csv(FRED_CSV, "DCOILBRENTEU")
    assert s.index.strftime("%Y-%m-%d").tolist() == ["2026-12-01", "2026-12-04"] and s.tolist() == [98.28, 96.89]
    assert parse_csv("DATE,CSUSHPINSA\n2026-08-01,336.779\n", "CSUSHPINSA").tolist() == [336.779]  # older header
    with pytest.raises(DataUnavailableError, match="did not return CSV"):
        parse_csv("<!DOCTYPE html><html>Error</html>", "X")
    with pytest.raises(DataUnavailableError, match="no values"):
        parse_csv("observation_date,X\n", "X")


def test_fred_source_requests_the_window_and_reports_missing_series():
    src = FredSource()
    src.session = _Session(_Response(200, FRED_CSV))
    series = src.fetch("dcoilbrenteu", date(2026, 12, 1), date(2026, 12, 31))
    assert series.prices.tolist() == [98.28, 96.89] and series.currency is None
    assert series.meta["url"] == "https://fred.stlouisfed.org/series/DCOILBRENTEU"
    url, params = src.session.calls[0]
    assert url.endswith("fredgraph.csv") and params == {"id": "DCOILBRENTEU", "cosd": "2026-12-01", "coed": "2026-12-31"}
    src.session = _Session(_Response(404, "<html>Error</html>"))
    with pytest.raises(DataUnavailableError, match="FRED has no series 'NOPE'"):
        src.fetch("NOPE")
    with pytest.raises(InputError, match="not a FRED series id"):
        src.fetch("DCOIL BRENT")


KEY = "0123456789abcdef0123456789abcdef"  # the shape of a FRED API key, not a real one


class _JsonResponse:
    def __init__(self, status: int, body):
        self.status_code, self.body = status, body

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


class _Failing:
    def __init__(self, exc: Exception):
        self.exc, self.calls = exc, []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append((url, dict(params or {})))
        raise self.exc


def _no_secret(exc_info, secret=KEY) -> None:
    """The secret is in neither the message nor a chained exception that a traceback would print."""
    exc = exc_info.value
    assert secret not in str(exc) and exc.__cause__ is None
    assert exc.__context__ is None or exc.__suppress_context__


def test_fred_reads_the_official_api_when_a_key_is_set(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", KEY)
    src = FredSource()
    src.session = _Failing(AssertionError("the keyless download must not be used"))
    rows = [{"date": "2026-12-01", "value": "98.28"}, {"date": "2026-12-02", "value": "."},
            {"date": "2026-12-04", "value": "96.89"}]
    src.api_session = _Session(_JsonResponse(200, {"observations": rows}))
    series = src.fetch("dcoilbrenteu", date(2026, 12, 1), date(2026, 12, 31))
    assert series.prices.tolist() == [98.28, 96.89] and series.currency is None
    assert series.meta == {"provider": "fred", "series_id": "DCOILBRENTEU",
                           "url": "https://fred.stlouisfed.org/series/DCOILBRENTEU"}
    url, params = src.api_session.calls[0]
    assert url == "https://api.stlouisfed.org/fred/series/observations"
    assert params == {"series_id": "DCOILBRENTEU", "api_key": KEY, "file_type": "json",
                      "observation_start": "2026-12-01", "observation_end": "2026-12-31"}


def test_fred_api_errors_never_show_the_key(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", KEY)
    src = FredSource()
    src.api_session = _Session(_JsonResponse(400, {"error_code": 400, "error_message": "Bad Request.  The series does not exist."}))
    with pytest.raises(DataUnavailableError, match="FRED has no series 'NOPE'"):
        src.fetch("NOPE")
    src.api_session = _Session(_JsonResponse(400, {"error_code": 400, "error_message":
                                                   "Bad Request.  The value for variable api_key is not registered."}))
    with pytest.raises(DataUnavailableError, match="FRED refused the key in FRED_API_KEY") as refused:
        src.fetch("DCOILBRENTEU")
    _no_secret(refused)
    src.api_session = _Session(_JsonResponse(500, ValueError("not JSON")))
    with pytest.raises(DataUnavailableError, match="HTTP 500"):
        src.fetch("DCOILBRENTEU")
    # requests puts the address, key included, into its exception text
    leaky = requests.ConnectionError(f"Max retries exceeded with url: /fred/series/observations?series_id=X&api_key={KEY}"
                                     " (Caused by ReadTimeoutError('Read timed out.'))")
    src.api_session = _Failing(leaky)
    with pytest.raises(DataUnavailableError, match="no answer in time") as slow:
        src.fetch("DCOILBRENTEU")
    _no_secret(slow)
    src.api_session = _Failing(requests.ConnectionError(f"refused ...&api_key={KEY}"))
    with pytest.raises(DataUnavailableError, match=r"network error \(ConnectionError\)") as refused_connection:
        src.fetch("DCOILBRENTEU")
    _no_secret(refused_connection)


def test_fred_key_shape_and_switches(monkeypatch):
    monkeypatch.setenv("FRED_API_KEY", "Not-A-Key-" + KEY)
    with pytest.raises(InputError, match="does not look like a FRED API key") as bad:
        FredSource().fetch("DCOILBRENTEU")
    assert "Not-A-Key" not in str(bad.value)
    monkeypatch.setenv("FRED_API_KEY", "  ")  # an empty secret means no key
    assert FredSource().key() is None
    monkeypatch.setenv("FRED_API_KEY", KEY)
    assert FredSource().key() == KEY and FredSource(api_key="").key() is None
    src = FredSource(api_key="")  # the keyless download, whatever the environment says
    src.session = _Session(_Response(200, FRED_CSV))
    assert src.fetch("DCOILBRENTEU").prices.tolist() == [98.28, 96.89]


def test_fred_download_gives_up_after_one_silent_try(monkeypatch):
    src = FredSource()
    assert src.session.adapters["https://"].max_retries.read == 0  # a silent server is not asked again
    assert src.api_session.adapters["https://"].max_retries.read == 1
    src.session = _Failing(requests.ConnectionError("HTTPSConnectionPool(host='fred.stlouisfed.org', port=443): "
                                                    "Read timed out. (read timeout=20)"))
    with pytest.raises(DataUnavailableError, match="did not answer within 20 seconds.*FRED_API_KEY"):
        src.fetch("DCOILBRENTEU")


def test_fred_download_from_a_silent_server_takes_one_timeout(monkeypatch):
    """A real socket that accepts the request and never answers, as FRED does to cloud servers."""
    import socket
    import threading
    import time

    import efrontier.data.fred as fred

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(8)
    held = []

    def accept():
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return
            held.append(conn)

    threading.Thread(target=accept, daemon=True).start()
    monkeypatch.setattr(fred, "CSV_TIMEOUT", (1, 1))
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "127.0.0.1,localhost")
    src = FredSource(base_url=f"http://127.0.0.1:{server.getsockname()[1]}/fredgraph.csv", api_key="")
    started = time.monotonic()
    try:
        with pytest.raises(DataUnavailableError, match="did not answer within 1 seconds"):
            src.fetch("DCOILBRENTEU")
    finally:
        server.close()
        for conn in held:
            conn.close()
    assert time.monotonic() - started < 2.5 and len(held) == 1


def test_fred_key_is_masked_in_urllib3_log_lines(caplog):
    import logging

    from efrontier.data.fred import _protect_logs, redact

    assert redact(f"/fred/series/observations?series_id=X&api_key={KEY}&file_type=json") == \
        "/fred/series/observations?series_id=X&api_key=***&file_type=json"
    _protect_logs()
    _protect_logs()  # once is enough, twice adds nothing
    logger = logging.getLogger("urllib3.connectionpool")
    assert sum(1 for f in logger.filters if type(f).__name__ == "_RedactKey") == 1
    with caplog.at_level(logging.DEBUG, logger="urllib3.connectionpool"):
        logger.debug('%s://%s:%s "%s %s %s" %s %s', "https", "api.stlouisfed.org", 443, "GET",
                     f"/fred/series/observations?series_id=X&api_key={KEY}&file_type=json", "HTTP/1.1", 200, None)
    assert KEY not in caplog.text and "api_key=***" in caplog.text


# --------------------------------------------------------------------------- synthetic


def test_synthetic_symbols_are_strict():
    assert parse_symbol("compound:6%:2000-08-30") == Compound(0.06, date(2000, 8, 30))
    c = parse_symbol("COMPOUND:12.5%:2000-08-30:Yahoo:GC=F")
    assert (c.rate, c.provider, c.symbol, c.underlying) == (0.125, "yahoo", "GC=F", "yahoo:GC=F")
    assert format_symbol(12, date(2000, 8, 30), "yahoo:GC=F") == "compound:12%:2000-08-30:yahoo:GC=F"
    for bad, message in [
        ("compound:6:2000-08-30", "not a synthetic symbol"),
        ("compound:150%:2000-08-30", "between -50% and 100%"),
        ("compound:6%:2000-02-30", "not a valid date"),
        ("compound:6%:2999-01-01", "in the future"),
        ("compound:6%:2000-08-30:csv:/etc/passwd", "must come from"),
        ("compound:6%:2000-08-30:synthetic:compound", "must come from"),
        ("compound:6%:2000-08-30:yahoo:GC=F extra", "not a synthetic symbol"),
    ]:
        with pytest.raises(InputError, match=message):
            parse_symbol(bad)


def test_fixed_growth_unit_follows_the_formula():
    src = SyntheticSource({})
    s = src.fetch("compound:6%:2000-08-30", end=date(2026, 12, 15))
    p = s.prices
    assert s.currency == "USD" and p.iloc[0] == 1.0 and p.index[0] == pd.Timestamp("2000-08-30")
    assert (p.index.day_of_week < 5).all()  # business days
    one_year = pd.Timestamp("2001-08-30")
    assert p[one_year] == pytest.approx(1.06 ** (365 / 365.25), rel=1e-15)
    assert p.iloc[-1] == pytest.approx(1.06 ** ((pd.Timestamp("2026-12-15") - pd.Timestamp("2000-08-30")).days / 365.25))
    window = src.fetch("compound:6%:2000-08-30", date(2020, 1, 1), date(2020, 1, 31)).prices
    assert window.index[0] == pd.Timestamp("2020-01-01") and window.index[-1] == pd.Timestamp("2020-01-31")
    with pytest.raises(DataUnavailableError, match="after the window"):
        src.fetch("compound:6%:2000-08-30", date(1999, 1, 1), date(1999, 12, 31))


def test_growth_on_an_underlying_is_exact_and_starts_on_the_base_date(tmp_path):
    yahoo = FakeYahoo()
    ws = Workspace(tmp_path / "home", sources={"yahoo": yahoo})
    gold = synthetic_prices("GC=F")
    base = gold.index[100]
    sym = format_symbol(12, base.date(), "yahoo:GC=F")
    s = ws.cache.get(ws.source("synthetic"), sym)
    assert s.currency == "USD" and s.meta["underlying"] == "yahoo:GC=F"
    assert s.prices.index[0] == base and s.prices.iloc[0] == pytest.approx(gold[base])  # one unit = one ounce then
    n = (s.prices.index - base).days.to_numpy()
    assert np.allclose(s.prices.to_numpy(), gold[gold.index >= base].to_numpy() * 1.12 ** (n / 365.25), rtol=1e-14)
    ws.cache.get(ws.source("synthetic"), sym)
    assert yahoo.fetches.count("GC=F") == 1  # the underlying comes from the price cache the second time
    with pytest.raises(InputError, match="not available here"):
        ws.cache.get(ws.source("synthetic"), "compound:9%:2020-01-01:binance:BTCUSDT")


def test_inline_references_and_default_sources():
    assert {"fred", "synthetic"} <= set(default_sources())
    spec = parse_reference("fred:DCOILBRENTEU").spec
    assert (spec.provider, spec.symbol) == ("fred", "DCOILBRENTEU")
    spec = parse_reference("synthetic:compound:12%:2000-08-30:yahoo:GC=F").spec
    assert (spec.provider, spec.symbol) == ("synthetic", "compound:12%:2000-08-30:yahoo:GC=F")
    assert Workspace.ephemeral().sources["synthetic"].cache is not None  # bound to the session's cache


# --------------------------------------------------------------------------- riskless assets


def test_riskless_columns_get_exact_zeros_and_shrinkage_skips_them():
    rng = np.random.default_rng(0)
    x = rng.normal(0.001, 0.02, (300, 3))
    x = np.column_stack([x, np.full(300, 0.0011) + 1e-17 * rng.standard_normal(300)])
    assert riskless_columns(x).tolist() == [False, False, False, True]
    for method in ("sample", "ledoit_wolf", "ewma"):
        cov, shrinkage = estimate_covariance(x, method, 50)
        assert (cov[3] == 0).all() and (cov[:, 3] == 0).all()
        alone, shrink_alone = estimate_covariance(x[:, :3], method, 50)
        assert np.allclose(cov[:3, :3], alone) and shrinkage == shrink_alone
    inputs = MarketInputs(("A", "B", "C", "CASH"), [0.08, 0.05, 0.06, 0.04], cov)
    assert inputs.riskless.tolist() == [False, False, False, True] and inputs.riskless_names() == {"assets": "CASH", "n": 1}
    assert np.isfinite(inputs.corr).all()


def test_riskless_asset_in_the_optimisers():
    inputs = MarketInputs.from_vol_corr(["A", "B", "CASH"], [0.08, 0.05, 0.045], [0.2, 0.1, 0.0])
    free = Constraints.unconstrained(inputs.assets)
    f = compute_frontier(inputs, free, risk_free_rate=0.03)  # budget only: the QP engine, not the closed form
    assert f.engine == "qp" and f.gmv.weights[2] == pytest.approx(1.0, abs=1e-6) and f.gmv.volatility < 1e-6
    assert f.tangency is None and any("no risk" in w for w in f.warnings)
    with pytest.raises(InputError, match="CASH has no risk"):
        compute_frontier(inputs, free, engine="analytic")
    above = compute_frontier(inputs, Constraints.long_only(inputs.assets), risk_free_rate=0.05)
    assert above.tangency is not None and above.tangency.weights[2] == pytest.approx(0.0, abs=1e-6)
    for fn, message in [(inverse_volatility, "divide by volatility"), (risk_parity, "carry risk"),
                        (max_diversification, "not unique")]:
        with pytest.raises(InputError, match=message):
            fn(inputs)
    assert Portfolio.from_weights([0, 0, 1], inputs, 0.03).sharpe is None


def test_a_run_with_a_riskless_unit_weekly(workspace):
    cfg = parse_config({"assets": ["SPY", "AGG", "GLD", "synthetic:compound:6%:2018-01-01"],
                        "risk_free_rate": 0.03, "period": {"start": "2019-01-01", "end": "2025-12-31"},
                        "estimation": {"frequency": "weekly", "covariance": "ledoit_wolf"},
                        "constraints": {"short_selling": True}, "frontier": {"points": 30}})
    res = run(cfg, workspace=workspace, write_outputs=False)
    unit = res.inputs.assets[-1]
    assert res.inputs.riskless.tolist() == [False, False, False, True]
    assert res.frontier.engine == "qp" and res.frontier.gmv.weights[-1] == pytest.approx(1.0, abs=1e-5)
    assert res.frontier.tangency is None
    joined = " | ".join(res.warnings)
    assert f"{unit} does not vary from one weekly return to the next" in joined
    for ref in ("Inverse volatility", "Risk parity", "Max diversification"):
        assert f"{ref} reference portfolio skipped" in joined
    assert set(res.references) == {"equal_weight"}
    report = json.dumps(res.report())
    assert "NaN" not in report and "Infinity" not in report
    assert res.inputs.mu[-1] == pytest.approx(math.log(1.06), abs=2e-4)  # weekly growth, annualised arithmetically


def test_a_run_with_smoothed_monthly_home_prices(workspace):
    workspace.sources["fred"] = FakeFred()
    cfg = parse_config({"assets": ["SPY", "AGG", {"provider": "fred", "symbol": "CSUSHPINSA", "key": "HOMES",
                                                  "currency": "USD"}],
                        "risk_free_rate": 0.03, "period": {"start": "2018-01-01", "end": "2026-11-30"},
                        "estimation": {"frequency": "auto"}})
    res = run(cfg, workspace=workspace, write_outputs=False)
    assert res.estimation.diagnostics["frequency"] == "monthly"
    joined = " | ".join(res.warnings)
    assert "HOMES: monthly data published with a lag" in joined and "delisted" not in joined
    assert "HOMES: returns are strongly autocorrelated" in joined


# --------------------------------------------------------------------------- catalogue rules


def _fields(**kw):
    base = {"key": "X1", "provider": "fred", "symbol": "DCOILBRENTEU", "name": "Brent spot", "asset_class": "commodity",
            "currency": "USD", "aliases": "", "notes": ""}
    return {**base, **kw}


def test_catalogue_accepts_fred_and_synthetic_definitions():
    spec, problems = cat.validate_suggestion(_fields(), shared=[])
    assert problems == [] and spec.provider == "fred"
    spec, problems = cat.validate_suggestion(
        _fields(provider="synthetic", symbol="compound:12%:2000-08-30:yahoo:GC=F", name="Gold fund paying 12% a year"),
        shared=[])
    assert problems == [] and spec.symbol.endswith("yahoo:GC=F")
    for symbol, message in [("compound:12%:2000-08-30:csv:fund.csv", "must come from"),
                            ("compound:500%:2000-08-30", "between"),
                            ("compound:12%:2000-08-30:yahoo:<script>", "does not look like")]:
        _, problems = cat.validate_suggestion(_fields(provider="synthetic", symbol=symbol), shared=[])
        assert any(message in p for p in problems), (symbol, problems)
    _, problems = cat.validate_suggestion(_fields(symbol="dcoil-brent"), shared=[])
    assert any("does not look like a fred symbol" in p for p in problems)
    assert cat.shareable(AssetSpec(key="B", name="B", provider="fred", symbol="DCOILBRENTEU"))


def test_monthly_series_may_be_older_than_daily_ones():
    spec = AssetSpec(key="HOMES", name="Homes", provider="fred", symbol="CSUSHPINSA", currency="USD")
    found = cat.check_prices(spec, FakeFred(), None, today=date(2026, 12, 15))  # last value 105 days old
    assert found["frequency"] == "monthly" and found["last_date"] == "2026-09-01"
    with pytest.raises(InputError, match="stale"):
        cat.check_prices(spec, FakeFred(), None, today=date(2027, 3, 1))
    daily = AssetSpec(key="SPY", name="SPY", provider="yahoo", symbol="SPY", currency="USD")
    with pytest.raises(InputError, match="stale"):
        cat.check_prices(daily, FakeYahoo(), None, today=date(2027, 2, 1))  # 63 days after the last daily price


# --------------------------------------------------------------------------- synthetic notes


def test_note_symbols():
    from efrontier.data.synthetic import SYMBOLS, Note

    n = parse_symbol("NOTE:6%:2y:2000-08-30")
    assert n == Note(0.06, 2, date(2000, 8, 30)) and n.symbol == "DGS2" and n.underlying == "fred:DGS2"
    assert parse_symbol("note:4.5%:10y:2001-01-02").symbol == "DGS10"
    for bad, why in [("note:6%:4y:2000-08-30", "1y, 2y, 3y, 5y, 7y, 10y"), ("note:-1%:2y:2000-08-30", "zero or more"),
                     ("note:6%:2y:2099-01-01", "in the future"), ("note:6:2y:2000-08-30", "not a synthetic symbol")]:
        with pytest.raises(InputError, match=why):
            parse_symbol(bad)
    assert SYMBOLS.match("note:6%:2y:2000-08-30") and SYMBOLS.match("compound:6%:2000-08-30:yahoo:GC=F")
    assert not SYMBOLS.match("note:6%:2y")


def _yields(level=5.0, start="2000-08-01", end="2006-12-29") -> pd.Series:
    index = pd.bdate_range(start, end)
    return pd.Series(level, index=index)


def test_note_without_rate_moves_is_the_compound_path():
    n = parse_symbol("note:6%:2y:2000-08-30")
    v = n.values(_yields(), date(2006, 12, 29))
    years = (v.index - pd.Timestamp("2000-08-30")).days.to_numpy(float) / 365.25
    assert np.max(np.abs(v.to_numpy() / 1.06 ** years - 1)) < 2e-4  # day counts differ by at most a day
    assert v.loc["2002-08-30"] == pytest.approx(1.06 ** 2, abs=1e-12)
    assert v.loc["2006-08-30"] == pytest.approx(1.06 ** 6, abs=1e-12)
    assert v.index[0] == pd.Timestamp("2000-08-30") and v.iloc[0] == pytest.approx(1.0)


def test_note_loses_when_yields_rise_and_recovers_at_maturity():
    n = parse_symbol("note:6%:2y:2000-08-30")
    y = _yields()
    y[y.index >= "2001-08-30"] += 1.0  # one point up, halfway through the first note
    v = n.values(y, date(2006, 12, 29))
    flat = n.values(_yields(), date(2006, 12, 29))
    gap = v / flat - 1
    tau = (pd.Timestamp("2002-08-30") - pd.Timestamp("2001-08-30")).days / 365.25
    assert gap.loc["2001-08-29"] == pytest.approx(0.0, abs=1e-12)
    assert gap.loc["2001-08-30"] == pytest.approx((1.06 / 1.07) ** tau - 1, rel=1e-3)  # about -0.94%
    assert gap.loc["2002-08-30"] == pytest.approx(0.0, abs=1e-12)  # back on the path at maturity
    assert gap.loc["2004-01-02"] == pytest.approx(0.0, abs=1e-12)  # the next note was bought at the new yield
    with pytest.raises(DataUnavailableError, match="starts on 2000-08-01, after the base date 1999-01-04"):
        parse_symbol("note:6%:2y:1999-01-04").values(y, date(2006, 12, 29))


def test_note_through_the_synthetic_source(tmp_path):
    from efrontier.data.cache import PriceCache

    class Fred(FakeFred):
        def __init__(self):
            self.calls = []

        def fetch(self, symbol, start=None, end=None):
            assert symbol == "DGS2"
            self.calls.append(symbol)
            return PriceSeries(_yields(4.0, "2000-01-03", "2026-12-11"), None,
                               {"provider": "fred", "series_id": symbol}).window(start, end)

    fred = Fred()
    src = SyntheticSource({"fred": fred}, PriceCache(tmp_path / "cache"))
    s = src.fetch("note:6%:2y:2000-08-30", date(2021, 1, 1), date(2025, 12, 31))
    assert s.currency == "USD" and s.meta["underlying"] == "fred:DGS2" and s.meta["maturity_years"] == 2
    assert s.prices.index[0] >= pd.Timestamp("2021-01-01") and s.prices.index[-1] <= pd.Timestamp("2025-12-31")
    weekly = s.prices.resample("W-FRI").last().pct_change().dropna()
    assert weekly.std() < 1e-3  # flat yields: almost the 6% path
    src.fetch("note:6%:2y:2000-08-30", date(2022, 1, 1), date(2023, 1, 1))
    assert fred.calls == ["DGS2"]  # the yields came from the cache the second time


# --------------------------------------------------------------------------- categories


def test_categories_and_types():
    from efrontier.assets import BUILTIN, CATEGORIES, AssetSpec
    from efrontier.cli import CATEGORY_CHOICES

    assert CATEGORY_CHOICES == CATEGORIES
    spec = AssetSpec(key="X", name="X", provider="yahoo", symbol="X", asset_class="etf")
    assert spec.category == "other" and spec.category_label == "Other" and spec.instrument_type == "ETF"
    assert AssetSpec(key="X", name="X", provider="yahoo", symbol="X", asset_class="etf",
                     category="bonds").category_label == "Bonds and cash"
    assert AssetSpec(key="X", name="X", provider="yahoo", symbol="X", asset_class="equity").category == "equities"
    cases = [("yahoo", "GC=F", "commodity", "Futures"), ("yahoo", "^GSPC", "index", "Index"),
             ("fred", "DCOILBRENTEU", "commodity", "FRED series"), ("synthetic", "compound:6%:2000-08-30", "other",
             "Synthetic"), ("manual", "MINE", "fund", "Your data"), ("coingecko", "bitcoin", "crypto", "Crypto"),
             ("yahoo", "AAPL", "equity", "Stock")]
    for provider, symbol, cls, kind in cases:
        assert AssetSpec(key="X", name="X", provider=provider, symbol=symbol, asset_class=cls).instrument_type == kind
    with pytest.raises(ValueError):
        AssetSpec(key="X", name="X", provider="yahoo", symbol="X", category="stocks")
    named = {b.key: b.category for b in BUILTIN}
    assert named == {"SPY": "equities", "QQQ": "equities", "IWM": "equities", "EFA": "equities", "EEM": "equities",
                     "AGG": "bonds", "IEF": "bonds", "TLT": "bonds", "GLD": "commodities", "VNQ": "real_estate",
                     "DBC": "commodities", "BTC": "crypto", "ETH": "crypto", "SOL": "crypto"}


def test_catalogue_suggestions_take_a_category():
    fields = {"key": "MYBND", "provider": "yahoo", "symbol": "MYBND", "name": "My bond ETF", "asset_class": "etf",
              "currency": "USD"}
    spec, problems = cat.validate_suggestion({**fields, "category": "Bonds and cash"}, shared=[])
    assert not problems and spec.category == "bonds"
    spec, problems = cat.validate_suggestion(fields, shared=[])
    assert not problems and spec.category == "other"  # an ETF without a category
    _, problems = cat.validate_suggestion({**fields, "category": "stocks"}, shared=[])
    assert any("the category must be one of" in p for p in problems)
    assert "category=bonds" in cat.suggestion_url(spec.model_copy(update={"category": "bonds"}))


def test_catalogue_v08_entries():
    from pathlib import Path

    import efrontier
    from efrontier.assets import load_catalogue

    entries = {e.key: e for e in load_catalogue(Path(efrontier.__file__).with_name("catalogue.json"))}
    note, clo = entries["USD6MTM"], entries["JAAA"]
    assert note.symbol == "note:6%:2y:2000-08-30" and note.category == "bonds" and note.instrument_type == "Synthetic"
    assert clo.source_ref == "yahoo:JAAA" and clo.category == "bonds" and clo.instrument_type == "ETF"
    assert entries["USD6"].category == "bonds" and entries["GOLD12"].category == "commodities"


def test_cli_lists_assets_by_category(tmp_path, monkeypatch, capsys):
    import efrontier.pipeline as pipeline
    from efrontier.cli import main

    monkeypatch.setattr(pipeline, "default_sources", lambda base_dir=None: {"yahoo": FakeYahoo()})
    monkeypatch.chdir(tmp_path)
    assert main(["--home", "h", "assets", "add-manual", "MYBND", "--provider", "yahoo", "--symbol", "AGG",
                 "--class", "etf", "--category", "bonds", "--no-check"]) == 0
    capsys.readouterr()
    assert main(["--home", "h", "assets", "list"]) == 0
    out = capsys.readouterr().out
    sections = [line for line in out.splitlines() if line and not line.startswith(" ") and not line.startswith("registry")]
    assert sections[:5] == ["Equities", "Bonds and cash", "Real estate", "Commodities", "Crypto"]
    bonds = out.split("Bonds and cash")[1].split("Real estate")[0]
    assert "MYBND" in bonds and "AGG" in bonds and "ETF" in bonds and "SPY" not in bonds
    with pytest.raises(SystemExit):
        main(["--home", "h", "assets", "add-manual", "X", "--provider", "yahoo", "--symbol", "X",
              "--category", "stocks", "--no-check"])


def test_category_reaches_the_api_and_the_report(workspace):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from efrontier.pipeline import run
    from efrontier.service import create_app

    client = TestClient(create_app(workspace))
    csv = "date,close\n" + "\n".join(f"{d.date()},{100 + i}" for i, d in
                                       enumerate(pd.date_range("2021-01-31", periods=36, freq="ME")))
    r = client.post("/assets/manual", json={"key": "MYRE", "csv": csv, "asset_class": "fund",
                                            "category": "real_estate"})
    assert r.status_code == 201, r.text
    assert r.json()["asset"]["category"] == "real_estate"
    assert client.post("/assets/manual", json={"key": "BAD", "csv": csv, "category": "stocks"}).status_code == 422
    res = run(parse_config({"assets": ["SPY", "AGG", "GLD"], "period": {"start": "2021-01-01", "end": "2025-12-31"}}),
              workspace=workspace, write_outputs=False)
    assets = {a["key"]: a for a in res.report()["assets"]}
    assert assets["AGG"]["category"] == "bonds" and assets["AGG"]["type"] == "ETF"
    assert assets["GLD"]["category"] == "commodities"
