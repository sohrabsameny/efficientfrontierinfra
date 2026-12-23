"""Reference portfolio and total portfolio approach: one benchmark, one budget of active risk.

Funds such as CPP Investments and NZ Super state their risk appetite as a simple portfolio anyone could
hold, and judge every active position together by what it adds to that reference, instead of filling
fixed buckets. Here:

* **Reference.** The base portfolio, rebalanced monthly: the choice you would make with no view at all.
* **Total portfolio.** Each month, the highest expected return after trading costs with (1) a tracking
  error against the reference of at most ``active_risk`` a year and (2) no more total volatility than the
  reference. All positions compete for the one budget.
* **Expected returns** are trailing means, a plain signal on purpose; the covariance is Ledoit-Wolf's.

The attribution table shows which assets the active risk was spent on and what each returned. The
published gap in favour of such funds (1.3 points a year in one peer study that flags its own data)
comes largely from governance and private assets, which no page can copy.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from ..i18n import N_, msg, number
from ..optimize.qp import _cvxpy
from .common import (
    MarketData, MethodResult, base_vector, costs_vector, decision_dates, per_year, policy_result, shrunk_covariance,
    tidy)
from .solver import _factor

KEY = "reference"
TITLE = N_("Reference and total portfolio")
HORIZON = 21


@dataclass
class ReferenceSettings:
    active_risk: float = 0.03
    lookback_days: int = 252
    cost_bp: float = 10.0
    years: float = 10.0


class ActiveBudget:
    def __init__(self, constraints, reference: np.ndarray, costs: np.ndarray):
        cp = _cvxpy()
        n = len(reference)
        self.cp, self.w = cp, cp.Variable(n)
        self.mu, self.f, self.w0 = cp.Parameter(n), cp.Parameter((n, n)), cp.Parameter(n)
        self.te, self.vol = cp.Parameter(nonneg=True), cp.Parameter(nonneg=True)
        cons = [cp.sum(self.w) == 1, cp.norm(self.f.T @ (self.w - reference), 2) <= self.te,
                cp.norm(self.f.T @ self.w, 2) <= self.vol]
        for i, (lo, hi) in enumerate(zip(constraints.lower, constraints.upper)):
            cons += [self.w[i] >= lo] if np.isfinite(lo) else []
            cons += [self.w[i] <= hi] if np.isfinite(hi) else []
        for g in constraints.groups:
            total = cp.sum(self.w[constraints.group_index(g)])
            cons += [total >= g.min] if g.min is not None else []
            cons += [total <= g.max] if g.max is not None else []
        self.problem = cp.Problem(cp.Maximize(self.mu @ self.w - costs @ cp.abs(self.w - self.w0)), cons)

    def solve(self, mu, cov, te, vol, w0) -> np.ndarray | None:
        self.mu.value, self.f.value, self.w0.value = mu, _factor(cov) * 100.0, w0  # percent: better scaled
        self.te.value, self.vol.value = te * 100.0, vol * 100.0 * (1 + 1e-6)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.problem.solve()
        except Exception:  # noqa: BLE001 - any solver failure means "no answer here"
            return None
        if self.w.value is None or self.problem.status not in (self.cp.OPTIMAL, self.cp.OPTIMAL_INACCURATE):
            return None
        w = np.where(np.abs(self.w.value) < 1e-9, 0.0, self.w.value)
        return w / w.sum()


def run(market: MarketData, settings: ReferenceSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or ReferenceSettings()
    assets = list(market.assets)
    r = market.returns.to_numpy(dtype=float)
    pos = {d: i for i, d in enumerate(market.returns.index)}
    dates = decision_dates(market, max(s.lookback_days, 30), TITLE)
    ref = base_vector(market, weights)
    solver = ActiveBudget(market.constraints, ref, costs_vector(assets, s.cost_bp))
    main, bench = N_("Total portfolio"), N_("Reference portfolio")
    decisions = {main: {}, bench: {}}
    w, active, spent, unsolved = ref, [], [], 0
    for k, d in enumerate(dates):
        window = r[pos[d] + 1 - s.lookback_days:pos[d] + 1]
        cov = shrunk_covariance(window) * HORIZON
        new = solver.solve(window.mean(axis=0) * HORIZON, cov, s.active_risk * math.sqrt(HORIZON / 252.0),
                           math.sqrt(max(ref @ cov @ ref, 0.0)), w)
        unsolved += new is None
        w = ref if new is None else new
        decisions[main][d], decisions[bench][d] = w, ref
        tilt = w - ref
        te = math.sqrt(max(tilt @ cov @ tilt, 0.0))
        spent.append(tilt * (cov @ tilt) / te if te > 1e-9 else np.zeros(len(ref)))
        stop = pos[dates[k + 1]] + 1 if k + 1 < len(dates) else len(r)
        active.append(tilt * (np.prod(1 + r[pos[d] + 1:stop], axis=0) - 1.0))
    years = max((len(r) - pos[dates[0]] - 1) / per_year(market.returns.index), 1e-9)
    table = pd.DataFrame({
        "asset": assets, "name": [market.names.get(a, a) for a in assets], "reference": tidy(ref), "now": tidy(w),
        "active": tidy(w - ref),
        "active_risk": np.mean(spent, axis=0) * math.sqrt(252.0 / HORIZON), "added": np.sum(active, axis=0) / years})
    notes = [msg("In {n} months no mix met the budget and the limits; the reference was held.",
                 n=unsolved)] if unsolved else []
    out = policy_result(KEY, TITLE, market, {**asdict(s), "base_weights": dict(zip(assets, map(float, ref)))}, decisions,
                        main, bench, 1, msg("Growth over the reference portfolio"), "", s.cost_bp,
                        tables={"attribution": table}, notes=notes)
    te = out.gain.get("tracking_error")
    out.headline["detail"] = msg("active risk {risk} a year against a budget of {budget}; volatility {volatility} "
                                 "against {base}", risk=number(te or 0, ".1%"), budget=number(s.active_risk, ".1%"),
                                 volatility=number(out.strategies[main].get("volatility") or 0, ".1%"),
                                 base=number(out.strategies[bench].get("volatility") or 0, ".1%"))
    return out
