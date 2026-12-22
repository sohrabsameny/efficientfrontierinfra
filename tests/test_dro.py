"""Wasserstein DRO: the closed forms, the minimax portfolio, cross-validation, the robust frontier
and their place in a run."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest
import yaml

from efrontier import MarketInputs, __version__
from efrontier import dro
from efrontier.cli import main
from efrontier.config import parse_config
from efrontier.errors import InputError
from efrontier.model import Constraints, GroupConstraint
from efrontier.optimize import compute_frontier
from efrontier.optimize.sampling import random_weights
from efrontier.pipeline import run
from efrontier.plotting import (
    LINE_DASH,
    ROLE_SYMBOL,
    SLOTS_LIGHT,
    chart_data,
    cv_view,
    dro_cv_plotly,
    dro_path_plotly,
    dro_png,
    frontier_plotly,
    marked_portfolios,
    radius_positions,
    radius_ticks,
    robust_plotly,
    robust_png,
)
from efrontier.report import csv_tables, html_page


@pytest.fixture
def cli_env(tmp_path, monkeypatch, fake_yahoo):
    import efrontier.pipeline as pipeline

    monkeypatch.setattr(pipeline, "default_sources", lambda base_dir=None: {"yahoo": fake_yahoo})
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _returns(t=600, n=4, seed=3):
    rng = np.random.default_rng(seed)
    mu = rng.uniform(0.0002, 0.0012, n)
    shocks = rng.standard_t(4, size=(t, n)) * rng.uniform(0.006, 0.02, n)
    common = rng.standard_normal((t, 1)) * 0.005
    return mu + shocks + common


def _setup(r, constraints=None, ppy=252, ddof=1):
    inputs = MarketInputs(tuple(f"A{i}" for i in range(r.shape[1])), r.mean(axis=0) * ppy,
                          np.cov(r, rowvar=False, ddof=ddof) * ppy)
    return inputs, compute_frontier(inputs, constraints, n_points=40)


def test_cvar_is_the_mean_of_the_tail():
    import cvxpy as cp

    rng = np.random.default_rng(0)
    x = rng.standard_normal(200)
    assert dro.cvar(x, 0.95) == pytest.approx(np.sort(x)[-10:].mean(), abs=1e-12)  # 5% of 200 periods is 10
    y = rng.standard_t(3, 157)  # 10% of 157 is 15.7 periods: 15 whole ones and 0.7 of the 16th
    top = np.sort(y)[::-1]
    assert dro.cvar(y, 0.9) == pytest.approx((top[:15].sum() + 0.7 * top[15]) / 15.7, abs=1e-12)
    t, u = cp.Variable(), cp.Variable(len(y), nonneg=True)
    lp = cp.Problem(cp.Minimize(t + cp.sum(u) / (0.1 * len(y))), [u >= y - t])
    lp.solve()
    assert dro.cvar(y, 0.9) == pytest.approx(lp.value, abs=1e-7)
    assert dro.mean_cvar_cost(np.c_[y, y], np.array([0.5, 0.5]), 2.0, 0.9) == pytest.approx(-y.mean() + 2 * dro.cvar(-y, 0.9))


def test_worst_case_cost_is_attained_and_never_exceeded():
    r = _returns(t=300, n=3)
    s = dro.DROSettings(risk_aversion=2.0, cvar_level=0.9)
    w = np.array([0.5, 0.3, 0.2])
    eps = 0.004
    st = dro.portfolio_stats(r, w, s, eps)
    norm = np.linalg.norm(w)
    assert st["worst_case_cost_period"] == pytest.approx(st["cost_period"] + eps * (1 + 2.0 / 0.1) * norm)
    assert st["worst_case_cvar_period"] == pytest.approx(st["cvar_period"] + eps * norm / 0.1)
    # attained: the whole transport budget moves the worst period's returns against the portfolio
    j = int(np.argmax(-(r @ w)))
    moved = r.copy()
    moved[j] -= len(r) * eps * w / norm
    assert np.mean(np.linalg.norm(moved - r, axis=1)) == pytest.approx(eps)
    assert dro.mean_cvar_cost(moved, w, 2.0, 0.9) == pytest.approx(st["worst_case_cost_period"], rel=1e-10)
    assert dro.cvar(-(moved @ w), 0.9) == pytest.approx(st["worst_case_cvar_period"], rel=1e-10)
    # never exceeded: random moves of average length eps, spread out or concentrated
    rng = np.random.default_rng(5)
    for k in range(300):
        d = rng.standard_normal(r.shape) * rng.exponential(1.0, (len(r), 1)) ** (1 + k % 4)
        d *= eps / np.mean(np.linalg.norm(d, axis=1))
        assert dro.mean_cvar_cost(r + d, w, 2.0, 0.9) <= st["worst_case_cost_period"] + 1e-12


def test_robust_moments_are_attained_by_a_move_within_the_ball():
    r = _returns(t=400, n=4)
    ppy, eps = 52, 0.003
    inputs = MarketInputs(("A", "B", "C", "D"), r.mean(axis=0) * ppy, np.cov(r, rowvar=False, ddof=0) * ppy)
    w = np.array([0.4, 0.3, 0.2, 0.1])
    worst_return, worst_vol = dro.worst_case_moments(w, inputs, eps, ppy)
    u = w / np.linalg.norm(w)
    dev = (r - r.mean(axis=0)) @ w
    stretched = r + (eps / dev.std()) * dev[:, None] * u  # every move along w, root mean square eps
    assert math.sqrt(np.mean(np.sum((stretched - r) ** 2, axis=1))) == pytest.approx(eps)
    assert (stretched @ w).std() * math.sqrt(ppy) == pytest.approx(worst_vol, rel=1e-10)
    shifted = r - eps * u
    assert (shifted @ w).mean() * ppy == pytest.approx(worst_return, rel=1e-10)


def test_robust_frontier_is_the_frontier_at_radius_zero_and_bounds_every_portfolio():
    r = _returns(t=500, n=5, seed=8)
    inputs, f = _setup(r)
    c = f.constraints
    zero = dro.robust_frontier(inputs, c, 0.0, 252)
    assert zero[0].portfolio.volatility == pytest.approx(f.gmv.volatility, rel=1e-4)
    assert zero[0].worst_volatility == pytest.approx(f.gmv.volatility, rel=1e-4)
    assert zero[-1].worst_return == pytest.approx(inputs.mu.max(), rel=1e-4)
    eps = 0.002
    front = dro.robust_frontier(inputs, c, eps, 252)
    xs = np.array([q.worst_volatility for q in front])
    ys = np.array([q.worst_return for q in front])
    assert np.all(np.diff(ys) > 0) and np.all(np.diff(xs) > -1e-9)
    assert all(q.worst_return < q.portfolio.expected_return and q.worst_volatility > q.portfolio.volatility for q in front)
    checked = 0
    for w in random_weights(c, 3000, seed=1):
        wr, wv = dro.worst_case_moments(w, inputs, eps, 252)
        k = int(np.searchsorted(ys, wr, side="right")) - 1  # the highest target that this portfolio also meets
        if k >= 0:
            assert xs[k] <= wv + 1e-7
            checked += 1
        else:
            assert xs[0] <= wv + 1e-7  # the robust minimum-risk portfolio has the lowest worst-case volatility
    assert checked > 100


def test_minimax_portfolio_has_the_lowest_worst_case_cost_within_the_limits():
    r = _returns(t=520, n=5, seed=7)
    assets = tuple(f"A{i}" for i in range(5))
    cons = Constraints(assets, np.zeros(5), np.full(5, 0.6), (GroupConstraint("g", ("A0", "A1"), None, 0.5),))
    inputs, f = _setup(r, cons, ppy=52)
    res = dro.compute(r, inputs, f, 52, settings=dro.DROSettings(radius=0.15))
    best = res.stats["worst_case_cost_period"]
    assert cons.max_violation(res.portfolio.weights) <= 1e-7
    samples = random_weights(cons, 2000, seed=3)
    assert len(samples) > 500
    for w in samples:
        assert res.evaluate(w)["worst_case_cost_period"] >= best - 1e-9
    for p in f.efficient:
        assert res.evaluate(p.weights)["worst_case_cost_period"] >= best - 1e-9


def test_path_runs_from_the_historical_optimum_towards_equal_weight():
    import cvxpy as cp

    r = _returns(t=400, n=4, seed=11)
    inputs, f = _setup(r)
    res = dro.compute(r, inputs, f, 252, settings=dro.DROSettings(radius=0.0, robust_frontier=False))
    assert [p.radius for p in res.path] == pytest.approx(list(res.scale * np.array(dro.GRID_MULTIPLES)))
    norms = [np.linalg.norm(p.weights) for p in res.path]
    assert all(b <= a + 1e-6 for a, b in zip(norms, norms[1:]))  # a larger penalty never raises the norm
    w, tau, u = cp.Variable(4), cp.Variable(), cp.Variable(len(r), nonneg=True)
    loss = -r @ w
    lp = cp.Problem(cp.Minimize(cp.sum(loss) / len(r) + tau + cp.sum(u) / (0.05 * len(r))),
                    [u >= loss - tau, cp.sum(w) == 1, w >= 0])
    lp.solve()
    assert res.path[0].cost == pytest.approx(lp.value, rel=1e-6)
    assert res.portfolio.weights == pytest.approx(res.path[0].weights, abs=1e-6) and res.radius == 0
    assert np.abs(res.path[-1].weights - 0.25).max() < 0.03  # 7 median volatilities: close to equal weight
    assert not any("efficient frontier itself" in n for n in res.notes)  # the robust frontier is switched off


def test_cross_validation_picks_the_mean_of_the_folds_best_radii():
    r = _returns(t=300, n=3, seed=4)
    inputs, f = _setup(r)
    res = dro.compute(r, inputs, f, 252)
    cv = res.cv
    assert res.radius_from == "cross-validation" and cv.folds == 5
    assert cv.blocks[0][0] == 0 and cv.blocks[-1][1] == len(r) - 1
    assert all(b[0] == a[1] + 1 for a, b in zip(cv.blocks, cv.blocks[1:]))  # consecutive blocks, in order
    picks = [cv.grid[int(np.argmin(row))] for row in cv.costs]
    assert res.radius == pytest.approx(np.mean(picks)) and cv.fold_radii == pytest.approx(picks)
    a, b = cv.blocks[2]
    train = np.r_[0:a, b + 1:len(r)]
    model = dro.MeanCVaR(r[train], f.constraints, res.settings, res.scale)
    j = 7
    held = dro.mean_cvar_cost(r[a:b + 1], model.solve(cv.grid[j]), 1.0, 0.95)
    assert cv.costs[2, j] == pytest.approx(held, rel=1e-6)
    short = dro.compute(r[:70], inputs, f, 252)
    assert short.cv.folds == 3 and any("Only 70 returns" in n for n in short.notes)
    with pytest.raises(InputError, match="at least 40 returns"):
        dro.compute(r[:39], inputs, f, 252)
    mine = dro.compute(r[:39], inputs, f, 252, settings=dro.DROSettings(radius=0.1))  # a radius of your own needs no folds
    assert mine.cv is None and mine.radius_from == "setting"


def test_radius_units_and_settings():
    r = _returns(t=260, n=3, seed=6)
    inputs, f = _setup(r, ppy=52)
    a = dro.compute(r, inputs, f, 52, settings=dro.DROSettings(radius=0.2))
    b = dro.compute(r, inputs, f, 52, settings=dro.DROSettings(radius=0.2 * a.scale, radius_unit="return"))
    assert a.radius == pytest.approx(b.radius) and a.radius_multiple == pytest.approx(0.2)
    assert a.portfolio.weights == pytest.approx(b.portfolio.weights, abs=1e-6)
    assert a.scale == pytest.approx(float(np.median(r.std(axis=0, ddof=1))))
    assert "radius 0.2 x the median asset volatility a period" in a.describe() and "your setting" in a.describe()
    for bad in ({"radius": -1.0}, {"radius_unit": "percent"}, {"cvar_level": 1.0}, {"cvar_level": 0.3}, {"folds": 1},
                {"risk_aversion": -0.5}):
        with pytest.raises(InputError):
            dro.DROSettings(**bad)
    with pytest.raises(InputError, match="analysis.dro.cvar_level"):
        parse_config({"assets": ["SPY", "AGG"], "analysis": {"dro": {"cvar_level": 1.2}}})


def test_unlimited_short_selling_is_capped():
    r = _returns(t=400, n=4, seed=9)
    inputs, f = _setup(r, Constraints.unconstrained(tuple(f"A{i}" for i in range(4))))
    res = dro.compute(r, inputs, f, 252, settings=dro.DROSettings(radius=0.0, robust_frontier=False))
    cap = max(2.0, 2.0 * max(np.abs(p.weights).max() for p in f.efficient))
    w = res.portfolio.weights
    assert np.all(np.isfinite(w)) and np.abs(w).max() <= cap + 1e-6 and w.sum() == pytest.approx(1.0)
    if np.abs(w).max() >= cap - 1e-3 * cap:
        assert any("caps each position" in n for n in res.notes)
    robust = dro.compute(r, inputs, f, 252, settings=dro.DROSettings(radius=0.05))
    assert robust.robust and np.abs(robust.portfolio.weights).max() < cap


def test_radius_axis_and_cost_view():
    x, zero_at = radius_positions([0.0, 0.001, 0.02, 7.0])
    assert zero_at == pytest.approx(1e-3 / math.sqrt(10)) and x[0] == zero_at and x[-1] == 7.0
    assert radius_ticks(zero_at, 7.0) == ([zero_at, 1e-3, 1e-2, 1e-1, 1.0], ["0", "0.001", "0.01", "0.1", "1"])

    class Fake:
        cv = dro.CrossValidation(np.array([0.0, 0.1, 0.2]), np.array([[1.0, 0.9, 3.0], [2.0, 2.1, 9.0]]), [0.1, 0.0],
                                 0.05, [(0, 9), (10, 19)])

    rel, mean, yr = cv_view(Fake())
    assert rel[:, 0].tolist() == [0.0, 0.0] and mean.tolist() == pytest.approx([0.0, 0.0, 4.5])
    assert yr == pytest.approx((-0.1 - 0.015, 0.25))  # cut at 2.5 times the deepest dip, so the dips stay visible
    Fake.cv.costs = np.array([[1.0, 1.1, 3.0], [2.0, 2.1, 9.0]])
    assert cv_view(Fake())[2] is None  # no radius helped: automatic range


def test_run_report_tables_and_charts(workspace, tmp_path):
    cfg = parse_config({"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.02, "frontier": {"points": 30},
                        "period": {"start": "2021-01-01", "end": "2025-12-31"}, "estimation": {"frequency": "weekly"}})
    res = run(cfg, workspace=workspace, write_outputs=False)
    d = res.dro
    assert d is not None and d.cv.folds == 5 and not res.warnings
    assert "Wasserstein DRO" in res.key_portfolios() and d.robust
    rows = {a.label: a.row() for a in res.analytics()}
    best = rows["Wasserstein DRO"]["worst_case_cost_period"]
    assert all(best <= row["worst_case_cost_period"] + 1e-9 for row in rows.values())
    assert all(row["worst_case_return"] <= row["expected_return"] for row in rows.values())
    report = res.report()
    w = report["wasserstein_dro"]
    assert w["available"] and w["radius_from"] == "cross-validation" and len(w["path"]) == len(dro.GRID_MULTIPLES)
    assert w["radius_in_volatilities"] == pytest.approx(d.radius_multiple) and len(w["robust_frontier"]["points"]) > 10
    assert report["portfolio_analytics"][0]["worst_case"]["radius"] == pytest.approx(d.radius)
    tag = f"v{__version__}"
    tables = csv_tables(res)
    header = tables[f"dro_path_{tag}.csv"].decode().splitlines()[0]
    assert "oos_cost_fold5" in header and "w_SPY" in header and "radius_in_volatilities" in header
    assert "worst_case_volatility" in tables[f"robust_frontier_{tag}.csv"].decode().splitlines()[0]
    assert "worst_case_return" in tables[f"portfolios_{tag}.csv"].decode().splitlines()[0]
    data = chart_data(res)
    m = next(m for m in marked_portfolios(data) if m.role == "dro")
    assert m.colour() == SLOTS_LIGHT[3] and ROLE_SYMBOL["dro"] == ("cross", "P") and LINE_DASH["dro"] == ("dot", ":")
    trace = next(t for t in frontier_plotly(data).data if t.name == "Wasserstein DRO")
    assert trace.marker.symbol == "cross" and "Worst case (Wasserstein)" in trace.customdata[0]
    path = dro_path_plotly(data)
    assert path.layout.xaxis.type == "log" and list(path.layout.xaxis.ticktext)[:2] == ["0", "0.001"]
    assert path.data[0].x[0] == pytest.approx(1e-3 / math.sqrt(10)) and path.data[0].customdata[0] == "0"
    rule = next(t for t in path.data if (t.name or "").startswith("Cross-validated radius"))
    assert rule.x[0] == pytest.approx(d.radius_multiple if d.radius_multiple > 0 else 1e-3 / math.sqrt(10))
    names = [t.name for t in dro_cv_plotly(data).data]
    assert "Mean of the 5 folds" in names and "Each fold's best radius" in names
    names = [t.name for t in robust_plotly(data).data]
    assert "Robust frontier: worst case in the ball" in names and "Its worst case" in names
    assert dro_png(data, tmp_path / "dro.png") is True and (tmp_path / "dro.png").stat().st_size > 20_000
    assert robust_png(data, tmp_path / "robust.png") is True and (tmp_path / "robust.png").stat().st_size > 20_000
    html = html_page(res)
    assert "efrontierHover({" in html and "Rest the pointer on any phrase" in html  # the learning cards, offline
    assert "Wasserstein DRO (minimax)" in html and 'id="dro_path"' in html and 'id="robust"' in html
    data.dro = None
    assert dro_path_plotly(data) is None and dro_cv_plotly(data) is None and robust_plotly(data) is None
    assert dro_png(data, tmp_path / "x.png") is False and robust_png(data, tmp_path / "y.png") is False
    assert all(m.role != "dro" for m in marked_portfolios(data))


def test_run_settings_and_direct_inputs(workspace):
    base = {"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.02, "frontier": {"points": 25},
            "period": {"start": "2021-01-01", "end": "2025-12-31"}}
    off = run(parse_config({**base, "analysis": {"dro": {"enabled": False}}}), workspace=workspace, write_outputs=False)
    assert off.dro is None and "Wasserstein DRO" not in off.key_portfolios() and not off.warnings
    mine = run(parse_config({**base, "analysis": {"dro": {"radius": 0.05, "cvar_level": 0.9, "risk_aversion": 3,
                                                          "robust_frontier": False}}}),
               workspace=workspace, write_outputs=False)
    assert mine.dro.radius_multiple == pytest.approx(0.05) and mine.dro.cv is None and not mine.dro.robust
    assert mine.dro.settings.slope == pytest.approx(1 + 3 / 0.1)
    short = run(parse_config({**base, "period": {"start": "2025-07-01", "end": "2025-12-31"},
                              "estimation": {"frequency": "weekly", "min_observations": 20}}),
                workspace=workspace, write_outputs=False)
    assert short.dro is None and any(w.startswith("Wasserstein DRO skipped") for w in short.warnings)
    direct = run(parse_config({"moments": {"assets": ["A", "B"], "expected_returns": [0.05, 0.08],
                                           "volatilities": [0.1, 0.2]}}), write_outputs=False)
    assert direct.dro is None and "price history" in direct.dro_note
    assert not any("Wasserstein" in w for w in direct.warnings)


def test_cli_flags(workspace, cli_env, capsys):
    base = {"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.02, "frontier": {"points": 25},
            "period": {"start": "2021-01-01", "end": "2025-12-31"}}
    path = cli_env / "c.yaml"
    path.write_text(yaml.safe_dump(base))
    args = ["run", str(path), "--out", "out", "--no-png", "--no-html"]
    assert main([*args, "--dro-radius", "0.1", "--dro-cvar", "0.9", "--dro-risk-aversion", "2"]) == 0
    out = capsys.readouterr().out
    assert "Wasserstein DRO: return" in out and "worst case of mean loss + 2 x CVaR 90%" in out
    assert "from your setting" in out and "robust frontier:" in out
    assert main([*args, "--no-dro", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["wasserstein_dro"]["available"] is False
    assert main([*args, "--dro-radius", "0.002", "--dro-radius-unit", "return", "--no-robust-frontier", "--json"]) == 0
    w = json.loads(capsys.readouterr().out)["wasserstein_dro"]
    assert w["radius_per_period"] == pytest.approx(0.002) and w["robust_frontier"]["points"] == []
    assert main([*args, "--dro-cvar", "1.5"]) == 1
    assert "invalid --dro-* option" in capsys.readouterr().err
    assert main([*args, "--dro-folds", "3", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["wasserstein_dro"]["cross_validation"]["fold_radii"]) == 3


def test_api_dro_charts(workspace):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from efrontier.service import create_app

    client = TestClient(create_app(workspace))
    cfg = {"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.02, "frontier": {"points": 25},
           "period": {"start": "2021-01-01", "end": "2025-12-31"}}
    for chart in ("dro", "robust_frontier"):
        r = client.post(f"/frontier?format=png&chart={chart}", json=cfg)
        assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert client.post("/frontier", json=cfg).json()["wasserstein_dro"]["portfolio"]["worst_case_cost_period"] > 0
    r = client.post("/frontier?format=png&chart=robust_frontier", json={**cfg, "analysis": {"dro": {"robust_frontier": False}}})
    assert r.status_code == 422 and "no robust frontier" in r.json()["detail"]
    moments = {"moments": {"assets": ["A", "B"], "expected_returns": [0.05, 0.08], "volatilities": [0.1, 0.2]}}
    r = client.post("/frontier?format=png&chart=dro", json=moments)
    assert r.status_code == 422 and "price history" in r.json()["detail"]
