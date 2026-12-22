"""Methods 7 to 14: their mathematics against closed forms or brute force, and that no backtest looks ahead."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd
import pytest

from conftest import FakeYahoo
from efrontier.config import parse_config
from efrontier.errors import InputError
from efrontier.methods import METHODS, ORDER, load_market, make_settings
from efrontier.methods import run_method as _run_method
from efrontier.methods.audit import overfitting_probability
from efrontier.methods.causal import causal_order, graph
from efrontier.methods.conformal import conformal_radius
from efrontier.methods.entropy import MeanCVaR, effective_scenarios, pool
from efrontier.methods.goals import plan
from efrontier.methods.hrp import ordering, schur_weights
from efrontier.methods.shrinkage import qis
from efrontier.pipeline import Workspace
from test_methods import END

NEW = ["entropy", "conformal", "shrinkage", "hrp", "causal", "goals", "reference", "audit"]


def run_method(key, config, ws, settings=None, weights=None, **kw):
    return _run_method(key, config, ws, make_settings(key, settings), weights, **kw)


def _config(assets=("SPY", "AGG", "GLD"), **extra):
    return parse_config({"assets": list(assets), "risk_free_rate": 0.02, **extra})


@pytest.fixture(scope="module")
def ws(tmp_path_factory):
    return Workspace(tmp_path_factory.mktemp("mm") / "home", sources={"yahoo": FakeYahoo()})


@pytest.fixture(scope="module")
def market(ws):
    return load_market(_config(), ws, 9, END, cash="fixed")


def _spd(n, seed=0):
    a = np.random.default_rng(seed).normal(size=(n, 3 * n))
    return a @ a.T / (3 * n) + 0.05 * np.eye(n)


# --------------------------------------------------------------------------- every new method


@pytest.mark.parametrize("key", NEW)
def test_runs_and_reports(ws, market, key):
    import json

    r = run_method(key, _config(), ws, market=market)
    assert r.method == key and r.title == METHODS[key].title and math.isfinite(r.headline["value"])
    assert r.gain_verdict and len(r.growth) > 2 and np.isfinite(r.growth.to_numpy()).all()
    json.dumps(r.to_dict(), allow_nan=False)
    if key != "goals":
        assert (r.growth > 0).all().all() and {"trials", "dsr"} <= set(r.gain)


@pytest.mark.parametrize("key", ["entropy", "conformal", "shrinkage", "hrp", "causal", "reference"])
def test_no_look_ahead(ws, market, key):
    """Changing the last year's prices leaves every return before it as it was."""
    from dataclasses import replace

    cut = market.prices.index[-300]
    prices = market.prices.copy()
    late = prices.index > cut
    prices.loc[late] = prices.loc[late] * np.exp(np.random.default_rng(1).normal(0, 0.03, prices.loc[late].shape).cumsum(0))
    a = run_method(key, _config(), ws, market=market).growth.loc[:cut]
    b = run_method(key, _config(), ws, market=replace(market, prices=prices)).growth.loc[:cut]
    assert len(a) > 200
    pd.testing.assert_frame_equal(a, b, rtol=1e-6)


@pytest.mark.parametrize("key", ["entropy", "conformal", "shrinkage", "hrp", "causal", "reference"])
def test_limits_hold(ws, key):
    c = _config(constraints={"bounds": {a: [0.1, 0.6] for a in ("SPY", "AGG", "GLD")}})
    r = run_method(key, c, ws, end=END, cash="fixed")
    table = r.tables["attribution"][["now"]] if key == "reference" else r.tables["weights"].drop(columns=["asset", "name"])
    w = table.to_numpy()
    assert w.min() >= 0.1 - 1e-4 and w.max() <= 0.6 + 1e-4 and np.allclose(w.sum(axis=0), 1.0)


# --------------------------------------------------------------------------- entropy pooling


def test_pool_meets_the_views_with_the_least_change():
    rng = np.random.default_rng(0)
    r = rng.normal(size=(400, 3))
    prior = np.full(400, 1 / 400)
    p = pool(prior, equal=r[:, [0]] - 0.3)
    assert p.sum() == pytest.approx(1) and p @ r[:, 0] == pytest.approx(0.3, abs=1e-5)
    # the exponential tilt is the minimum: any other weights that meet the view are further from the prior
    z = np.column_stack([np.ones(400), r[:, 0]])
    d = rng.normal(size=400)
    d -= z @ np.linalg.lstsq(z, d, rcond=None)[0]
    q = p + d * 1e-4 * p.min() / np.abs(d).max() * 1000
    kl = lambda x: float((x * np.log(x / prior)).sum())  # noqa: E731
    assert q.min() > 0 and q @ r[:, 0] == pytest.approx(p @ r[:, 0]) and kl(q) > kl(p)
    # an inequality that already holds changes nothing, one that does not binds
    assert np.allclose(pool(prior, at_least=r[:, [0]] - r[:, 0].mean() + 1), prior)
    order = pool(prior, at_least=r[:, [1]] - r[:, [2]] - 0.2)
    assert order @ (r[:, 1] - r[:, 2]) == pytest.approx(0.2, abs=1e-5)
    assert effective_scenarios(prior) == pytest.approx(400) and effective_scenarios(p) < 400


