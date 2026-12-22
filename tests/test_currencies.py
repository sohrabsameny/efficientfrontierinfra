"""Base currencies: shipped exchange rates, conversion in every direction, local cash rates, CLI, API and pages."""

from __future__ import annotations

import itertools
import json
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from conftest import FakeYahoo, synthetic_prices
from efrontier.config import parse_config
from efrontier.data import BASE_CURRENCIES, CurrencyConverter, FxRates
from efrontier.data.base import DataSource, PriceSeries
from efrontier.data.fx import cash_rates, latest_cash_rate, shipped_usd_per
from efrontier.errors import DataUnavailableError
from efrontier.methods.common import accrue, metrics, per_year
from efrontier.pipeline import Workspace, run
from test_pipeline import cli_env  # noqa: F401 - fixture
from test_webapp import _button, _ok, app  # noqa: F401 - fixture

CODES = list(BASE_CURRENCIES)
END = date(2026, 11, 30)


def test_shipped_history_covers_25_years_without_gaps():
    assert CODES == ["USD", "CNY", "JPY", "EUR", "GBP"]
    for c in CODES[1:]:
        s = shipped_usd_per(c)
        assert s.index[0] <= pd.Timestamp("1999-01-04") and s.index.is_monotonic_increasing and s.index.is_unique
        assert pd.Series(s.index).diff().dt.days.max() <= 12 and (s > 0).all()
        assert s["1999":].pct_change().abs().max() < 0.09  # the Brexit vote moved the pound 8%
    assert 1 / shipped_usd_per("JPY")["2011-10-28"] == pytest.approx(75.8, abs=0.3)
    assert shipped_usd_per("EUR")["2008-07-15"] == pytest.approx(1.59, abs=0.01)


def test_all_conversions_agree_with_each_other():
    fx = FxRates()
    until = date(2026, 12, 1)
    pairs = fx.all_pairs(25, until)
    assert pairs.shape[1] == 20 and pairs.notna().mean().min() > 0.999
    for a, b in itertools.permutations(CODES, 2):
        assert np.allclose(pairs[f"{a}{b}"] * pairs[f"{b}{a}"], 1.0)
        for c in set(CODES) - {a, b}:
            assert np.allclose(pairs[f"{a}{c}"], pairs[f"{a}{b}"] * pairs[f"{b}{c}"])


@pytest.mark.parametrize("base", CODES)
@pytest.mark.parametrize("quote", ["USD", "CNY", "JPY", "EUR", "GBp", "USX", "USDT"])
def test_every_quote_converts_into_every_base(quote, base):
    raw = synthetic_prices("SPY", "2018-01-01", "2026-11-30")
    out, iso, notes = CurrencyConverter(base).to_base(raw, quote)
    scale = 0.01 if quote in ("GBp", "USX") else 1.0
    usd = {"USD": 1.0, **{c: shipped_usd_per(c) for c in CODES[1:]}}
    expected = (raw * scale * usd[iso] / usd[base]).dropna()
    both = expected.index.intersection(out.index)
    assert len(out) == len(raw) and np.allclose(out[both], expected[both])


class _Live(DataSource):
    """Yahoo after the shipped rates end: 150 yen per dollar, 1.2 dollars per euro, 0.25 dollars per dirham."""

    name = "yahoo"
    cacheable = True

    def fetch(self, symbol, start=None, end=None):
        level = {"JPY=X": 150.0, "EURUSD=X": 1.2, "AEDUSD=X": 0.25}.get(symbol)
        if level is None:
            raise DataUnavailableError(symbol)
        idx = pd.bdate_range("2015-01-01", "2040-01-01")
        return PriceSeries(pd.Series(level, idx), "USD", {}).window(start, end)


def test_rates_after_the_shipped_ones_come_from_the_source():
    last = shipped_usd_per("JPY").index[-1]
    idx = pd.bdate_range(last - timedelta(days=30), last + timedelta(days=30))
    out, _, _ = CurrencyConverter("JPY", _Live()).to_base(pd.Series(2.0, idx), "EUR")
    assert out.iloc[-1] == pytest.approx(2 * 1.2 * 150) and len(out) == len(idx)
    assert out[last] == pytest.approx(2 * shipped_usd_per("EUR")[last] / shipped_usd_per("JPY")[last])
    aed, _, _ = CurrencyConverter("JPY", _Live()).to_base(pd.Series(4.0, idx[-5:]), "AED")
    assert aed.iloc[-1] == pytest.approx(150.0)
    with pytest.raises(DataUnavailableError, match="newer ones are not available"):
        CurrencyConverter("GBP", _Live()).to_base(pd.Series(1.0, idx), "USD")
    near = pd.Series(1.0, pd.bdate_range(last - timedelta(days=20), last + timedelta(days=3)))
    assert len(CurrencyConverter("GBP", None).to_base(near, "USD")[0]) == len(near)  # a few days carry forward


