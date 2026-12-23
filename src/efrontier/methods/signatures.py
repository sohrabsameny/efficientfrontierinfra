"""Signature portfolios: tilts that are linear in the signature of the recent price path.

The signature of a path lists its iterated integrals; truncated at level two it holds each asset's move
(level one), and the areas between pairs of coordinates (level two), which record the order in which
things happened. Cuchiero and Möller (2025) make portfolios linear in these features, so choosing the
coefficients is a convex quadratic problem.

* **Path.** The last ``lookback`` days of time and each asset's log price, started at zero.
* **Features of asset i.** Its move (level one); the area between time and its price, which is
  positive when the gain came late in the window; half its squared move (the symmetric level-two term,
  pure convexity); and its average area with the other assets (lead or lag). Each feature is
  standardised across the assets every month, so the tilts sum to zero.
* **Policy.** w = base + F theta / n, refitted every ``refit_months`` on all earlier months by
  maximising mean minus ``risk_aversion``/2 times the variance of next month's portfolio return, with a
  ridge penalty: theta = (gamma Cov(g) + ridge)^-1 (E[g] - gamma Cov(g, base)), g = F' r / n.
  Weights are moved inside the run's bounds; trades pay costs.
* **Control.** The same policy on the level-one feature alone (the move, a momentum tilt). Noguer i
  Alonso (2026) finds the gain from signatures sits in convexity, not in path order, and that
  estimates need several observations per coefficient: compare the two before trusting either.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from ..errors import InputError
from ..i18n import N_, msg, number
from .common import (
    MarketData, MethodResult, clip_to_bounds, costs_vector, gain_test, growth_frame, metrics, month_ends, points,
    schedule, sharpe_text, simulate,
)

KEY = "signatures"
TITLE = N_("Signature portfolios")
FEATURES = (N_("move"), N_("time area"), N_("convexity"), N_("lead-lag area"))


@dataclass
class SignatureSettings:
    lookback: int = 63
    min_train_months: int = 36
    refit_months: int = 12
    risk_aversion: float = 5.0
    ridge: float = 1.0
    cost_bp: float = 10.0
    years: float = 12.0


def signature2(path: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Level-one and level-two signature of a piecewise-linear path (rows are points)."""
    d = np.diff(np.asarray(path, dtype=float), axis=0)
    s1 = d.sum(axis=0)
    before = np.vstack([np.zeros(d.shape[1]), np.cumsum(d, axis=0)[:-1]])
    s2 = before.T @ d + 0.5 * d.T @ d
    return s1, s2


def asset_features(log_prices: np.ndarray) -> np.ndarray:
    """Features of each asset (rows) from a window of log prices (rows are days)."""
    t_count, n = log_prices.shape
    path = np.column_stack([np.linspace(0.0, 1.0, t_count), log_prices - log_prices[0]])
    s1, s2 = signature2(path)
    area = 0.5 * (s2 - s2.T)  # Levy areas
    out = np.zeros((n, len(FEATURES)))
    for i in range(n):
        j = i + 1
        others = [k + 1 for k in range(n) if k != i]
        out[i] = [s1[j], area[0, j], s2[j, j], float(np.mean(area[j, others])) if others else 0.0]
    return out


def _standardise(f: np.ndarray) -> np.ndarray:
    sd = f.std(axis=0)
    return np.where(sd > 1e-12, (f - f.mean(axis=0)) / np.where(sd > 1e-12, sd, 1.0), 0.0)


def fit_policy(fs: list[np.ndarray], ys: list[np.ndarray], base: np.ndarray, gamma: float, ridge: float) -> np.ndarray:
    """Coefficients maximising mean - gamma/2 variance of the tilted portfolio's next-month return."""
    n = len(base)
    g = np.array([f.T @ y / n for f, y in zip(fs, ys)])
    b = np.array([base @ y for y in ys])
    cov_g = np.atleast_2d(np.cov(g, rowvar=False))
    cov_gb = np.array([np.cov(g[:, k], b)[0, 1] for k in range(g.shape[1])])
    k = g.shape[1]
    reg = ridge * gamma * (np.trace(cov_g) / k if np.trace(cov_g) > 0 else 1e-6)
    return np.linalg.solve(gamma * cov_g + reg * np.eye(k), g.mean(axis=0) - gamma * cov_gb)


