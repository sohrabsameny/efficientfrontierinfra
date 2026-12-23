"""Decision-focused forecasts: return forecasts fitted to the portfolio decisions they drive.

Butler and Kwon (2023) train a linear return model by the realised cost of the mean-variance decision
it leads to, instead of by its squared forecast error. For the unconstrained decision
z = Sigma^-1 y_hat / gamma, that cost is quadratic in the model's coefficients, so the best
coefficients have a closed form: a regression weighted by the inverse covariance,

    theta = (sum_t X_t' Sigma_t^-1 X_t + ridge)^-1  sum_t X_t' Sigma_t^-1 y_t,

where the usual predict-then-optimise model is the same formula without Sigma_t^-1 (least squares).

* **Features** (price-only): each asset's trend, its mean daily return over ``lookbacks`` days (one
  year and three months), with an intercept per asset; the target is next month's return.
* **Walk-forward.** Refitted every ``refit_months`` on all earlier months, after ``min_train_months``.
* **Decisions.** Each month's forecast goes into the run's constrained mean-variance problem (with
  ``risk_aversion``), and the portfolio pays trading costs. Compared with the least-squares forecast,
  a trailing-mean forecast and equal weight.

The gain belongs to the forecasting signal, here trend, so it is a learned momentum tilt; Butler and
Kwon call their study a proof of concept, and the edge shrank under constraints.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from ..errors import InputError
from ..i18n import N_, form, msg, number
from .common import (
    MarketData, MethodResult, clip_to_bounds, costs_vector, gain_test, growth_frame, metrics, month_ends, schedule,
    sharpe_text, shrunk_covariance, simulate,
)
from .solver import MeanVariance

KEY = "dfl"
TITLE = N_("Decision-focused forecasts")
INTERCEPT, TREND = form("{asset} intercept", True), form("{asset} trend {days}d", True)
HORIZON = 21
COV_DAYS = 252


@dataclass
class DFLSettings:
    lookbacks: tuple[int, ...] = (252, 63)
    min_train_months: int = 36
    refit_months: int = 12
    risk_aversion: float = 5.0
    ridge: float = 0.01
    cost_bp: float = 10.0
    years: float = 15.0


def _design(x: np.ndarray, n: int) -> np.ndarray:
    """Block design: asset i's row has an intercept and its own features in its block."""
    k = x.shape[1] + 1
    out = np.zeros((n, n * k))
    for i in range(n):
        out[i, i * k] = 1.0
        out[i, i * k + 1:(i + 1) * k] = x[i]
    return out


def fit(xs: list[np.ndarray], ys: list[np.ndarray], covs: list[np.ndarray] | None, ridge: float) -> np.ndarray:
    """Least squares (``covs`` None) or the decision-focused closed form (weights Sigma_t^-1)."""
    p = xs[0].shape[1]
    gram, rhs = np.zeros((p, p)), np.zeros(p)
    for t, (x, y) in enumerate(zip(xs, ys)):
        if covs is None:
            gram += x.T @ x
            rhs += x.T @ y
        else:
            inv = np.linalg.pinv(covs[t])
            gram += x.T @ inv @ x
            rhs += x.T @ inv @ y
    reg = ridge * (np.trace(gram) / p if np.trace(gram) > 0 else 1.0)
    return np.linalg.solve(gram + reg * np.eye(p), rhs)


def decision_cost(y_hat: np.ndarray, y: np.ndarray, cov: np.ndarray, gamma: float) -> float:
    """Realised cost of the unconstrained mean-variance decision on ``y_hat`` (Butler and Kwon's measure)."""
    z = np.linalg.pinv(cov) @ y_hat / gamma
    return float(-z @ y + 0.5 * gamma * z @ cov @ z)


