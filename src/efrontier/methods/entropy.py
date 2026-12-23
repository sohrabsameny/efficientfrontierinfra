"""Entropy pooling with mean-CVaR optimisation: views reweight history, then the tail sets the risk.

Entropy pooling (Meucci, 2008) keeps every past scenario and changes only its probability. Views are
constraints on the probability-weighted moments; the posterior is the set of probabilities closest to
the prior in relative entropy that meets them.

* **Scenarios.** One-month returns of all assets together, sampled every fifth day of the last
  ``lookback_days``; the prior gives recent ones more weight (half-life ``halflife_days``).
* **Views in the backtest.** The assets rank by expected return as they rank by their return over the
  last 12 months without the latest one: a momentum ordering, known at the time.
* **Your views** (``views``, expected returns a year) are not backtested, since they are today's; they
  give the allocation for today in the table.
* **Confidence** c mixes the two: (1 - c) prior + c posterior.
* **Portfolio.** Highest mean minus ``cvar_aversion`` times CVaR at ``cvar_level``, within the run's limits.
  The benchmark solves the same problem on the prior: no views.
"""

from __future__ import annotations

import warnings
from dataclasses import asdict, dataclass

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

from ..errors import InputError
from ..i18n import N_, listing, msg, number
from ..optimize.qp import _cvxpy
from .common import (
    MarketData, MethodResult, base_vector, clip_to_bounds, decision_dates, policy_result, weights_table)

KEY = "entropy"
TITLE = N_("Entropy pooling and CVaR")
HORIZON = 21
STEP = 5


@dataclass
class EntropySettings:
    lookback_days: int = 756
    halflife_days: int = 252
    view_confidence: float = 0.5
    cvar_level: float = 0.95
    cvar_aversion: float = 0.2
    views: dict | None = None  # your expected returns a year, for today's allocation
    cost_bp: float = 10.0
    years: float = 10.0


def pool(prior: np.ndarray, at_least: np.ndarray | None = None, equal: np.ndarray | None = None) -> np.ndarray:
    """Probabilities closest to ``prior`` with E[column] >= 0 for each column of ``at_least`` and E[column] = 0 for
    each column of ``equal`` (rows are scenarios), through the convex dual."""
    blocks = [b for b in (at_least, equal) if b is not None and b.size]
    if not blocks:
        return prior
    v = np.column_stack(blocks)
    scale = np.where(v.std(axis=0) > 1e-14, v.std(axis=0), 1.0)
    v = v / scale
    free = 0 if at_least is None else at_least.shape[1]
    logp = np.log(prior)

    def dual(lam):
        x = logp + v @ lam
        z = logsumexp(x)
        return z, v.T @ np.exp(x - z)

    bounds = [(0.0, 60.0)] * free + [(-60.0, 60.0)] * (v.shape[1] - free)
    lam = minimize(dual, np.zeros(v.shape[1]), jac=True, bounds=bounds, method="L-BFGS-B",
                   options={"maxiter": 500, "ftol": 1e-14, "gtol": 1e-9}).x
    x = logp + v @ lam
    return np.exp(x - logsumexp(x))


def effective_scenarios(p: np.ndarray) -> float:
    """exp(entropy): how many equally likely scenarios the probabilities amount to."""
    q = p[p > 0]
    return float(np.exp(-(q * np.log(q)).sum()))


