"""Trading costs: rebalancing that charges itself for the trades it makes.

Every month the portfolio is re-optimised on the last ``lookback_days`` of returns (Ledoit-Wolf
covariance; for mean-variance, the trailing mean return), starting from the weights it has drifted
to. The objective subtracts ``multiplier`` times the one-way cost of each trade, as in Ledoit and
Wolf (2025, "Markowitz portfolios under transaction costs"); a multiplier of 0 ignores costs when
choosing and only pays them afterwards. Both versions pay the same costs.

A multiplier above 1 trades even less than the costs alone justify, which helps when the estimates
are noisy. The page sweeps several multipliers; each value tried counts as a trial in the DSR.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from ..errors import InputError
from ..i18n import N_, form, msg, number
from .common import (
    DAYS, Backtest, MarketData, MethodResult, costs_vector, gain_test, growth_frame, metrics, month_ends, points,
    shrunk_covariance,
)
from .solver import MeanVariance

KEY = "costs"
TITLE = N_("Trading costs")
WITH = form("With the cost term (x{multiplier})")
HORIZON = 21  # trading days between rebalances


@dataclass
class CostSettings:
    cost_bp: float = 10.0
    asset_costs: dict = field(default_factory=dict)
    multiplier: float = 5.0
    sweep: tuple[float, ...] = (0.0, 1.0, 2.5, 5.0, 10.0)
    objective: Literal["mean_variance", "min_variance"] = "mean_variance"
    risk_aversion: float = 5.0
    lookback_days: int = 252
    years: float = 10.0

    @property
    def trials(self) -> int:
        return max(1, len(set(self.sweep) | {self.multiplier, 0.0}) - 1)


def policy(returns: pd.DataFrame, rf: pd.Series, problem: MeanVariance, costs: np.ndarray, multiplier: float,
           settings: CostSettings, decision_rows: set[int]) -> Backtest:
    """Simulate the monthly re-optimisation, solved from the drifted weights at each decision."""
    r = returns.to_numpy(dtype=float)
    cash_r = rf.reindex(returns.index).fillna(0.0).to_numpy(dtype=float)
    t_count, n = r.shape
    w, cash = np.zeros(n), 1.0
    net, gross, paid, turn = (np.zeros(t_count) for _ in range(4))
    rows, when = [], []
    start = min(decision_rows)
    for t in range(start, t_count):
        if t in decision_rows:
            hist = r[t - settings.lookback_days:t]
            cov = shrunk_covariance(hist) * HORIZON
            mu = hist.mean(axis=0) * HORIZON if settings.objective == "mean_variance" else np.zeros(n)
            target = problem.solve(mu, cov, settings.risk_aversion, w0=w, charge=multiplier * costs)
            if target is not None:
                dw = np.abs(target - w)
                paid[t] = float(dw @ costs)
                turn[t] = 0.5 * (dw.sum() + abs((1.0 - target.sum()) - cash))
                w, cash = target, 1.0 - target.sum()
                rows.append(target)
                when.append(returns.index[t])
        g = float(w @ (1.0 + r[t]) + cash * (1.0 + cash_r[t]))
        gross[t], net[t] = g - 1.0, (1.0 - paid[t]) * g - 1.0
        w, cash = w * (1.0 + r[t]) / g, cash * (1.0 + cash_r[t]) / g
    idx = returns.index[start:]
    return Backtest(pd.Series(net[start:], idx), pd.Series(gross[start:], idx), pd.Series(paid[start:], idx),
                    pd.Series(turn[start:], idx), pd.DataFrame(rows, index=pd.DatetimeIndex(when),
                                                               columns=returns.columns))


def run(market: MarketData, settings: CostSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    settings = settings or CostSettings()
    rets = market.returns
    if len(rets) < settings.lookback_days + 2 * HORIZON:
        raise InputError(msg("trading costs need more than {years} year of shared prices plus a few months to test",
                             years=number(settings.lookback_days / DAYS, ".0f")))
    assets = list(rets.columns)
    costs = costs_vector(assets, settings.cost_bp, settings.asset_costs)
    pos = {d: i for i, d in enumerate(rets.index)}
    rows = {pos[d] + 1 for d in month_ends(rets.index) if settings.lookback_days <= pos[d] < len(rets) - 1}
    if not rows:
        raise InputError(msg("no month has enough history before it to re-optimise"))
    problem = MeanVariance(market.constraints)
    multipliers = sorted(set(settings.sweep) | {settings.multiplier, 0.0})
    runs: dict[float, Backtest] = {}
    for k, m in enumerate(multipliers):
        if progress:
            progress(msg("cost multiplier {value} ({i} of {n})", value=number(m, "g"), i=k + 1, n=len(multipliers)))
        runs[m] = policy(rets, market.rf, problem, costs, m, settings, rows)
    rf = market.rf
    with_, without = runs[settings.multiplier], runs[0.0]
    label_with = WITH(multiplier=number(settings.multiplier, "g"))
    strategies = {label_with: metrics(with_.net, rf, with_), N_("Without the cost term"): metrics(without.net, rf, without)}
    sweep = pd.DataFrame([{"multiplier": m, **{k: metrics(bt.net, rf, bt).get(k) for k in
                                                ("cagr", "sharpe", "volatility", "turnover_per_year", "cost_per_year")}}
                          for m, bt in runs.items()])
    gain = gain_test(with_.net, without.net, settings.trials)
    a, b = strategies[label_with], strategies["Without the cost term"]
    diff = (a.get("cagr") or 0.0) - (b.get("cagr") or 0.0)
    headline = {
        "value": diff, "unit": "points a year", "label": msg("Net growth over cost-blind rebalancing"),
        "text": msg("{points} points a year; net Sharpe {sharpe} against {base}", points=points(diff),
                    sharpe=number(a.get("sharpe") or 0, ".2f"), base=number(b.get("sharpe") or 0, ".2f")),
        "detail": msg("turnover {turnover} against {turnover_base} a year; costs {cost} against {cost_base} bp a year",
                      turnover=number(a.get("turnover_per_year") or 0, ".0%"),
                      turnover_base=number(b.get("turnover_per_year") or 0, ".0%"),
                      cost=number((a.get("cost_per_year") or 0) * 1e4, ".0f"),
                      cost_base=number((b.get("cost_per_year") or 0) * 1e4, ".0f")),
    }
    return MethodResult(
        "costs", TITLE, tuple(assets), dict(market.names), with_.net.index[0].date(), with_.net.index[-1].date(),
        asdict(settings), strategies, growth_frame({label_with: with_.net, "Without the cost term": without.net}),
        headline, gain, tables={"sweep": sweep, "weights": with_.targets.iloc[-1:].T.rename(columns=lambda c: "weight")},
        extras={"turnover": pd.DataFrame({label_with: with_.turnover, "Without the cost term": without.turnover})},
        notes=list(market.notes), rf_source=market.rf_source)


def rolling_cost_drag(change: list[float | None], step_years: float, cost_bp: float) -> dict:
    """Trading costs of a Through time path: each window change trades twice its one-way share."""
    moves = [c for c in change if c is not None]
    if not moves or step_years <= 0:
        return {}
    traded_per_year = 2.0 * float(np.mean(moves)) / step_years
    return {"traded_per_year": traded_per_year, "cost_per_year": traded_per_year * cost_bp / 1e4}
