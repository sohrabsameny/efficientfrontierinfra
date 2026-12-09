"""Frontier engines: closed form, constrained QP, tangency and their agreement."""

import numpy as np
import pytest

from efrontier import Constraints, GroupConstraint, MarketInputs, compute_frontier
from efrontier.errors import InfeasibleError, InputError
from efrontier.optimize import frontier_constants, random_portfolios


def test_two_asset_closed_form(inputs3):
    # With two assets the frontier is the curve w*a + (1-w)*b; check vol at given returns.
    m = inputs3.subset(["Bonds", "Stocks"])
    res = compute_frontier(m, Constraints.unconstrained(m.assets), n_points=50)
    s1, s2 = m.vol
    rho = m.corr[0, 1]
    for p in res.efficient:
        w = (p.expected_return - m.mu[1]) / (m.mu[0] - m.mu[1])
        var = w**2 * s1**2 + (1 - w) ** 2 * s2**2 + 2 * w * (1 - w) * rho * s1 * s2
        assert p.volatility == pytest.approx(np.sqrt(var), rel=1e-10)
        assert p.weights == pytest.approx([w, 1 - w], abs=1e-10)


def test_analytic_gmv_and_tangency(inputs6):
    rf = 0.02
    res = compute_frontier(inputs6, Constraints.unconstrained(inputs6.assets), risk_free_rate=rf)
    k = frontier_constants(inputs6)
    inv = np.linalg.inv(inputs6.cov)
    ones = np.ones(inputs6.n)
    assert res.engine == "analytic"
    assert res.gmv.weights == pytest.approx(inv @ ones / (ones @ inv @ ones), abs=1e-10)
    assert res.gmv.volatility == pytest.approx(1 / np.sqrt(k.a), rel=1e-12)
    w_t = inv @ (inputs6.mu - rf) / (ones @ inv @ (inputs6.mu - rf))
    assert res.tangency.weights == pytest.approx(w_t, abs=1e-10)
    assert res.tangency.sharpe == pytest.approx(np.sqrt(k.c - 2 * k.b * rf + k.a * rf**2), rel=1e-10)
    # every frontier portfolio is fully invested, consistent and efficient
    for p in res.efficient:
        assert p.weights.sum() == pytest.approx(1.0, abs=1e-12)
        assert p.volatility == pytest.approx(np.sqrt(p.weights @ inputs6.cov @ p.weights), rel=1e-10)
        assert p.expected_return >= res.gmv.expected_return - 1e-12
    assert all(p.expected_return <= res.gmv.expected_return + 1e-12 for p in res.inefficient)


def test_qp_matches_analytic_when_unconstrained(inputs6):
    free = Constraints.unconstrained(inputs6.assets)
    qp = compute_frontier(inputs6, free, risk_free_rate=0.02, n_points=30, engine="qp")
    an = compute_frontier(inputs6, free, risk_free_rate=0.02, n_points=30, engine="analytic")
    k = frontier_constants(inputs6)
    assert qp.engine == "qp"
    for p in qp.efficient:
        assert p.volatility == pytest.approx(float(k.volatility(p.expected_return)), rel=1e-6)
    assert qp.gmv.weights == pytest.approx(an.gmv.weights, abs=1e-6)
    assert qp.tangency.sharpe == pytest.approx(an.tangency.sharpe, rel=1e-6)


def test_long_only_is_default_and_feasible(inputs6):
    res = compute_frontier(inputs6, risk_free_rate=0.02, n_points=60)
    assert res.engine == "qp"
    assert res.info["max_constraint_violation"] < 1e-8
    k = frontier_constants(inputs6)
    for p in res.efficient:
        assert p.weights.min() >= -1e-9
        assert p.weights.sum() == pytest.approx(1.0, abs=1e-9)
        # the long-only frontier can never beat the unconstrained one
        assert p.volatility >= float(k.volatility(p.expected_return)) - 1e-7
    # the top end is 100% in the highest-return asset
    best = int(np.argmax(inputs6.mu))
    assert res.max_return.weights[best] == pytest.approx(1.0, abs=1e-6)
    assert res.efficient[-1].expected_return == pytest.approx(inputs6.mu.max(), abs=1e-6)
    # returns increase along the efficient branch, volatility too
    rets = [p.expected_return for p in res.efficient]
    vols = [p.volatility for p in res.efficient]
    assert np.all(np.diff(rets) > 0)
    assert np.all(np.diff(vols) > -1e-9)


def test_long_only_tangency_is_max_sharpe(inputs6):
    rf = 0.03
    res = compute_frontier(inputs6, risk_free_rate=rf, n_points=400)
    grid_best = max(p.sharpe for p in res.efficient)
    assert res.tangency.sharpe >= grid_best - 1e-9
    assert res.tangency.sharpe == pytest.approx(grid_best, rel=1e-3)
    assert res.tangency.weights.min() >= -1e-9


