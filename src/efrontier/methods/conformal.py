"""Conformal robust optimisation: the size of the worst case is set by past forecast errors.

A robust portfolio maximises its return in the worst case over a set of plausible outcomes. Here the
set is an ellipsoid around next month's forecast, {y : (y - m)' S^-1 (y - m) <= q^2}, so the worst case
of a portfolio is m'w - q sqrt(w'Sw). The question is q.

* **Conformal** (split conformal prediction, as in Chenreddy and Delage, 2024, without their
  end-to-end training): the score of a past month is the distance sqrt((y - m)'S^-1(y - m)) between what
  happened and what was forecast at the time. q is the ceil((k + 1) coverage) / k quantile of the last
  ``calibration_months`` scores. It makes no assumption about the distribution, only that months are
  exchangeable, which markets bend.
* **Normal theory** (the benchmark): q from the chi-square distribution, right if returns were normal
  and the estimates exact.
* **Forecast.** m and S are the trailing mean and the Ledoit-Wolf covariance of ``lookback_days``.

The coverage table is the point: how often the outcome fell inside each set, against the target.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.stats import chi2

from ..i18n import N_, msg, number
from ..optimize.qp import _cvxpy
from .common import MarketData, MethodResult, decision_dates, policy_result, shrunk_covariance, weights_table
from .solver import MeanVariance, _factor

KEY = "conformal"
TITLE = N_("Conformal robust optimisation")
HORIZON = 21


@dataclass
class ConformalSettings:
    coverage: float = 0.8
    calibration_months: int = 60
    min_train_months: int = 24
    lookback_days: int = 252
    risk_aversion: float = 5.0
    cost_bp: float = 10.0
    years: float = 12.0


def conformal_radius(scores, coverage: float) -> float:
    """The split-conformal quantile: the ceil((k + 1) coverage)-th smallest of k scores (the largest if beyond)."""
    s = np.sort(np.asarray(scores, dtype=float))
    return float(s[min(math.ceil((len(s) + 1) * coverage), len(s)) - 1])


class Robust:
    """max m'w - |F'w| (F carries the radius) within the run's limits."""

    def __init__(self, constraints):
        cp = _cvxpy()
        self.inner = MeanVariance(constraints)  # reuse its variable and limits
        n = self.inner.n
        self.cp, self.mu, self.f = cp, cp.Parameter(n), cp.Parameter((n, n))
        w = self.inner.w
        self.problem = cp.Problem(cp.Maximize(self.mu @ w - cp.norm(self.f.T @ w, 2)), self._limits(w, constraints))

    def _limits(self, w, constraints):
        cp = self.cp
        cons = [cp.sum(w) == 1]
        for i, (lo, hi) in enumerate(zip(constraints.lower, constraints.upper)):
            cons += [w[i] >= lo] if np.isfinite(lo) else []
            cons += [w[i] <= hi] if np.isfinite(hi) else []
        for g in constraints.groups:
            total = cp.sum(w[constraints.group_index(g)])
            cons += [total >= g.min] if g.min is not None else []
            cons += [total <= g.max] if g.max is not None else []
        return cons

    def solve(self, mu: np.ndarray, cov: np.ndarray, radius: float) -> np.ndarray | None:
        self.mu.value, self.f.value = mu, radius * _factor(cov)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.problem.solve()
        except Exception:  # noqa: BLE001 - any solver failure means "no answer here"
            return None
        w = self.inner.w.value
        if w is None or self.problem.status not in (self.cp.OPTIMAL, self.cp.OPTIMAL_INACCURATE):
            return None
        w = np.where(np.abs(w) < 1e-9, 0.0, w)
        return w / w.sum()


def run(market: MarketData, settings: ConformalSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or ConformalSettings()
    assets = list(market.assets)
    n = len(assets)
    r = market.returns.to_numpy(dtype=float)
    pos = {d: i for i, d in enumerate(market.returns.index)}
    prices = market.prices
    dates = decision_dates(market, max(s.lookback_days, 2 * n, 60), TITLE, s.min_train_months + 12)
    forecasts, scores = [], []
    for k, d in enumerate(dates):
        window = r[pos[d] + 1 - s.lookback_days:pos[d] + 1]
        forecasts.append((window.mean(axis=0) * HORIZON, shrunk_covariance(window) * HORIZON))
        if k:
            y = prices.loc[d].to_numpy(dtype=float) / prices.loc[dates[k - 1]].to_numpy(dtype=float) - 1.0
            m, c = forecasts[k - 1]
            scores.append(math.sqrt(max(float((y - m) @ np.linalg.pinv(c) @ (y - m)), 0.0)))  # known at date k
    normal = math.sqrt(chi2.ppf(s.coverage, n))
    robust, plain = Robust(market.constraints), MeanVariance(market.constraints)
    names = (N_("Conformal set"), N_("Normal-theory set"), N_("No protection"))
    decisions = {k: {} for k in names}
    last = {k: np.full(n, 1.0 / n) for k in names}
    rows = []
    for k in range(s.min_train_months, len(dates)):
        m, c = forecasts[k]
        q = conformal_radius(scores[max(0, k - s.calibration_months):k], s.coverage)
        for name, w in ((names[0], robust.solve(m, c, q)), (names[1], robust.solve(m, c, normal)),
                        (names[2], plain.solve(m, c, s.risk_aversion))):
            last[name] = last[name] if w is None else w
            decisions[name][dates[k]] = last[name]
        rows.append({"date": dates[k], "radius": q, "normal": normal, "next": scores[k] if k < len(scores) else None})
    radii = pd.DataFrame(rows)
    seen = radii.dropna(subset=["next"])
    coverage = pd.DataFrame({
        "set": [names[0], names[1]], "target": s.coverage,
        "covered": [float((seen["next"] <= seen["radius"]).mean()), float((seen["next"] <= seen["normal"]).mean())],
        "average_radius": [float(seen["radius"].mean()), normal], "months": len(seen)})
    a, b = coverage["covered"]
    return policy_result(
        KEY, TITLE, market, asdict(s), decisions, names[0], names[1], 1, msg("Growth over the normal-theory set"),
        msg("the conformal set held {conformal} of months and the normal one {normal}, against a target of {target}",
            conformal=number(a, ".0%"), normal=number(b, ".0%"), target=number(s.coverage, ".0%")),
        s.cost_bp, tables={"coverage": coverage, "weights": weights_table(assets, market.names, last)},
        extras={"radii": radii.set_index("date")})