def test_prices_before_the_euro_are_left_out_with_a_note():
    raw = pd.Series(1.0, pd.bdate_range("1995-01-02", "2005-12-30"))
    out, _, notes = CurrencyConverter("EUR").to_base(raw, "USD")
    assert out.index[0] == pd.Timestamp("1999-01-04") and any("were left out" in n for n in notes)


def test_a_frontier_in_each_base_currency(tmp_path):
    ws = Workspace(tmp_path / "home", sources={"yahoo": FakeYahoo()})
    mu = {}
    for base in CODES:
        res = run(parse_config({"assets": ["SPY", "AGG", "yahoo:SAP.DE", "yahoo:VWRL.L", "BTC"],
                                "period": {"start": "2020-01-01", "end": END.isoformat()}, "frontier": {"points": 20},
                                "analysis": {"dro": {"enabled": False}, "dsr": {"enabled": False}},
                                "data": {"base_currency": base}}), workspace=ws, write_outputs=False)
        mu[base] = res.inputs.mu
    for base in CODES[1:]:  # a base currency shifts every log-return by the same exchange-rate drift
        assert np.std(np.asarray(mu[base]) - np.asarray(mu["USD"])) < 0.03
        assert abs(mu[base][0] - mu["USD"][0]) > 1e-4


def test_cash_earns_the_local_rate(tmp_path):
    ws = Workspace(tmp_path / "home", sources={"yahoo": FakeYahoo()})  # no FRED: the shipped rates must do
    jpy, label = cash_rates(ws, "JPY", date(2016, 6, 1), date(2020, 6, 1))
    assert jpy.min() < 0 and jpy.index[0] <= pd.Timestamp("2016-06-01") and "yen" in label
    eur, _ = cash_rates(ws, "EUR", date(2020, 1, 1), date(2021, 1, 1))
    assert eur.max() < 0
    gbp, _ = cash_rates(ws, "GBP", date(2024, 1, 1), date(2024, 6, 1))
    assert gbp.mean() == pytest.approx(0.052, abs=0.002)
    cny, _ = cash_rates(ws, "CNY", date(2024, 1, 1), date(2024, 6, 1))
    assert 0.01 < cny.mean() < 0.04
    with pytest.raises(DataUnavailableError, match="CHF"):
        cash_rates(ws, "CHF", date(2024, 1, 1), date(2024, 6, 1))
    assert all(-1 < latest_cash_rate(c) < 15 for c in CODES)


def test_years_are_counted_by_the_calendar_not_by_252_days():
    every = pd.bdate_range("2015-01-01", "2024-12-31")
    fewer = every[np.random.default_rng(0).random(len(every)) > 0.17]  # exchanges with different holidays
    assert per_year(fewer) == pytest.approx(261 * 0.83, abs=4)
    growth = pd.Series(1.08 ** ((fewer - fewer[0]).days / 365.25), fewer)
    r = growth.pct_change().dropna()
    assert metrics(r, accrue(0.0, fewer))["cagr"] == pytest.approx(0.08, abs=0.0005)
    assert accrue(0.05, fewer).sum() == pytest.approx(0.05 * (fewer[-1] - fewer[0]).days / 365.25)