def test_mean_cvar_matches_a_grid():
    rng = np.random.default_rng(2)
    r = np.column_stack([rng.normal(0.01, 0.06, 200), rng.normal(0.004, 0.015, 200)])
    p = np.full(200, 1 / 200)

    class Limits:
        assets, lower, upper, groups = ("A", "B"), np.zeros(2), np.ones(2), ()

    w = MeanCVaR(Limits, 200, 0.95, 0.2).solve(r, p)

    def value(x):
        port = r @ np.array([x, 1 - x])
        return port.mean() - 0.2 * -np.sort(port)[:10].mean()  # the worst 5% of 200

    grid = np.linspace(0, 1, 2001)
    assert value(w[0]) == pytest.approx(max(value(x) for x in grid), abs=1e-6)


def test_entropy_views(ws, market):
    r = run_method("entropy", _config(), ws, {"views": "GLD:0.30"}, market=market)
    t = r.tables["weights"].set_index("asset")
    assert t.loc["GLD", "with your views"] > t.loc["GLD", "without views"]
    assert any("effective scenarios" in n for n in r.notes)
    with pytest.raises(InputError, match="not among the assets"):
        run_method("entropy", _config(), ws, {"views": {"QQQ": 0.1}}, market=market)


# --------------------------------------------------------------------------- conformal, shrinkage


def test_conformal_radius_covers():
    assert conformal_radius(range(1, 10), 0.8) == 8 and conformal_radius([1, 2, 3], 0.95) == 3
    rng = np.random.default_rng(0)
    hits = [x[-1] <= conformal_radius(x[:-1], 0.8) for x in rng.standard_t(2, (4000, 31))]
    assert 0.79 <= np.mean(hits) <= 0.84  # at least the target whatever the tails, at most 1/(k + 1) more


def test_qis_beats_the_sample_and_is_well_formed():
    rng = np.random.default_rng(0)
    for n, p in ((120, 60), (60, 120), (250, 4)):
        true = np.diag(np.linspace(0.5, 3, p))
        x = rng.normal(size=(n, p)) @ np.sqrt(true)
        s, q = np.cov(x, rowvar=False), qis(x)
        assert np.allclose(q, q.T) and np.linalg.eigvalsh(q).min() > 0
        assert np.trace(q) == pytest.approx(np.trace(s))
        assert np.linalg.norm(q - true) <= np.linalg.norm(s - true) * 1.02
    # the eigenvectors stay the sample's
    v = np.linalg.eigh(s)[1]
    d = v.T @ q @ v
    assert np.allclose(d, np.diag(np.diag(d)), atol=1e-10)


# --------------------------------------------------------------------------- the tree


