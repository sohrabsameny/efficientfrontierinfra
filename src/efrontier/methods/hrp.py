"""Hierarchical risk parity and the Schur dial that turns it into minimum variance.

Hierarchical risk parity (López de Prado, 2016) orders the assets by how alike they move, splits the
list in two again and again, and shares the capital between the halves by the inverse of their
variances. It never inverts the covariance matrix, and ignores how the halves move together. Cotton
(2024) puts that back: each half is judged by its Schur complement A - g B D^-1 B', with the target
vector 1 - g B D^-1 1.

* **Dial 0** is hierarchical risk parity; **dial 1** is the minimum-variance portfolio.
* **In between**, a block's variance blends the inverse-variance portfolio's (weight 1 - g, what HRP uses)
  with the block's own minimum variance (weight g). Both ends are exact; the blend is this
  implementation's choice, one of several that join them.
* Weights are moved inside the run's bounds. The covariance is Ledoit-Wolf's over ``lookback_days``.

The benchmark is the constrained minimum-variance portfolio on the same covariance.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.spatial.distance import squareform

from ..i18n import N_, form, msg, number
from .common import (
    MarketData, MethodResult, clip_to_bounds, decision_dates, policy_result, shrunk_covariance, weights_table)
from .solver import MeanVariance

KEY = "hrp"
TITLE = N_("Hierarchical risk parity and Schur")
SCHUR = form("Schur (dial {dial})")


@dataclass
class HRPSettings:
    dial: float = 0.5
    dials: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0)
    lookback_days: int = 252
    cost_bp: float = 10.0
    years: float = 10.0

    @property
    def trials(self) -> int:
        return len(set(self.dials) | {self.dial})


def ordering(cov: np.ndarray) -> np.ndarray:
    """Quasi-diagonal order: leaves of the single-linkage tree on the correlation distance."""
    n = len(cov)
    if n < 3:
        return np.arange(n)
    sd = np.sqrt(np.clip(np.diag(cov), 1e-18, None))
    corr = np.clip(cov / np.outer(sd, sd), -1.0, 1.0)
    dist = np.sqrt(np.clip((1.0 - corr) / 2.0, 0.0, None))
    # as in the paper: distance between the columns of the distance matrix
    d = np.sqrt(((dist[:, :, None] - dist[:, None, :]) ** 2).sum(axis=0))
    np.fill_diagonal(d, 0.0)
    return leaves_list(linkage(squareform(d, checks=False), "single"))


def _block(q: np.ndarray, b: np.ndarray, g: float) -> np.ndarray:
    """A direction x for the block (covariance q, target b), scaled so that b'x = 1 / variance."""
    n = len(b)
    diag = np.clip(np.diag(q), 1e-18, None)
    simple = b / diag
    if n == 1:
        return simple
    k = n // 2
    a, c, d = q[:k, :k], q[:k, k:], q[k:, k:]
    da, dd = np.linalg.pinv(a), np.linalg.pinv(d)
    left = _block(a - g * c @ dd @ c.T, b[:k] - g * c @ dd @ b[k:], g)
    right = _block(d - g * c.T @ da @ c, b[k:] - g * c.T @ da @ b[:k], g)
    x = np.concatenate([left, right])
    along = float(b @ x)
    if not np.isfinite(along) or along <= 1e-18:
        x, along = simple, float(b @ simple)
        if along <= 1e-18:
            return np.zeros(n)
    z = simple / float(b @ simple)
    spread = float(z @ q @ z)  # inverse-variance portfolio of the block
    best = 1.0 / max(float(b @ np.linalg.pinv(q) @ b), 1e-18)  # its minimum variance
    return x / along / max((1.0 - g) * spread + g * best, 1e-18)


def schur_weights(cov: np.ndarray, dial: float) -> np.ndarray:
    """Weights summing to one: dial 0 is hierarchical risk parity, dial 1 (unconstrained) minimum variance."""
    order = ordering(cov)
    x = _block(cov[np.ix_(order, order)], np.ones(len(order)), float(dial))
    w = np.empty(len(order))
    w[order] = x / x.sum()
    return w


def run(market: MarketData, settings: HRPSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or HRPSettings()
    assets = list(market.assets)
    n = len(assets)
    r = market.returns.to_numpy(dtype=float)
    pos = {d: i for i, d in enumerate(market.returns.index)}
    dates = decision_dates(market, max(s.lookback_days, 30), TITLE)
    solver = MeanVariance(market.constraints)
    dials = sorted(set(s.dials) | {s.dial})

    def name(g: float) -> str:
        return N_("Hierarchical risk parity (dial 0)") if g == 0 else SCHUR(dial=number(g, "g"))

    bench = N_("Minimum variance")
    decisions: dict[str, dict] = {name(s.dial): {}, bench: {}, **{name(g): {} for g in dials if g != s.dial}}
    last = {k: np.full(n, 1.0 / n) for k in decisions}
    for d in dates:
        cov = shrunk_covariance(r[pos[d] + 1 - s.lookback_days:pos[d] + 1]) * 252.0
        w = solver.solve(np.zeros(n), cov, 2.0)
        last[bench] = last[bench] if w is None else w
        for g in dials:
            last[name(g)] = clip_to_bounds(schur_weights(cov, g), market.constraints)
        for k in decisions:
            decisions[k][d] = last[k]

    def detail(m: dict) -> str:
        a, b = m[name(s.dial)], m[bench]
        return msg("volatility {volatility} against {volatility_base}; turnover {turnover} against {turnover_base} a "
                   "year", volatility=number(a.get("volatility") or 0, ".2%"),
                   volatility_base=number(b.get("volatility") or 0, ".2%"),
                   turnover=number(a.get("turnover_per_year") or 0, ".0%"),
                   turnover_base=number(b.get("turnover_per_year") or 0, ".0%"))

    out = policy_result(KEY, TITLE, market, asdict(s), decisions, name(s.dial), bench, s.trials,
                        msg("Growth over minimum variance"), detail, s.cost_bp,
                        extras={"order": [assets[i] for i in ordering(cov)], "correlation": _corr(cov, assets)})
    out.tables["sweep"] = pd.DataFrame([{"dial": g, **{k: out.strategies[name(g)].get(k) for k in (
        "sharpe", "volatility", "cagr", "turnover_per_year")}} for g in dials])
    out.tables["weights"] = weights_table(assets, market.names, {name(g): last[name(g)] for g in dials} | {bench: last[bench]})
    return out


def _corr(cov: np.ndarray, assets: list[str]) -> pd.DataFrame:
    sd = np.sqrt(np.clip(np.diag(cov), 1e-18, None))
    order = [assets[i] for i in ordering(cov)]
    return pd.DataFrame(cov / np.outer(sd, sd), assets, assets).loc[order, order]
