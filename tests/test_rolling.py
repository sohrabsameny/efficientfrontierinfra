"""Through time: rolling windows, the maximum-DSR mix in each, the atlas figure, the CLI and the API."""

from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from conftest import FakeYahoo, synthetic_prices
from efrontier.config import parse_config
from efrontier.data.base import DataSource, PriceSeries
from efrontier.errors import InputError
from efrontier.pipeline import Workspace
from efrontier.rolling import (
    RollingResult,
    RollingSettings,
    WindowResult,
    rolling_dsr,
    window_bounds,
    window_label,
    years_text,
)
from test_pipeline import cli_env  # noqa: F401 - fixture

END = date(2026, 11, 30)  # the synthetic prices run from 2018-01-01 to here


class FakeFred(DataSource):
    """DTB3 in percent: 1% in 2018, one point higher each year."""

    name = "fred"

    def fetch(self, symbol, start=None, end=None):
        assert symbol == "DTB3"
        idx = pd.bdate_range("2015-01-01", END)
        values = pd.Series([1.0 + (d.year - 2018) for d in idx], idx, dtype=float)
        return PriceSeries(values, "USD", {"provider": "fred"}).window(start, end)


class LateYahoo(FakeYahoo):
    """EEM starts trading on 2022-06-01."""

    def fetch(self, symbol, start=None, end=None):
        series = super().fetch(symbol, start, end)
        if symbol == "EEM":
            p = series.prices
            return PriceSeries(p[p.index >= "2022-06-01"], series.currency, series.meta)
        return series


def _config(assets, **extra) -> object:
    raw = {"assets": list(assets), "risk_free_rate": 0.03, "estimation": {"frequency": "weekly"},
           "analysis": {"dsr": {"simulations": 40}, "dro": {"enabled": False}}}
    raw.update(extra)
    return parse_config(raw)


@pytest.fixture
def ws(tmp_path):
    return Workspace(tmp_path / "home", sources={"yahoo": LateYahoo(), "fred": FakeFred()})


# --------------------------------------------------------------------------- windows


def test_window_bounds_default_is_24_two_year_windows():
    b = window_bounds(date(2026, 12, 16))
    assert len(b) == 24
    assert b[0] == (date(2001, 12, 16), date(2003, 12, 16))
    assert b[-1] == (date(2024, 12, 16), date(2026, 12, 16))
    assert [window_label(*x) for x in (b[0], b[-1])] == ["2001-2003", "2024-2026"]
    assert all(b2[1] > b1[1] for b1, b2 in zip(b, b[1:]))  # oldest first
    assert len(window_bounds(END, 1, 0.5, 3)) == 5  # half-year steps
    assert window_label(date(2025, 1, 1), date(2025, 7, 1)) == "Jan 2025-Jul 2025"
    six = window_bounds(END, 0.5, 0.5, 2)  # 6-month windows end on calendar months
    assert six == [(date(2024, 11, 30), date(2025, 5, 30)), (date(2025, 5, 30), date(2025, 11, 30)),
                   (date(2025, 11, 30), date(2026, 5, 30)), (date(2026, 5, 30), date(2026, 11, 30))]
    assert window_label(*six[0], monthly=True) == "Nov 2024-May 2025"
    assert window_label(date(2024, 11, 30), date(2025, 11, 30), monthly=True) == "Nov 2024-Nov 2025"
    assert [years_text(x) for x in (0.25, 0.5, 1, 1.5, 2)] == ["3 months", "6 months", "1 year", "1.5 years", "2 years"]
    assert RollingSettings(years=0.5).monthly_labels and RollingSettings(years=1).monthly_labels
    assert RollingSettings(years=2, step=0.5).monthly_labels and not RollingSettings(years=2).monthly_labels


def test_window_bounds_rejects_bad_settings():
    with pytest.raises(InputError):
        window_bounds(END, 0, 1, 25)
    with pytest.raises(InputError):
        window_bounds(END, 2, 1, 1)
    with pytest.raises(InputError, match="more than"):
        window_bounds(END, 1, 0.25, 40)


