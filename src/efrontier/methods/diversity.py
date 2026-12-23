"""Diversity weighting from stochastic portfolio theory (Fernholz, 2002).

The benchmark is a buy-and-hold portfolio, the "market": weights ``mu`` that drift with prices from a
starting mix. That mix comes from market capitalisations you give (backed out to the start date with
constant share counts) or, without them, from the base portfolio. The diversity-weighted portfolio
holds ``pi_i = mu_i^p / sum_j mu_j^p`` and rebalances to it monthly, paying trading costs: p = 1 is the
market itself, p = 0 is equal weight, and p < 0 leans further towards the smaller holdings
(Vervuurt and Karatzas, 2015).

Fernholz's master formula splits its log return over the market into the change of the generating
function G_p(mu) = (sum mu_i^p)^(1/p) between the start and the end, and a drift that accumulates
from rebalancing between assets that move apart (here, the rest of the difference, after costs).
The drift is the part theory expects to persist; the generating-function term can go either way.
SPT assumes a broad equity market of many names; with a handful of assets of different kinds, read
it as a study of rebalancing against letting the mix drift.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from ..errors import InputError
from ..i18n import N_, form, msg, number
from .common import (
    MarketData, MethodResult, clip_to_bounds, costs_vector, gain_test, growth_frame, metrics, month_ends, per_year,
    points, schedule, sharpe_text, simulate,
)

KEY = "diversity"
TITLE = N_("Diversity weighting")
WEIGHTED = form("Diversity-weighted (p = {p})")


@dataclass
class DiversitySettings:
    p: float = 0.5
    grid: tuple[float, ...] = (0.5, 0.0, -0.5)
    caps: dict | None = None  # market capitalisations at the end date, in any one unit
    cost_bp: float = 10.0
    years: float = 10.0

    @property
    def trials(self) -> int:
        return max(1, len(set(self.grid) | {self.p}))


def diversity_weights(mu: np.ndarray, p: float) -> np.ndarray:
    """mu^p normalised, over the assets the benchmark holds (an asset it does not hold is not in its market)."""
    x = np.asarray(mu, dtype=float)
    held = x > 0
    out = np.zeros(len(x))
    if not held.any():
        raise InputError(msg("the benchmark holds nothing"))
    if abs(p) < 1e-12:
        out[held] = 1.0 / held.sum()
        return out
    v = x[held] ** p
    out[held] = v / v.sum()
    return out


def generating_log(mu: np.ndarray, p: float) -> float:
    """log G_p(mu) over the assets held: (1/p) log sum mu^p, or the mean log weight at p = 0."""
    x = np.asarray(mu, dtype=float)
    x = x[x > 0]
    if abs(p) < 1e-12:
        return float(np.mean(np.log(x)))
    return float(np.log(np.sum(x ** p)) / p)


def label(p: float) -> str:
    if abs(p) < 1e-12:
        return N_("Equal weight (p = 0)")
    if abs(p - 1.0) < 1e-12:
        return N_("Market (p = 1)")
    return WEIGHTED(p=number(p, "g"))


def run(market: MarketData, settings: DiversitySettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or DiversitySettings()
    prices = market.prices
    rets = market.returns
    assets = list(rets.columns)
    n = len(assets)
    if len(rets) < 126:
        raise InputError(msg("diversity weighting needs at least six months of shared prices"))
    p0, p_end = prices.iloc[0].to_numpy(dtype=float), prices.iloc[-1].to_numpy(dtype=float)
    if s.caps:
        caps = np.array([float(s.caps.get(a, np.nan)) for a in assets])
        if not np.all(np.isfinite(caps)) or (caps <= 0).any():
            raise InputError(msg("give a positive market capitalisation for every asset"))
        start_mix = caps * p0 / p_end
        source = msg("your market capitalisations, carried back with prices")
    else:
        start_mix = np.array([float((weights or {}).get(a, 1.0 / n if weights is None else 0.0)) for a in assets])
        source = msg("the base portfolio, bought once and left to drift")
    if start_mix.sum() <= 0 or (start_mix < 0).any():
        raise InputError(msg("the starting mix of the benchmark must be long-only with some weight"))
    start_mix = start_mix / start_mix.sum()
    held = start_mix * (prices.to_numpy(dtype=float) / p0)
    mu = pd.DataFrame(held / held.sum(axis=1, keepdims=True), index=prices.index, columns=assets)
    rf = market.rf
    costs = costs_vector(assets, s.cost_bp)
    ends = month_ends(rets.index)
    first = rets.index[0]
    market_bt = simulate(rets, rf, schedule(rets.index, {prices.index[0]: start_mix}), costs)
    runs, values = {N_("Market (buy-and-hold)"): market_bt}, sorted(set(s.grid) | {s.p}, reverse=True)
    for p in values:
        dec = {prices.index[0]: clip_to_bounds(diversity_weights(start_mix, p), market.constraints)}
        dec.update({d: clip_to_bounds(diversity_weights(mu.loc[d].to_numpy(), p), market.constraints)
                    for d in ends if d >= first})
        runs[label(p)] = simulate(rets, rf, schedule(rets.index, dec), costs)
    nets = {k: bt.net for k, bt in runs.items()}
    strategies = {k: metrics(v, rf, runs[k]) for k, v in nets.items()}
    chosen = label(s.p)
    gain = gain_test(nets[chosen], nets["Market (buy-and-hold)"], s.trials)
    years = len(rets) / per_year(rets.index)
    rows = []
    for p in values:
        total = math.log((1.0 + nets[label(p)]).prod()) - math.log((1.0 + nets["Market (buy-and-hold)"]).prod())
        g_term = generating_log(mu.iloc[-1].to_numpy(), p) - generating_log(mu.iloc[0].to_numpy(), p)
        rows.append({"p": p, "strategy": label(p), "relative_log_return_per_year": total / years,
                     "generating_function_per_year": g_term / years, "drift_per_year": (total - g_term) / years,
                     "turnover_per_year": strategies[label(p)].get("turnover_per_year"),
                     "sharpe": strategies[label(p)].get("sharpe")})
    decomposition = pd.DataFrame(rows)
    mine = decomposition[decomposition["p"] == s.p].iloc[0]
    a, m = strategies[chosen], strategies["Market (buy-and-hold)"]
    diff = (a.get("cagr") or 0.0) - (m.get("cagr") or 0.0)
    headline = {
        "value": diff, "unit": "points a year", "label": msg("Growth over the drifting benchmark (p = {p})",
                                                             p=number(s.p, "g")),
        "text": sharpe_text(a, m),
        "detail": msg("drift {drift} and generating function {function} log points a year",
                      drift=points(mine["drift_per_year"]), function=points(mine["generating_function_per_year"])),
    }
    return MethodResult(
        KEY, TITLE, tuple(assets), dict(market.names), first.date(), rets.index[-1].date(),
        {**asdict(s), "benchmark": source, "start_mix": {a_: float(x) for a_, x in zip(assets, start_mix)}},
        strategies, growth_frame(nets), headline, gain, tables={"decomposition": decomposition},
        extras={"market_weights": mu}, notes=list(market.notes), rf_source=market.rf_source)