def test_cli_and_api(cli_env, capsys, workspace):  # noqa: F811 - fixture
    from efrontier import __version__
    from efrontier.cli import main

    assert main(["--home", "h", "fx", "cny", "--end", "2026-12-01", "--all", "--out", "out"]) == 0
    assert "1 USD = " in capsys.readouterr().out
    frame = pd.read_csv(cli_env / "out" / f"fx_all_2026-12-01_v{__version__}.csv", index_col=0)
    assert frame.shape[1] == 20 and frame.index[0].startswith("2001-12")
    assert main(["--home", "h", "methods", "diversity", "SPY", "yahoo:SAP.DE", "--currency", "JPY", "--years", "5", "--end",
                 END.isoformat(), "--json", "--out", "out"]) in (0, 1)
    capsys.readouterr()
    assert main(["--home", "h", "methods", "diversity", "SPY", "AGG", "--currency", "JPY", "--years", "5", "--end",
                 END.isoformat(), "--json", "--out", "out"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["settings"]["base_currency"] == "JPY" and data["risk_free_rate_source"].startswith("yen overnight")

    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from efrontier.service import create_app

    client = TestClient(create_app(workspace))
    body = client.get("/fx/GBP", params={"years": 25, "end": "2026-12-01"}).json()
    assert set(body["rates"]) == {"USD", "CNY", "JPY", "EUR"} and len(body["dates"]) > 6000
    assert client.get("/fx/XYZ").status_code == 422


def test_web_base_currency(app):  # noqa: F811 - fixture
    import efrontier.webapp.state as state

    at = app
    box = at.selectbox(key="set_ccy")
    assert box.value == "USD" and [o[:3] for o in box.options] == CODES
    box.set_value("CNY").run()
    assert at.number_input(key="set_rf").value == pytest.approx(round(latest_cash_rate("CNY"), 2))
    at.date_input(key="set_end").set_value(END).run()
    _button(at, "Compute frontier").click().run()
    _ok(at)
    assert at.session_state["frontier_result"].config.data.base_currency == "CNY"
    _button(at, "Run all six").click().run()
    _ok(at)
    at.switch_page(state.page_path("method_costs")).run()
    assert at.selectbox(key="set_ccy").value == "CNY" and at.metric  # the summary's result, in yuan
    at.selectbox(key="set_ccy").set_value("GBP").run()
    _ok(at)
    assert not at.metric  # nothing computed in pounds yet
    at.switch_page(state.page_path("frontier")).run()
    assert any("computed last (CNY)" in i.value for i in at.info)
    assert at.selectbox(key="set_ccy").value == "GBP"
    assert at.number_input(key="set_rf").value == pytest.approx(round(latest_cash_rate("GBP"), 2))
    at.switch_page(state.page_path("through_time")).run()
    assert at.selectbox(key="set_ccy").value == "GBP"
    assert at.number_input(key="roll_rf").value == pytest.approx(round(latest_cash_rate("GBP"), 2))


def test_exchange_rates_page(app, monkeypatch):  # noqa: F811 - fixture
    import efrontier.webapp.state as state

    monkeypatch.setattr(state, "SOURCE_FACTORY", lambda: {"yahoo": _Full()})
    at = app
    at.session_state["_workspace"] = Workspace.ephemeral(at_home(), sources={"yahoo": _Full()})
    at.switch_page(state.page_path("currencies")).run()
    _ok(at)
    assert [m.label for m in at.metric] == ["1 CNY in USD", "1 JPY in USD", "1 EUR in USD", "1 GBP in USD"]
    at.selectbox(key="set_ccy").set_value("JPY").run()
    _ok(at)
    assert at.metric[0].label == "1 USD in JPY" and len(at.get("plotly_chart")) == 1
    assert len(at.get("download_button")) == 2


class _Full(_Live):
    def fetch(self, symbol, start=None, end=None):
        level = {"JPY=X": 150.0, "CNY=X": 7.0, "EURUSD=X": 1.1, "GBPUSD=X": 1.3}[symbol]
        return PriceSeries(pd.Series(level, pd.bdate_range("2015-01-01", "2040-01-01")), "USD", {}).window(start, end)


def at_home():
    import tempfile

    return tempfile.mkdtemp()


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("EFRONTIER_LIVE_TESTS") != "1", reason="set EFRONTIER_LIVE_TESTS=1")
def test_live_every_shared_asset_in_every_base_currency(tmp_path):
    """Real prices: each built-in and catalogue asset keeps its history in each of the five currencies."""
    from pathlib import Path

    from efrontier.assets import BUILTIN, load_catalogue
    from efrontier.pipeline import fetch_prices, resolve_assets

    shipped = Path(__file__).resolve().parents[1] / "src" / "efrontier" / "catalogue.json"
    specs = [*BUILTIN, *load_catalogue(shipped)]
    ws = Workspace(tmp_path / "home")
    assets = resolve_assets([{"provider": s.provider, "symbol": s.symbol, "key": s.key, "currency": s.currency}
                             for s in specs], ws)
    end = date.today()
    start = end - timedelta(days=round(25 * 365.25))
    raw, *_ = fetch_prices(assets, ws, start, end, base_currency=None)
    for base in CODES:
        prices, *_ = fetch_prices(assets, ws, start, end, base_currency=base)
        for key, p in prices.items():
            assert len(p) > 0.98 * len(raw[key]) and (p > 0).all(), (key, base)
            assert (p.pct_change() - raw[key].pct_change()).abs().max() < 0.35, (key, base)