# --------------------------------------------------------------------------- computation


def test_rolling_dsr_per_window(ws):
    calls = []
    res = rolling_dsr(_config(["SPY", "AGG", "GLD"]), workspace=ws, end=END,
                      settings=RollingSettings(years=2, step=1, depth=8, rf="fixed"),
                      progress=lambda i, n, lab: calls.append((i, n, lab)))
    assert [w.label for w in res.windows] == [f"{y}-{y + 2}" for y in range(2018, 2025)]
    assert calls[0] == (0, 7, "2018-2020") and calls[-1] == (7, 7, "done")
    assert res.rf_source == "fixed 3.00%" and not res.warnings
    for w in res.windows:
        assert w.ok, w.error
        assert sum(w.weights.values()) == pytest.approx(1.0, abs=1e-6)
        assert min(w.weights.values()) >= -1e-9
        assert 0.0 <= w.dsr <= 1.0 and isinstance(w.passes, bool)
        assert w.passes == (w.dsr >= 0.95)
        assert w.rf == 0.03 and w.observations > 90 and w.frequency == "weekly"
    t = res.turnover()
    assert t[0] is None and all(0.0 <= x <= 1.0 + 1e-9 for x in t[1:])
    assert sum(res.leads().values()) == 7
    assert sum(res.average_weights().values()) == pytest.approx(1.0)
    frame = res.frame()
    assert list(frame.columns[:6]) == ["window", "start", "end", "SPY", "AGG", "GLD"]
    assert len(frame) == 7 and "7 of 7 windows computed" in res.summary()
    text = json.dumps(res.to_dict(), allow_nan=False)  # JSON without NaN
    back = RollingResult.from_dict(json.loads(text))
    assert back.to_dict() == res.to_dict()


def test_six_month_and_one_year_windows(ws):
    cfg = _config(["SPY", "AGG", "GLD"], estimation={"frequency": "daily"})
    res = rolling_dsr(cfg, workspace=ws, end=END, settings=RollingSettings(years=0.5, step=0.5, depth=2, rf="fixed"))
    assert [w.label for w in res.windows] == ["Nov 2024-May 2025", "May 2025-Nov 2025", "Nov 2025-May 2026",
                                              "May 2026-Nov 2026"]
    assert all(w.ok and 120 <= w.observations <= 132 for w in res.windows)
    back = RollingResult.from_dict(json.loads(json.dumps(res.to_dict())))
    assert [w.label for w in back.windows] == [w.label for w in res.windows]
    year = rolling_dsr(cfg, workspace=ws, end=END, settings=RollingSettings(years=1, step=1, depth=3, rf="fixed"))
    assert [w.label for w in year.windows] == ["Nov 2023-Nov 2024", "Nov 2024-Nov 2025", "Nov 2025-Nov 2026"]
    # too few returns in a window: weekly returns over 6 months are 26, and the estimate needs 30
    weekly = rolling_dsr(_config(["SPY", "AGG"]), workspace=ws, end=END,
                         settings=RollingSettings(years=0.5, step=0.5, depth=1, rf="fixed"))
    assert not weekly.computed and "observations" in weekly.windows[0].error


def test_short_windows_allow_a_shorter_grace(ws):
    """An asset starting 20 days into a 6-month window is not listed there; in a 2-year window it is."""
    late = date(2022, 6, 1)
    cfg = _config(["SPY", "EEM"], estimation={"frequency": "daily"})
    short = rolling_dsr(cfg, workspace=ws, end=date(2022, 11, 12),
                        settings=RollingSettings(years=0.5, step=0.5, depth=0.5, rf="fixed"))
    assert short.windows[0].start == date(2022, 5, 12) and "EEM" in short.windows[0].missing
    long = rolling_dsr(cfg, workspace=ws, end=date(2024, 5, 12),
                       settings=RollingSettings(years=2, step=1, depth=2, rf="fixed"))
    assert long.windows[0].start == date(2022, 5, 12) and "EEM" in long.windows[0].assets
    assert (late - short.windows[0].start).days == 20