def _hrp_reference(cov):
    """López de Prado's recursive bisection, written out plainly."""
    order = list(ordering(cov))
    w = np.ones(len(cov))
    todo = [order]

    def var(items):
        c = cov[np.ix_(items, items)]
        z = 1 / np.diag(c)
        z /= z.sum()
        return z @ c @ z

    while todo:
        items = todo.pop()
        if len(items) < 2:
            continue
        left, right = items[:len(items) // 2], items[len(items) // 2:]
        a = 1 - var(left) / (var(left) + var(right))
        w[left] *= a
        w[right] *= 1 - a
        todo += [left, right]
    return w


@pytest.mark.parametrize("n", [2, 3, 5, 8])
def test_schur_dial_joins_hrp_and_minimum_variance(n):
    cov = _spd(n, n)
    assert np.allclose(schur_weights(cov, 0.0), _hrp_reference(cov))
    mv = np.linalg.solve(cov, np.ones(n))
    assert np.allclose(schur_weights(cov, 1.0), mv / mv.sum())
    half = schur_weights(cov, 0.5)
    assert half.sum() == pytest.approx(1) and np.isfinite(half).all()


# --------------------------------------------------------------------------- the causal graph


def test_causal_order_and_covariance_are_recovered():
    rng = np.random.default_rng(0)
    e = rng.laplace(size=(6000, 3))
    a = e[:, 2]
    b = 0.8 * a + e[:, 0]
    c = 0.7 * b - 0.4 * a + e[:, 1]
    x = np.column_stack([c, a, b])
    assert causal_order(x) == [1, 2, 0]
    cov, links, lagged, *_ = graph(x, 2.5)
    assert links[2, 1] == pytest.approx(0.8, abs=0.05) and links[0, 2] == pytest.approx(0.7, abs=0.05)
    assert links[1].tolist() == [0, 0, 0] and np.abs(lagged).max() < 0.06
    assert np.allclose(cov, np.cov(x, rowvar=False), rtol=0.05, atol=0.05)


# --------------------------------------------------------------------------- goals


def test_plan_matches_the_closed_form_and_beats_every_fixed_mix():
    from scipy.stats import norm

    m, v = np.array([0.02, 0.05, 0.07]), np.array([0.02, 0.10, 0.20])
    # one year, no contributions: P(W >= G) = N((m - log(G / W0)) / v), and the plan takes the best
    _, _, chance, fixed = plan(m, v, 100.0, 0.0, 110.0, 1)
    exact = norm.cdf((m - math.log(1.1)) / v)
    assert np.allclose(fixed, exact, atol=2e-3) and chance == pytest.approx(exact.max(), abs=2e-3)
    # five years of one mix: still lognormal
    _, _, chance, fixed = plan(m, v, 100.0, 0.0, 140.0, 5)
    exact = norm.cdf((5 * m - math.log(1.4)) / (v * math.sqrt(5)))
    assert np.allclose(fixed[1:], exact[1:], atol=0.01) and chance > fixed.max()


def test_goal_planner(ws, market):
    r = run_method("goals", _config(), ws, {"horizon": 6, "simulations": 2000}, market=market)
    s = r.strategies
    assert s["Goal planner"]["chance"] >= s["Best fixed mix"]["chance"] - 0.02
    assert s["Goal planner"]["chance"] == pytest.approx(s["Goal planner"]["chance_in_model"], abs=0.08)
    assert r.headline["unit"] == "points of probability" and len(r.growth) == 7
    easy = run_method("goals", _config(), ws, {"goal": 1000, "horizon": 3, "simulations": 500}, market=market)
    assert easy.strategies["Goal planner"]["chance"] == 1
    hard = run_method("goals", _config(), ws, {"goal": 1e12, "horizon": 3, "simulations": 500}, market=market)
    assert hard.strategies["Goal planner"]["chance"] == 0
    with pytest.raises(InputError, match="starting amount"):
        run_method("goals", _config(), ws, {"initial": 0}, market=market)


# --------------------------------------------------------------------------- reference, audit


def test_reference_keeps_its_budget(ws, market):
    tight = run_method("reference", _config(), ws, {"active_risk": 0.005}, {"SPY": 0.6, "AGG": 0.4}, market=market)
    wide = run_method("reference", _config(), ws, {"active_risk": 0.05}, {"SPY": 0.6, "AGG": 0.4}, market=market)
    assert tight.gain["tracking_error"] < 0.01 < wide.gain["tracking_error"] < 0.08
    t = tight.tables["attribution"].set_index("asset")
    assert t["reference"].to_dict() == {"SPY": 0.6, "AGG": 0.4, "GLD": 0.0}
    assert t["active"].sum() == pytest.approx(0, abs=1e-6) and t["active_risk"].sum() <= 0.0051


def test_overfitting_probability_against_a_plain_version():
    rng = np.random.default_rng(3)
    x = rng.normal(0, 0.01, (600, 8))
    pbo, ranks = overfitting_probability(x, 6)
    parts = np.array_split(np.arange(600), 6)
    slow = []
    for pick in itertools.combinations(range(6), 3):
        i = np.concatenate([parts[k] for k in pick])
        o = np.concatenate([parts[k] for k in range(6) if k not in pick])
        best = np.argmax(x[i].mean(0) / x[i].std(0))
        sr = x[o].mean(0) / x[o].std(0)
        slow.append((sr < sr[best]).sum() / 7)
    assert len(ranks) == 20 and np.allclose(ranks, slow) and pbo == pytest.approx(np.mean(np.array(slow) <= 0.5))
    noise = np.mean([overfitting_probability(rng.normal(0, 0.01, (500, 10)), 8)[0] for _ in range(30)])
    assert 0.35 < noise < 0.7
    x[:, 5] += 0.004  # one strategy that is truly better
    assert overfitting_probability(x, 6)[0] == 0


def test_audit_reuses_results(ws, market):
    results = {k: run_method(k, _config(), ws, market=market) for k in ("costs", "shrinkage", "hrp")}
    r = run_method("audit", _config(), ws, market=market, results=results)
    names = set(r.tables["strategies"]["strategy"])
    assert all(n.endswith(tuple(f"({METHODS[k].title})" for k in results)) for n in names)
    assert r.settings["strategies_tried"] == len(names) and any("Not audited" in n for n in r.notes)
    with pytest.raises(InputError, match="at least three strategies"):
        run_method("audit", _config(), ws, market=market, results={})


def test_new_settings_are_checked():
    assert ORDER[6:] == tuple(NEW)
    assert make_settings("entropy", {"views": "SPY:0.08,AGG:0.04"}).views == {"SPY": 0.08, "AGG": 0.04}
    assert make_settings("goals", {"goal": "500000"}).goal == 500000 and make_settings("goals", {"goal": "none"}).goal is None
    for key, bad in (("conformal", {"coverage": 1.0}), ("hrp", {"dial": 2}), ("goals", {"horizon": 90}),
                     ("audit", {"blocks": 30}), ("reference", {"active_risk": 0})):
        with pytest.raises(InputError, match="between"):
            make_settings(key, bad)
