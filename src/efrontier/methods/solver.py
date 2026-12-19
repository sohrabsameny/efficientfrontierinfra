"""A mean-variance problem with the run's limits and an optional charge for trading, compiled once.

maximise  mu'w - (gamma / 2) w' Sigma w - sum_i c_i |w_i - w0_i|

subject to the budget, the per-asset bounds and the group limits. With ``c = 0`` it is the plain
mean-variance problem; with ``mu = 0`` it is the minimum-variance problem with a trading charge.
"""

from __future__ import annotations

import warnings

import numpy as np

from ..model import Constraints
from ..optimize.qp import _cvxpy


def _factor(cov: np.ndarray) -> np.ndarray:
    vals, vecs = np.linalg.eigh((cov + cov.T) / 2.0)
    return vecs * np.sqrt(np.clip(vals, 0.0, None))


class MeanVariance:
    def __init__(self, constraints: Constraints):
        cp = _cvxpy()
        self.cp = cp
        self.constraints = constraints
        n = len(constraints.assets)
        self.n = n
        self.w = cp.Variable(n)
        self.t = cp.Variable(n, nonneg=True)
        self.mu = cp.Parameter(n)
        self.f = cp.Parameter((n, n))
        self.w0 = cp.Parameter(n)
        self.c = cp.Parameter(n, nonneg=True)
        cons = [cp.sum(self.w) == 1, self.t >= self.w - self.w0, self.t >= self.w0 - self.w]
        lo, hi = constraints.lower, constraints.upper
        li, ui = np.flatnonzero(np.isfinite(lo)), np.flatnonzero(np.isfinite(hi))
        if li.size:
            cons.append(self.w[li] >= lo[li])
        if ui.size:
            cons.append(self.w[ui] <= hi[ui])
        for g in constraints.groups:
            total = cp.sum(self.w[constraints.group_index(g)])
            if g.min is not None:
                cons.append(total >= g.min)
            if g.max is not None:
                cons.append(total <= g.max)
        objective = self.mu @ self.w - cp.sum_squares(self.f.T @ self.w) - self.c @ self.t
        self.problem = cp.Problem(cp.Maximize(objective), cons)

    def solve(self, mu: np.ndarray, cov: np.ndarray, gamma: float, w0: np.ndarray | None = None,
              charge: np.ndarray | None = None) -> np.ndarray | None:
        """The optimal weights, or None when no solver finds them."""
        self.mu.value = np.asarray(mu, dtype=float)
        self.f.value = _factor(np.asarray(cov, dtype=float)) * np.sqrt(max(gamma, 1e-12) / 2.0)
        self.w0.value = np.zeros(self.n) if w0 is None else np.asarray(w0, dtype=float)
        self.c.value = np.zeros(self.n) if charge is None else np.asarray(charge, dtype=float)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.problem.solve(warm_start=True)
        except Exception:  # noqa: BLE001 - any solver failure means "no answer here"
            return None
        if self.problem.status not in (self.cp.OPTIMAL, self.cp.OPTIMAL_INACCURATE) or self.w.value is None:
            return None
        w = np.asarray(self.w.value, dtype=float)
        w[np.abs(w) < 1e-9] = 0.0
        return w / w.sum() if abs(w.sum() - 1.0) > 1e-6 and w.sum() > 0 else w