def run(market: MarketData, settings: DFLSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or DFLSettings()
    rets = market.returns
    prices = market.prices
    assets = list(rets.columns)
    n = len(assets)
    pos = {d: i for i, d in enumerate(rets.index)}
    warm = max(max(s.lookbacks), COV_DAYS)
    dates = [d for d in month_ends(rets.index) if pos[d] >= warm]
    if len(dates) < s.min_train_months + 6:
        raise InputError(msg("decision-focused forecasts need {years} years or more of shared prices; these assets "
                             "share {shared}", years=warm // 252 + (s.min_train_months + 6) // 12,
                             shared=number(len(rets) / 252, ".1f")))
    r = rets.to_numpy(dtype=float)
    xs, ys, covs, hist = [], [], [], []
    for k, d in enumerate(dates):
        i = pos[d]
        feats = np.column_stack([r[i - lb + 1:i + 1].mean(axis=0) * HORIZON for lb in s.lookbacks])
        xs.append(_design(feats, n))
        covs.append(shrunk_covariance(r[i - COV_DAYS + 1:i + 1]) * HORIZON)
        hist.append(r[i - COV_DAYS + 1:i + 1].mean(axis=0) * HORIZON)
        if k + 1 < len(dates):
            p0 = prices.loc[d].to_numpy(dtype=float)
            p1 = prices.loc[dates[k + 1]].to_numpy(dtype=float)
            ys.append(p1 / p0 - 1.0)
    problem = MeanVariance(market.constraints)
    first = s.min_train_months
    decisions = {N_("Decision-focused"): {}, N_("Least squares"): {}, N_("Trailing mean"): {}, N_("Equal weight"): {}}
    loss = {"Decision-focused": [], "Least squares": []}
    theta_dfl = theta_ols = None
    ew = clip_to_bounds(np.full(n, 1.0 / n), market.constraints)
    last_good = {k: ew for k in decisions}
    for k in range(first, len(dates)):
        if (k - first) % s.refit_months == 0:
            if progress:
                progress(msg("fitting the forecasts on {n} months", n=k))
            train = list(range(k))  # months whose next-month return is known by date k
            theta_ols = fit([xs[j] for j in train], [ys[j] for j in train], None, s.ridge)
            theta_dfl = fit([xs[j] for j in train], [ys[j] for j in train], [covs[j] for j in train], s.ridge)
        forecasts = {"Decision-focused": xs[k] @ theta_dfl, "Least squares": xs[k] @ theta_ols,
                     "Trailing mean": hist[k]}
        for name, y_hat in forecasts.items():
            w = problem.solve(y_hat, covs[k], s.risk_aversion)
            last_good[name] = w if w is not None else last_good[name]
            decisions[name][dates[k]] = last_good[name]
        decisions["Equal weight"][dates[k]] = ew
        if k < len(ys):
            loss["Decision-focused"].append(decision_cost(forecasts["Decision-focused"], ys[k], covs[k], s.risk_aversion))
            loss["Least squares"].append(decision_cost(forecasts["Least squares"], ys[k], covs[k], s.risk_aversion))
    costs = costs_vector(assets, s.cost_bp)
    rf = market.rf
    runs = {name: simulate(rets, rf, schedule(rets.index, dec), costs) for name, dec in decisions.items()}
    start = max(bt.targets.index[0] for bt in runs.values())
    nets = {name: bt.net.loc[start:] for name, bt in runs.items()}
    strategies = {name: metrics(nets[name], rf, runs[name]) for name in runs}
    for name, values in loss.items():
        strategies[name]["decision_cost"] = float(np.mean(values)) if values else None
    gain = gain_test(nets["Decision-focused"], nets["Least squares"], 1)
    a, b, e = strategies["Decision-focused"], strategies["Least squares"], strategies["Equal weight"]
    diff = (a.get("cagr") or 0.0) - (b.get("cagr") or 0.0)
    headline = {
        "value": diff, "unit": "points a year", "label": msg("Growth over least-squares forecasts"),
        "text": sharpe_text(a, b),
        "detail": msg("equal weight: Sharpe {sharpe}, {growth} a year", sharpe=number(e.get("sharpe") or 0, ".2f"),
                      growth=number(e.get("cagr") or 0, ".1%")),
    }
    labels = [x for a_ in assets for x in (INTERCEPT(asset=a_), *(TREND(asset=a_, days=lb) for lb in s.lookbacks))]
    coef = pd.DataFrame({"coefficient": labels, "decision_focused": theta_dfl, "least_squares": theta_ols})
    return MethodResult(
        KEY, TITLE, tuple(assets), dict(market.names), start.date(), rets.index[-1].date(), asdict(s), strategies,
        growth_frame(nets), headline, gain, tables={"coefficients": coef},
        notes=[*market.notes, msg("Every policy pays the same trading costs.")], rf_source=market.rf_source)
