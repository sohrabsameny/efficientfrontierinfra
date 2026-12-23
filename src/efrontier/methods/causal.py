"""Causal portfolio optimisation: minimum variance on the covariance that a causal graph implies.

Correlation says that two assets move together; a causal graph says which moves which. This page learns
a graph from weekly returns, drops the links the data does not support, and optimises on the
covariance that the remaining links imply.

* **Next-week links.** Each asset's return is regressed on last week's returns of all of them; links with
  |t| below ``min_t`` are dropped.
* **Same-week links.** The residuals are ordered from cause to effect by DirectLiNGAM's rule with
  Hyvärinen and Smith's pairwise likelihood ratios: when returns are not normal, only the right
  direction leaves a residual independent of the cause. Each asset is then regressed on those before
  it, and weak links are dropped. The order is learned again every ``refit_months``.
* **Implied covariance.** (I - B)^-1 D (I - B)^-T, with B the links and D the residual variances.
* **Benchmark.** The same minimum-variance problem on the Ledoit-Wolf covariance of the same weeks.

The graph assumes no hidden common cause. Markets have one, the market itself, so read the arrows as a
description of the data and not as proof of what causes what. The one careful test published (Muthu,
2026) found no significant gain.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from ..i18n import N_, msg, number
from .common import (
    MarketData, MethodResult, base_vector, decision_dates, policy_result, shrunk_covariance, weights_table)
from .solver import MeanVariance

KEY = "causal"
TITLE = N_("Causal graph portfolio")


@dataclass
class CausalSettings:
    lookback_weeks: int = 208
    min_t: float = 2.0
    refit_months: int = 6
    cost_bp: float = 10.0
    years: float = 12.0


def _entropy(u: np.ndarray) -> np.ndarray:
    """Hyvärinen's maximum-entropy approximation of the differential entropy of standardised columns."""
    k1, k2, gamma = 79.047, 7.4129, 0.37457
    return ((1 + np.log(2 * np.pi)) / 2 - k1 * (np.log(np.cosh(u)).mean(axis=0) - gamma) ** 2
            - k2 * (u * np.exp(-(u**2) / 2)).mean(axis=0) ** 2)


def causal_order(x: np.ndarray) -> list[int]:
    """Column order from cause to effect: at each step, the variable most independent of its residuals."""
    x = np.asarray(x, dtype=float) - np.mean(x, axis=0)
    left = list(range(x.shape[1]))
    order = []
    while len(left) > 1:
        z = x[:, left]
        sd = z.std(axis=0)
        z = z / np.where(sd > 1e-14, sd, 1.0)
        rho = np.clip(z.T @ z / len(z), -0.999999, 0.999999)
        own = _entropy(z)
        score = np.zeros(len(left))
        for i in range(len(left)):
            keep = np.arange(len(left)) != i
            scale = np.sqrt(1 - rho[i] ** 2)
            onto_i = _entropy((z - np.outer(z[:, i], rho[i])) / scale)  # each j given i
            onto_j = _entropy((z[:, [i]] - z * rho[i]) / scale)  # i given each j
            ratio = own + onto_j - own[i] - onto_i  # positive: i is the cause of j
            score[i] = (np.minimum(0.0, ratio[keep]) ** 2).sum()
        first = left[int(np.argmin(score))]
        order.append(first)
        beta = x[:, left].T @ x[:, first] / max(x[:, first] @ x[:, first], 1e-18)
        others = [(j, b) for j, b in zip(left, beta) if j != first]
        for j, b in others:
            x[:, j] = x[:, j] - b * x[:, first]
        left = [j for j, _ in others]
    return order + left