def test_each_window_gets_its_own_tbill_rate(ws):
    res = rolling_dsr(_config(["SPY", "AGG"]), workspace=ws, end=END,
                      settings=RollingSettings(years=2, step=1, depth=4, rf="tbill"))
    assert res.rf_source.startswith("3-month T-bill") and not res.warnings
    bills = FakeFred().fetch("DTB3").prices
    for w in res.windows:
        inside = bills[(bills.index >= pd.Timestamp(w.start)) & (bills.index <= pd.Timestamp(w.end))]
        assert w.rf == pytest.approx(inside.mean() / 100)
    assert res.windows[0].rf < res.windows[-1].rf


def test_without_fred_the_fixed_rate_is_used_with_a_warning(tmp_path):
    ws = Workspace(tmp_path / "home", sources={"yahoo": FakeYahoo()})
    res = rolling_dsr(_config(["SPY", "AGG"]), workspace=ws, end=END,
                      settings=RollingSettings(years=2, step=1, depth=3, rf="tbill"))
    assert res.rf_source == "fixed 3.00%"
    assert "could not be fetched" in res.warnings[0]
    assert all(w.rf == 0.03 for w in res.windows)


def test_younger_assets_join_later_windows(ws):
    res = rolling_dsr(_config(["SPY", "AGG", "EEM"]), workspace=ws, end=END,
                      settings=RollingSettings(years=2, step=1, depth=8, rf="fixed"))
    early, late = res.windows[0], res.windows[-1]
    assert "EEM" in early.missing and "2022-06-01" in early.missing["EEM"]
    assert early.weights["EEM"] == 0.0 and early.assets == ("SPY", "AGG")
    assert "EEM" in late.assets and not late.missing
    # a window starting after 2022-06-01 plus a month's grace includes it, an earlier one does not
    joined = [w for w in res.windows if "EEM" in w.assets]
    assert joined and all(w.start >= date(2022, 6, 1) - timedelta(days=31) for w in joined)
    assert "EEM" in res.frame().loc[0, "not_listed"]


def test_window_with_one_asset_is_not_computed(ws):
    res = rolling_dsr(_config(["SPY", "EEM"]), workspace=ws, end=END,
                      settings=RollingSettings(years=2, step=1, depth=6, rf="fixed"))
    failed = [w for w in res.windows if not w.ok]
    assert failed and "fewer than two" in failed[0].error
    assert res.turnover()[res.windows.index(failed[0])] is None
    assert f"{len(res.computed)} of {len(res.windows)} windows computed" in res.summary()


def test_limits_and_groups_apply_in_every_window(ws):
    cfg = _config(["SPY", "AGG", "GLD", "EEM"], constraints={
        "default_bounds": [0.0, 0.5], "groups": [{"name": "em", "assets": ["EEM"], "max": 0.1}]})
    res = rolling_dsr(cfg, workspace=ws, end=END, settings=RollingSettings(years=2, step=1, depth=6, rf="fixed"))
    for w in res.computed:
        assert max(w.weights.values()) <= 0.5 + 1e-6
        assert w.weights["EEM"] <= 0.1 + 1e-6
        if "EEM" not in w.assets:
            assert any("group 'em' left out" in n for n in w.notes)


def test_direct_inputs_have_no_history(ws):
    cfg = parse_config({"moments": {"assets": ["A", "B"], "expected_returns": [0.05, 0.08], "volatilities": [0.1, 0.2],
                                    "correlation": [[1, 0.2], [0.2, 1]]}})
    with pytest.raises(InputError, match="price history"):
        rolling_dsr(cfg, workspace=ws, end=END)


# --------------------------------------------------------------------------- the atlas


