"""Reference portfolios, chosen points on the frontier, risk analytics and chart helpers."""

import numpy as np
import pandas as pd
import pytest

from efrontier import Constraints, MarketInputs, compute_frontier
from efrontier.analytics import (
    analyse,
    diversification_ratio,
    drawdowns,
    effective_n,
    growth,
    history_metrics,
    parametric_var,
    risk_contributions,
)
from efrontier.errors import InfeasibleError, InputError
from efrontier.model import Portfolio
from efrontier.optimize.portfolios import (
    at_return,
    at_volatility,
    inverse_volatility,
    max_diversification,
    max_utility,
    reference_portfolios,
    risk_parity,
)


def test_risk_parity_equalises_contributions(inputs6):
    w = risk_parity(inputs6)
    rc = risk_contributions(w, inputs6.cov)
    assert np.allclose(rc, 1 / 6, atol=1e-9) and np.isclose(w.sum(), 1) and (w > 0).all()


def test_constant_correlation_makes_three_references_coincide():
    vol = np.array([0.05, 0.10, 0.20, 0.30])
    corr = np.full((4, 4), 0.3) + 0.7 * np.eye(4)
    inputs = MarketInputs.from_vol_corr(["A", "B", "C", "D"], [0.03, 0.05, 0.07, 0.09], vol, corr)
    iv = inverse_volatility(inputs)
    assert np.allclose(risk_parity(inputs), iv, atol=1e-8)
    assert np.allclose(max_diversification(inputs), iv, atol=1e-5)


def test_max_diversification_has_the_highest_ratio(inputs6):
    refs = reference_portfolios(inputs6, rf=0.02)
    ratios = {k: diversification_ratio(r.portfolio.weights, inputs6) for k, r in refs.items()}
    assert max(ratios, key=ratios.get) == "max_diversification"
    assert all(r.within_constraints for r in refs.values())


def test_references_flag_broken_limits(inputs6):
    with pytest.raises(InputError, match="upper bounds sum"):
        Constraints.long_only(inputs6.assets, max_weight=0.1)  # 6 x 10% cannot hold 100%
    loose = Constraints.build(inputs6.assets, bounds={"A0": (0.0, 0.05)})
    refs = reference_portfolios(inputs6, loose)
    assert refs["equal_weight"].within_constraints is False  # 1/6 > 5%
    assert refs["max_diversification"].within_constraints is True


def test_points_chosen_on_the_frontier_agree(inputs6):
    c = Constraints.long_only(inputs6.assets)
    f = compute_frontier(inputs6, c, risk_free_rate=0.02, n_points=40)
    mid = f.efficient[20]
    by_ret = at_return(inputs6, c, mid.expected_return, 0.02)
    by_vol = at_volatility(inputs6, c, mid.volatility, 0.02)
    assert np.isclose(by_ret.volatility, mid.volatility, atol=1e-6)
    assert np.isclose(by_vol.expected_return, mid.expected_return, atol=1e-5)
    with pytest.raises(InfeasibleError):
        at_volatility(inputs6, c, f.gmv.volatility * 0.5)
    rets = [max_utility(inputs6, c, ra).expected_return for ra in (1, 4, 16, 64)]
    assert all(a >= b - 1e-9 for a, b in zip(rets, rets[1:]))  # more risk aversion, lower return
    assert np.isclose(max_utility(inputs6, c, 1e6).volatility, f.gmv.volatility, rtol=1e-3)


def test_analytics_formulas(inputs3):
    w = np.array([0.5, 0.3, 0.2])
    p = Portfolio.from_weights(w, inputs3, 0.01, "mix")
    a = analyse(p, inputs3)
    assert np.isclose(sum(a.risk_contributions.values()), 1.0)
    assert np.isclose(a.effective_n, 1 / np.sum(w**2)) and np.isclose(effective_n(w), a.effective_n)
    assert np.isclose(a.diversification_ratio, (w @ inputs3.vol) / p.volatility)
    var, es = parametric_var(p.expected_return, p.volatility)
    assert np.isclose(var, 1.6448536 * p.volatility - p.expected_return, atol=1e-6) and es > var
    assert a.history == {}


def test_history_metrics_on_a_known_path():
    idx = pd.date_range("2024-01-31", periods=4, freq="ME")
    r = pd.Series([0.10, -0.20, 0.05, 0.10], idx)
    g = growth(r)
    assert len(g) == 5 and g.iloc[0] == 1.0 and np.isclose(g.iloc[-1], 1.1 * 0.8 * 1.05 * 1.1)
    dd = drawdowns(g)
    assert np.isclose(dd.min(), -0.20)
    h = history_metrics(r, 12, rf=0.0)
    assert np.isclose(h["max_drawdown"], -0.20) and h["periods"] == 4
    assert np.isclose(h["realised_cagr"], g.iloc[-1] ** 3 - 1)
    assert h["worst_period"] == -0.20 and h["best_period"] == 0.10


# --------------------------------------------------------------------------- chart helpers


def test_coincident_portfolios_are_folded(inputs3):
    from efrontier.plotting import Marked, merge_coincident

    p = Portfolio.from_weights([0.5, 0.3, 0.2], inputs3)
    q = Portfolio.from_weights([0.2, 0.3, 0.5], inputs3)
    merged = merge_coincident([Marked("inverse_volatility", "Inverse volatility", p),
                               Marked("risk_parity", "Risk parity", p),
                               Marked("equal_weight", "Equal weight", q),
                               Marked("selected", "Selected", p)])
    assert [m.name for m in merged] == ["Inverse volatility = Risk parity", "Equal weight", "Selected"]


def test_log_ticks_and_folding():
    from efrontier.plotting import fold_columns, log_ticks

    assert log_ticks(0.8, 3.5) == [1.0, 1.5, 2.0, 3.0]
    assert log_ticks(0.5, 60)[0] <= 1 and len(log_ticks(0.5, 60)) <= 7
    labels, m = fold_columns([f"A{i}" for i in range(10)], np.eye(10)[:3] + 0.01)
    assert len(labels) == 8 and labels[-1].startswith("Other (") and m.shape == (3, 8)
    assert np.allclose(m.sum(axis=1), (np.eye(10)[:3] + 0.01).sum(axis=1))