def _regress(y: np.ndarray, x: np.ndarray, min_t: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Least squares of centred y on x with weak columns dropped once: coefficients, t-statistics, residuals."""
    coef, tstat = np.zeros(x.shape[1]), np.zeros(x.shape[1])
    keep = np.arange(x.shape[1])
    resid = y
    for final in (False, True):
        if not keep.size:
            break
        a = x[:, keep]
        inv = np.linalg.pinv(a.T @ a)
        b = inv @ a.T @ y
        e = y - a @ b
        t = b / np.sqrt(np.clip(np.diag(inv), 1e-30, None) * (e @ e) / max(len(y) - len(keep) - 1, 1) + 1e-30)
        if final:
            coef[keep], tstat[keep], resid = b, t, e
        else:
            keep = keep[np.abs(t) >= min_t]
    return coef, tstat, resid


def graph(x: np.ndarray, min_t: float, order: list[int] | None = None):
    """(implied covariance, same-week links B, next-week links A, their t-statistics, order); X[i] = sum B[i, j] X[j]."""
    x = np.asarray(x, dtype=float) - np.mean(x, axis=0)
    n = x.shape[1]
    a, ta, b, tb = (np.zeros((n, n)) for _ in range(4))
    u = np.empty((len(x) - 1, n))
    for i in range(n):
        a[i], ta[i], u[:, i] = _regress(x[1:, i], x[:-1], min_t)
    order = order if order is not None else causal_order(u)
    d = np.zeros(n)
    for k, i in enumerate(order):
        before = order[:k]
        e = u[:, i]
        if before:
            b[i, before], tb[i, before], e = _regress(u[:, i], u[:, before], min_t)
        d[i] = e @ e / max(len(e) - 1 - int((b[i] != 0).sum()), 1)
    m = np.linalg.inv(np.eye(n) - b)
    return m @ np.diag(d) @ m.T, b, a, tb, ta, order


def run(market: MarketData, settings: CausalSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or CausalSettings()
    assets = list(market.assets)
    n = len(assets)
    weekly = market.prices.resample("W-FRI").last().dropna().pct_change().dropna()
    look = max(s.lookback_weeks, 5 * n)
    dates = decision_dates(market, look * 5, TITLE)
    solver = MeanVariance(market.constraints)
    main, bench = N_("Causal covariance"), N_("Correlation covariance")
    decisions = {main: {}, bench: {}, "Equal weight": {}}
    last = {k: np.full(n, 1.0 / n) for k in decisions}
    order, equal = None, base_vector(market, None)
    for k, d in enumerate(dates):
        x = weekly.loc[:d].to_numpy(dtype=float)[-look:]
        if k % s.refit_months == 0:
            order = None
        cov, b, a, tb, ta, order = graph(x, s.min_t, order)
        for name, c in ((main, cov), (bench, shrunk_covariance(x))):
            w = solver.solve(np.zeros(n), c * 52.0, 2.0)
            last[name] = last[name] if w is None else w
            decisions[name][d] = last[name]
        decisions["Equal weight"][d] = equal
    edges = [{"cause": assets[j], "effect": assets[i], "when": when, "strength": m[i, j], "t": t[i, j]}
             for m, t, when in ((b, tb, N_("same week")), (a, ta, N_("next week"))) for i in range(n) for j in range(n) if m[i, j]]
    edges = pd.DataFrame(edges, columns=["cause", "effect", "when", "strength", "t"])
    edges = edges.reindex(edges["t"].abs().sort_values(ascending=False).index).reset_index(drop=True)
    same = int((edges["when"] == "same week").sum())

    def detail(m: dict) -> str:
        return msg("{same} same-week and {next} next-week links now; volatility {volatility} against {base}", same=same,
                   next=len(edges) - same, volatility=number(m[main].get("volatility") or 0, ".2%"),
                   base=number(m[bench].get("volatility") or 0, ".2%"))

    return policy_result(KEY, TITLE, market, asdict(s), decisions, main, bench, 1,
                         msg("Growth over the correlation covariance"), detail, s.cost_bp,
                         tables={"links": edges, "weights": weights_table(assets, market.names, last)},
                         extras={"order": [assets[i] for i in order]})