def _fake_result(keys, n=6, failed=(), rf="tbill", seed=0, short=False) -> RollingResult:
    """A rolling result built by hand: no prices, no optimisation."""
    rng = np.random.default_rng(seed)
    windows = []
    for i in range(n):
        start, end = date(2010 + i, 1, 1), date(2012 + i, 1, 1)
        if i in failed:
            windows.append(WindowResult(start, end, (keys[0],), {k: "its prices start later" for k in keys[1:]},
                                        {k: 0.0 for k in keys}, 0.01, error="fewer than two of the assets have prices"))
            continue
        w = rng.dirichlet(np.ones(len(keys)))
        if short:
            w = w * 1.5 - 0.5 / len(keys)
        dsr = float(rng.uniform(0.2, 1.0))
        rate = 0.01 + 0.004 * i if rf == "tbill" else 0.04
        windows.append(WindowResult(start, end, tuple(keys), {}, dict(zip(keys, w.tolist())), rate,
                                    dsr=dsr, psr0=min(1.0, dsr + 0.05), sharpe=1.2, sr0=0.6, passes=dsr >= 0.95,
                                    expected_return=0.06, volatility=0.1, observations=104, frequency="weekly"))
    return RollingResult(tuple(keys), {k: f"{k} name" for k in keys}, RollingSettings(rf=rf), 0.95, windows,
                         "3-month T-bill (FRED DTB3), averaged over each window" if rf == "tbill" else "fixed 4.00%")


def test_atlas_three_assets_uses_the_weight_triangle():
    from efrontier.atlas import atlas_plotly

    res = _fake_result(["SPY", "AGG", "GLD"], n=6, failed=(0,))
    fig = atlas_plotly(res)
    layout = fig.to_plotly_json()["layout"]
    assert "ternary" in layout
    assert len(fig.frames) == 6 and fig.layout.sliders[0].active == 5  # the latest window is highlighted
    names = {t.name for t in fig.data if t.showlegend is not False and t.name}
    assert {"SPY", "AGG", "GLD", "Not computed", "Passes at 95%", "Does not pass"} <= names
    hatched = [t for t in fig.data if t.name == "Not computed"][0]
    assert list(hatched.x) == [0]
    titles = [a.text for a in fig.layout.annotations]
    assert any(t.startswith("Risk-free rate") for t in titles)  # the rate varies, so its lane is shown
    readout = fig.layout.annotations[-1].text
    assert readout.startswith("<b>2015-2017</b>") and "DSR" in readout
    assert any(t.startswith("Each asset's weight, window by window") for t in titles)
    curves = [t for t in fig.data if t.type == "scatter" and t.mode == "lines+markers" and t.name in ("SPY", "AGG", "GLD")]
    assert [t.name for t in curves] == ["SPY", "AGG", "GLD"]
    assert all(t.y[0] is None and t.y[1] is not None for t in curves)  # a gap where the window failed
    assert len(fig.frames[0].data) == 4  # the curves' rings, the DSR ring, the journey ring, the board cursor
    json.loads(fig.to_json())
    # a highlighted window moves the band, and a frame moves it too
    fig2 = atlas_plotly(res, highlight=2)
    assert fig2.layout.shapes[0].x0 == pytest.approx(1.5)
    assert fig.frames[3].layout.shapes[0].x0 == pytest.approx(2.5)


def test_atlas_month_labels():
    from efrontier.atlas import atlas_plotly

    res = _fake_result(["SPY", "AGG", "GLD"], n=4)
    res.settings = RollingSettings(years=0.5, step=0.5)
    for w in res.windows:
        w.monthly = True
    fig = atlas_plotly(res)
    assert fig.layout.annotations[-1].text.startswith("<b>Jan 2013-Jan 2015</b>")
    coverage = [ax for name, ax in fig.layout.to_plotly_json().items() if name.startswith("xaxis") and ax.get("showticklabels")]
    assert coverage and coverage[0]["ticktext"][-1] == "Jan 2013<br>Jan 2015"
    assert any(a.text == "Maximum-DSR mix per 6-month window" for a in fig.layout.annotations)