class MeanCVaR:
    """max mean'w - aversion * CVaR(w) over weighted scenarios, within the limits; compiled once."""

    def __init__(self, constraints, scenarios: int, level: float, aversion: float):
        cp = _cvxpy()
        n = len(constraints.assets)
        self.cp, self.w = cp, cp.Variable(n)
        self.r, self.p, self.mean = cp.Parameter((scenarios, n)), cp.Parameter(scenarios, nonneg=True), cp.Parameter(n)
        eta, u = cp.Variable(), cp.Variable(scenarios, nonneg=True)
        cons = [cp.sum(self.w) == 1, u >= -self.r @ self.w - eta]
        lo, hi = constraints.lower, constraints.upper
        li, ui = np.flatnonzero(np.isfinite(lo)), np.flatnonzero(np.isfinite(hi))
        cons += [self.w[li] >= lo[li]] if li.size else []
        cons += [self.w[ui] <= hi[ui]] if ui.size else []
        for g in constraints.groups:
            total = cp.sum(self.w[constraints.group_index(g)])
            cons += [total >= g.min] if g.min is not None else []
            cons += [total <= g.max] if g.max is not None else []
        cvar = eta + self.p @ u / (1.0 - level)
        self.problem = cp.Problem(cp.Maximize(self.mean @ self.w - aversion * cvar), cons)

    def solve(self, r: np.ndarray, p: np.ndarray) -> np.ndarray | None:
        self.r.value, self.p.value, self.mean.value = r, p, p @ r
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


def run(market: MarketData, settings: EntropySettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or EntropySettings()
    assets = list(market.assets)
    unknown = [a for a in (s.views or {}) if a not in assets]
    if unknown:
        raise InputError(msg("the views name {names}, not among the assets ({assets})", names=listing(unknown),
                             assets=listing(assets)))
    logs = np.log1p(market.returns.to_numpy(dtype=float))
    cum = np.vstack([np.zeros(len(assets)), np.cumsum(logs, axis=0)])
    pos = {d: i + 1 for i, d in enumerate(market.returns.index)}
    look = max(s.lookback_days, 252)
    dates = decision_dates(market, look, TITLE)
    ends = np.arange(0, look - HORIZON + 1, STEP)[::-1]
    age = np.arange(len(ends))[::-1] * STEP
    prior = 0.5 ** (age / s.halflife_days)
    prior = prior / prior.sum()
    solver = MeanCVaR(market.constraints, len(ends), s.cvar_level, s.cvar_aversion)
    pooled, plain, moved = {}, {}, []
    last = [np.full(len(assets), 1.0 / len(assets))] * 2
    for d in dates:
        i = pos[d]
        r = np.expm1(cum[i - ends] - cum[i - ends - HORIZON])
        order = np.argsort(-(cum[i - HORIZON] - cum[i - 252]))
        steps = r[:, order[:-1]] - r[:, order[1:]]  # each asset at least as good as the next in the ranking
        post = (1.0 - s.view_confidence) * prior + s.view_confidence * pool(prior, at_least=steps)
        for k, (store, p) in enumerate(((pooled, post), (plain, prior))):
            w = solver.solve(r, p)
            last[k] = last[k] if w is None else w
            store[d] = last[k]
        moved.append(0.5 * np.abs(last[0] - last[1]).sum())
    columns = {N_("with momentum views"): last[0], N_("without views"): last[1]}
    notes = []
    if s.views:
        idx = [assets.index(a) for a in s.views]
        target = np.array(list(s.views.values())) / 12.0
        post = pool(prior, equal=r[:, idx] - target)
        reached = post @ r[:, idx]
        if np.abs(reached - target).max() > 2e-4:
            notes.append(msg("Your views lie beyond what any reweighting of these scenarios can give; the closest "
                             "was used."))
        w = solver.solve(r, (1.0 - s.view_confidence) * prior + s.view_confidence * post)
        if w is not None:
            columns[N_("with your views")] = clip_to_bounds(w, market.constraints)
        notes.append(msg("Your views leave {n} of {all} effective scenarios: the fewer, the harder history had to "
                         "bend.", n=number(effective_scenarios(post), ".0f"),
                         all=number(effective_scenarios(prior), ".0f")))
    table = weights_table(assets, market.names, columns)
    return policy_result(
        KEY, TITLE, market, asdict(s),
        {N_("With views"): pooled, N_("Without views"): plain, "Equal weight": dict.fromkeys(dates, base_vector(market, None))},
        "With views", "Without views", 1, msg("Growth over the same optimiser without views"),
        msg("the momentum views move {share} of the portfolio on average", share=number(np.mean(moved), ".0%")),
        s.cost_bp, tables={"weights": table}, notes=notes)

