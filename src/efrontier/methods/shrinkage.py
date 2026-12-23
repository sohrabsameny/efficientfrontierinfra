"""Nonlinear covariance shrinkage: minimum variance on a better covariance matrix.

The sample covariance spreads its eigenvalues too far apart, and an optimiser loads on exactly the ones
that are too small. Ledoit and Wolf's quadratic-inverse shrinkage (QIS, 2022) keeps the eigenvectors
and corrects each eigenvalue by its own amount. This page runs the same monthly minimum-variance
portfolio on three estimates: QIS, the linear Ledoit-Wolf shrinkage the rest of the app uses (the
benchmark) and the raw sample matrix. The published gain grows with the number of assets: about 0.01 to
0.02 of Sharpe ratio at 30 to 100 stocks, so expect next to nothing with a handful.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from ..i18n import N_, msg, number
from .common import MarketData, MethodResult, decision_dates, policy_result, shrunk_covariance, weights_table
from .solver import MeanVariance

KEY = "shrinkage"
TITLE = N_("Nonlinear covariance shrinkage")


@dataclass
class ShrinkageSettings:
    lookback_days: int = 252
    cost_bp: float = 10.0
    years: float = 10.0


def _spectrum(returns: np.ndarray) -> tuple[np.ndarray, np.ndarray, int, int]:
    y = np.asarray(returns, dtype=float)
    y = y - y.mean(axis=0)
    n, p = y.shape[0] - 1, y.shape[1]
    lam, u = np.linalg.eigh(y.T @ y / n)
    return np.clip(lam, 0.0, None), u, n, p


def qis(returns: np.ndarray) -> np.ndarray:
    """Quadratic-inverse shrinkage of the sample covariance (Ledoit and Wolf, 2022); rows are observations."""
    lam, u, n, p = _spectrum(returns)
    c = p / n
    kept = lam[max(0, p - n):]
    if kept.min() <= 1e-12 * kept.max():  # a riskless or duplicate asset: nothing to invert
        kept = np.maximum(kept, 1e-12 * kept.max())
    inv = 1.0 / kept
    h = min(c**2, 1.0 / c**2) ** 0.35 / p**0.35
    x = np.tile(inv, (len(inv), 1))  # x[i, j] = inv[j]
    gap = x - x.T
    bottom = gap**2 + h**2 * x**2
    theta = (x * gap / bottom).mean(axis=1)  # smoothed Stein shrinker
    conj = (x * x * h / bottom).mean(axis=1)  # its conjugate
    amplitude = theta**2 + conj**2
    if p <= n:
        delta = 1.0 / ((1 - c) ** 2 * inv + 2 * c * (1 - c) * inv * theta + c**2 * inv * amplitude)
    else:
        delta = np.concatenate([np.full(p - n, 1.0 / ((c - 1) * inv.mean())), 1.0 / (inv * amplitude)])
    delta = delta * lam.sum() / delta.sum()  # keep the total variance
    return (u * delta) @ u.T


def run(market: MarketData, settings: ShrinkageSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or ShrinkageSettings()
    assets = list(market.assets)
    n = len(assets)
    r = market.returns.to_numpy(dtype=float)
    pos = {d: i for i, d in enumerate(market.returns.index)}
    dates = decision_dates(market, max(s.lookback_days, 30), TITLE)
    solver = MeanVariance(market.constraints)
    estimators = {N_("Nonlinear (QIS)"): qis, N_("Linear (Ledoit-Wolf)"): shrunk_covariance,
                  N_("Sample"): lambda x: np.cov(x, rowvar=False)}
    decisions = {k: {} for k in estimators}
    last = {k: np.full(n, 1.0 / n) for k in estimators}
    for d in dates:
        window = r[pos[d] + 1 - s.lookback_days:pos[d] + 1]
        for k, estimate in estimators.items():
            w = solver.solve(np.zeros(n), estimate(window) * 252.0, 2.0)
            last[k] = last[k] if w is None else w
            decisions[k][d] = last[k]
    lam, u, _, _ = _spectrum(r[-s.lookback_days:])
    fixed = [np.sort(np.linalg.eigvalsh(f(r[-s.lookback_days:]))) for f in (qis, shrunk_covariance)]
    eigen = pd.DataFrame({"factor": np.arange(1, n + 1), "sample": np.sqrt(lam[::-1] * 252),
                          "nonlinear": np.sqrt(np.clip(fixed[0][::-1], 0, None) * 252),
                          "linear": np.sqrt(np.clip(fixed[1][::-1], 0, None) * 252)})

    def detail(m: dict) -> str:
        a, b, c = (m[k].get("volatility") or 0.0 for k in estimators)
        return msg("volatility {nonlinear} against {linear} with linear shrinkage and {sample} with none",
                   nonlinear=number(a, ".2%"), linear=number(b, ".2%"), sample=number(c, ".2%"))

    return policy_result(KEY, TITLE, market, asdict(s), decisions, "Nonlinear (QIS)", "Linear (Ledoit-Wolf)", 1,
                         msg("Growth over linear shrinkage"), detail, s.cost_bp,
                         tables={"eigenvalues": eigen, "weights": weights_table(assets, market.names, last)})