def test_atlas_many_assets_fold_and_use_risk_return():
    from efrontier.atlas import atlas_plotly

    keys = [f"A{i}" for i in range(10)]
    fig = atlas_plotly(_fake_result(keys, n=5, rf="fixed"))
    assert "ternary" not in fig.to_plotly_json()["layout"]
    names = [t.name for t in fig.data if t.type == "bar" and t.showlegend is not False]
    assert "Other (3)" in names and len([n for n in names if n.startswith("A")]) == 7
    titles = [a.text for a in fig.layout.annotations]
    assert not any(t.startswith("Risk-free rate") for t in titles)  # a fixed rate gets no lane
    assert "Return against volatility" in titles


def test_atlas_short_positions_and_edge_cases():
    from efrontier.atlas import atlas_html, atlas_plotly

    fig = atlas_plotly(_fake_result(["X", "Y", "Z"], n=4, short=True), animate=False)
    assert "ternary" not in fig.to_plotly_json()["layout"]  # weights outside the triangle
    assert not fig.frames
    single = _fake_result(["X", "Y"], n=1)
    assert len(atlas_plotly(single).frames) == 0
    nothing = _fake_result(["X", "Y"], n=3, failed=(0, 1, 2))
    fig = atlas_plotly(nothing)
    assert "No window could be computed" in fig.layout.annotations[0].text
    page = atlas_html(_fake_result(["SPY", "AGG", "GLD"], n=4, failed=(1,)), plotlyjs="cdn")
    assert "efrontierHover({" in page and '"page":"through_time"' in page  # the learning cards, offline
    assert 'id="atlas-light"' in page and 'id="atlas-dark"' in page
    assert page.count("<tr>") == 5 and "fewer than two" in page and "NaN" not in page
    assert "Plotly.animate" not in page  # the page opens on the latest window; Play starts the animation


# --------------------------------------------------------------------------- CLI and API


def test_cli_rolling(cli_env, capsys):  # noqa: F811 - fixture
    from efrontier import __version__
    from efrontier.cli import main

    assert main(["--home", "h", "rolling", "SPY", "AGG", "GLD", "--years", "4", "--end", END.isoformat(),
                 "--rf", "0.02", "--frequency", "weekly", "--dsr-simulations", "40", "--max-weight", "0.7",
                 "--out", "out"]) == 0
    out = capsys.readouterr().out
    assert "Maximum-DSR mix through time: SPY, AGG, GLD" in out and "2024-2026" in out
    files = sorted(p.name for p in (cli_env / "out").iterdir())
    stem = f"rolling_{END.isoformat()}_v{__version__}"
    assert files == [f"{stem}.csv", f"{stem}.html", f"{stem}.json"]
    data = json.loads((cli_env / "out" / f"{stem}.json").read_text())
    assert len(data["windows"]) == 3 and data["settings"]["risk_free_rate"] == "fixed"
    assert all(max(w["weights"].values()) <= 0.7 + 1e-6 for w in data["windows"])
    assert main(["--home", "h", "rolling", "SPY", "AGG", "--rf", "soon"]) == 1
    assert "--rf must be" in capsys.readouterr().err


def test_api_rolling(workspace):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from efrontier.service import create_app

    c = TestClient(create_app(workspace))
    body = {"config": {"assets": ["SPY", "AGG"], "risk_free_rate": 0.02, "estimation": {"frequency": "weekly"},
                       "analysis": {"dsr": {"simulations": 40}}},
            "span_years": 3, "risk_free_rate": "fixed", "end": END.isoformat()}
    r = c.post("/rolling", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert [w["label"] for w in data["windows"]] == ["2023-2025", "2024-2026"]
    assert data["risk_free_rate_source"] == "fixed 2.00%"
    r = c.post("/rolling?format=html", json=body)
    assert r.status_code == 200 and "atlas-light" in r.text
    r = c.post("/rolling", json={**body, "config": {"assets": ["SPY", "NOPE"]}})
    assert r.status_code == 422


def test_synthetic_prices_cover_the_test_windows():
    s = synthetic_prices("SPY")
    assert s.index[0] <= pd.Timestamp("2018-01-02") and s.index[-1] >= pd.Timestamp("2026-11-27")