def run(market: MarketData, settings: SignatureSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or SignatureSettings()
    prices = market.prices
    rets = market.returns
    assets = list(rets.columns)
    n = len(assets)
    logp = np.log(prices.to_numpy(dtype=float))
    ppos = {d: i for i, d in enumerate(prices.index)}
    dates = [d for d in month_ends(rets.index) if ppos[d] >= s.lookback]
    if len(dates) < s.min_train_months + 6:
        raise InputError(msg("signature portfolios need about {years} years of shared prices; these assets share "
                             "{shared}", years=number((s.min_train_months + 6) / 12 + s.lookback / 252, ".0f"),
                             shared=number(len(rets) / 252, ".1f")))
    base = np.array([float((weights or {}).get(a, 1.0 / n if weights is None else 0.0)) for a in assets])
    base = clip_to_bounds(base / base.sum() if base.sum() > 0 else np.full(n, 1.0 / n), market.constraints)
    feats, ys = [], []
    for k, d in enumerate(dates):
        i = ppos[d]
        feats.append(_standardise(asset_features(logp[i - s.lookback:i + 1])))
        if k + 1 < len(dates):
            ys.append(prices.loc[dates[k + 1]].to_numpy(dtype=float) / prices.loc[d].to_numpy(dtype=float) - 1.0)
    variants = {N_("Signature (levels 1 and 2)"): list(range(len(FEATURES))), N_("Move only (level 1)"): [0]}
    decisions = {name: {} for name in variants}
    decisions["Base portfolio"] = {}
    thetas: dict[str, np.ndarray] = {}
    first = s.min_train_months
    for k in range(first, len(dates)):
        if (k - first) % s.refit_months == 0:
            if progress:
                progress(msg("fitting the signature policy on {n} months", n=k))
            for name, cols in variants.items():
                thetas[name] = fit_policy([f[:, cols] for f in feats[:k]], ys[:k], base, s.risk_aversion, s.ridge)
        for name, cols in variants.items():
            tilt = feats[k][:, cols] @ thetas[name] / n
            decisions[name][dates[k]] = clip_to_bounds(base + tilt, market.constraints)
        decisions["Base portfolio"][dates[k]] = base
    costs = costs_vector(assets, s.cost_bp)
    rf = market.rf
    runs = {name: simulate(rets, rf, schedule(rets.index, dec), costs) for name, dec in decisions.items()}
    start = max(bt.targets.index[0] for bt in runs.values())
    nets = {name: bt.net.loc[start:] for name, bt in runs.items()}
    strategies = {name: metrics(nets[name], rf, runs[name]) for name in runs}
    main = "Signature (levels 1 and 2)"
    gain = gain_test(nets[main], nets["Base portfolio"], 2)
    a, b, m = strategies[main], strategies["Base portfolio"], strategies["Move only (level 1)"]
    diff = (a.get("cagr") or 0.0) - (b.get("cagr") or 0.0)
    headline = {
        "value": diff, "unit": "points a year", "label": msg("Growth over the base portfolio"),
        "text": sharpe_text(a, b),
        "detail": msg("move only (level 1): {points} points a year",
                      points=points((m.get("cagr") or 0) - (b.get("cagr") or 0))),
    }
    coef = pd.DataFrame({"feature": list(FEATURES), "levels 1 and 2": thetas[main],
                         "level 1 only": [thetas["Move only (level 1)"][0], None, None, None]})
    return MethodResult(
        KEY, TITLE, tuple(assets), dict(market.names), start.date(), rets.index[-1].date(),
        {**asdict(s), "base_weights": {a_: float(x) for a_, x in zip(assets, base)}}, strategies,
        growth_frame(nets), headline, gain, tables={"coefficients": coef}, notes=list(market.notes),
        rf_source=market.rf_source)