def test_bounds_and_groups_respected(inputs6):
    groups = [GroupConstraint("first_two", ("A0", "A1"), max=0.3), GroupConstraint("last", ("A5",), min=0.1)]
    cons = Constraints.build(inputs6.assets, bounds={"A2": (0.05, 0.4)}, groups=groups)
    res = compute_frontier(inputs6, cons, risk_free_rate=0.02, n_points=40)
    for p in res.efficient + res.inefficient + [res.tangency]:
        assert cons.max_violation(p.weights) < 1e-7
        assert p.weights[:2].sum() <= 0.3 + 1e-7
        assert p.weights[5] >= 0.1 - 1e-7
        assert 0.05 - 1e-7 <= p.weights[2] <= 0.4 + 1e-7


def test_short_selling_with_bounds(inputs6):
    cons = Constraints.build(inputs6.assets, short_selling=True, default_bounds=(-0.5, 1.5))
    res = compute_frontier(inputs6, cons, risk_free_rate=0.02, n_points=30)
    assert res.engine == "qp"
    assert any(p.weights.min() < -1e-4 for p in res.efficient)
    assert all(p.weights.min() >= -0.5 - 1e-7 for p in res.efficient)


def test_infeasible_constraints_raise(inputs6):
    with pytest.raises(InputError):
        Constraints.build(inputs6.assets, default_bounds=(0.0, 0.1))  # caps sum to 0.6 < 1
    cons = Constraints.build(
        inputs6.assets, groups=[GroupConstraint("a", ("A0",), min=0.7), GroupConstraint("b", ("A1",), min=0.7)]
    )
    with pytest.raises(InfeasibleError):
        compute_frontier(inputs6, cons)


def test_tangency_absent_when_rf_too_high(inputs3):
    res = compute_frontier(inputs3, risk_free_rate=0.5)
    assert res.tangency is None
    assert any("risk-free" in w for w in res.warnings)
    res_free = compute_frontier(inputs3, Constraints.unconstrained(inputs3.assets), risk_free_rate=0.5)
    assert res_free.tangency is None


def test_degenerate_equal_returns():
    m = MarketInputs.from_vol_corr(["a", "b"], [0.05, 0.05], [0.1, 0.2])
    res = compute_frontier(m, Constraints.unconstrained(m.assets))
    assert len(res.efficient) == 1
    res_lo = compute_frontier(m)
    assert res_lo.efficient[0].expected_return == pytest.approx(0.05)


def test_singular_covariance():
    # two identical assets: closed form impossible, QP still works
    m = MarketInputs.from_vol_corr(["a", "b", "c"], [0.05, 0.05, 0.08], [0.1, 0.1, 0.2],
                                   [[1, 1, 0.2], [1, 1, 0.2], [0.2, 0.2, 1]])
    with pytest.raises(InputError):
        compute_frontier(m, Constraints.unconstrained(m.assets), engine="analytic")
    res = compute_frontier(m)
    assert res.gmv.volatility > 0
    with pytest.raises(InputError):
        compute_frontier(m, engine="analytic")  # long-only constraints are not budget-only


def test_input_validation():
    with pytest.raises(InputError):
        MarketInputs(("a", "a"), [0.1, 0.2], np.eye(2))
    with pytest.raises(InputError):
        MarketInputs(("a", "b"), [0.1, 0.2], [[1.0, 2.0], [2.0, 1.0]])  # not PSD
    with pytest.raises(InputError):
        MarketInputs.from_vol_corr(["a", "b"], [0.1, 0.2], [0.1, 0.2], [[1, 1.2], [1.2, 1]])


def test_random_portfolios_feasible(inputs6):
    cons = Constraints.build(inputs6.assets, default_bounds=(0, 0.5))
    cloud = random_portfolios(inputs6, cons, n=500)
    assert 0 < len(cloud) <= 500
    res = compute_frontier(inputs6, cons, n_points=60)
    # every random portfolio lies on or to the right of the frontier at its return
    from scipy.interpolate import interp1d

    rets = np.array([p.expected_return for p in res.efficient + res.inefficient])
    vols = np.array([p.volatility for p in res.efficient + res.inefficient])
    order = np.argsort(rets)
    f = interp1d(rets[order], vols[order], bounds_error=False, fill_value=np.inf)
    assert np.all(cloud[:, 0] >= f(cloud[:, 1]) - 2e-3)
    assert len(random_portfolios(inputs6, Constraints.unconstrained(inputs6.assets))) == 0
