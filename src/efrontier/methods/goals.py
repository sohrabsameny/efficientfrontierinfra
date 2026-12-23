"""Goals-based planning: the mix that makes reaching an amount by a date most likely.

Instead of one risk level for good, the planner picks a mix every year from what the money has become:
more risk when behind, less when the goal is in hand. Das, Ostrov, Radhakrishnan and Srivastav (2019)
solve it by dynamic programming over a grid of wealth levels and years.

* **Mixes.** ``mixes`` portfolios along the efficient frontier within the run's limits, evenly spaced in
  volatility. Means are the history's, pulled ``mean_shrink`` of the way to their average because past
  means forecast poorly; the covariance is Ledoit-Wolf's.
* **Plan.** Wealth follows a lognormal with the chosen mix's mean and volatility each year, plus the
  yearly contribution. Working back from the last year, each wealth level gets the mix with the highest
  chance of ending at the goal or above.
* **Goal.** Yours, or (0 or none) the amount the middle mix reaches half the time.
* **Test.** The plan then runs through ``simulations`` futures made of the real monthly returns in
  three-month blocks, with their fat tails and joint crashes but the same shrunk means, paying trading
  costs when it changes mix. It competes there with the fixed mix that has the best chance and with a
  glide path from the riskiest mix to the safest.

It raises the chance of a goal, not the expected return: it accepts worse bad cases when behind.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.special import ndtr

from ..errors import InputError
from ..i18n import N_, msg, number
from .common import MarketData, MethodResult, per_year, shrunk_covariance, tidy
from .solver import MeanVariance

KEY = "goals"
TITLE = N_("Goals-based planner")
BLOCK = 3


@dataclass
class GoalSettings:
    initial: float = 100_000.0
    yearly: float = 12_000.0
    goal: float | None = None  # None: what the middle mix reaches half the time
    horizon: int = 10
    mixes: int = 15
    mean_shrink: float = 0.5
    simulations: int = 4000
    cost_bp: float = 10.0
    years: float = 15.0


def frontier_mixes(mu: np.ndarray, cov: np.ndarray, constraints, count: int) -> np.ndarray:
    """``count`` long-to-riskier efficient mixes, evenly spaced in volatility (rows)."""
    solver = MeanVariance(constraints)
    found = [solver.solve(mu, cov, g) for g in np.geomspace(3000.0, 0.05, 36)]
    w = np.array([x for x in found if x is not None])
    if not len(w):
        raise InputError(msg("no efficient mix could be computed within the limits"))
    vol = np.sqrt(np.einsum("ij,jk,ik->i", w, cov, w))
    order = np.argsort(vol)
    w, vol = w[order], vol[order]
    keep = np.concatenate([[True], np.diff(vol) > 1e-9])
    w, vol = w[keep], vol[keep]
    return np.array([[np.interp(v, vol, w[:, j]) for j in range(w.shape[1])]
                     for v in np.linspace(vol[0], vol[-1], count)])


def plan(m: np.ndarray, v: np.ndarray, start: float, yearly: float, goal: float, horizon: int, half: int = 160):
    """Best mix for each year and wealth level, its chance of success, and each fixed mix's chance.

    ``m`` and ``v`` are the yearly log mean and log volatility of each mix. The grid is even in log wealth with
    the goal on the edge between two cells, so the last step is exact."""
    low, high = min(start, goal) / 40.0, max(start + yearly * horizon, goal) * 15.0
    step = max(math.log(goal / low), math.log(high / goal)) / half
    grid = np.exp(math.log(goal) + (np.arange(-half, half) + 0.5) * step)
    edges = np.exp(math.log(goal) + np.arange(-half + 1, half) * step)
    after = np.where(edges > yearly, np.log(np.maximum(edges - yearly, 1e-300)), -np.inf)
    trans = []
    for mk, vk in zip(m, v):
        cdf = ndtr((after[None, :] - np.log(grid)[:, None] - mk) / max(vk, 1e-6))
        trans.append(np.diff(np.column_stack([np.zeros(len(grid)), cdf, np.ones(len(grid))]), axis=1))
    trans = np.array(trans)
    value = (grid >= goal).astype(float)
    fixed = np.tile(value, (len(m), 1))
    choice = np.zeros((horizon, len(grid)), dtype=int)
    for t in range(horizon - 1, -1, -1):
        each = trans @ value
        best = each.max(axis=0)
        choice[t] = np.argmax(each >= best - 1e-9, axis=0)  # the calmest of equals
        value = best
        fixed = np.einsum("kij,kj->ki", trans, fixed)
    at = np.log(start)
    chance = float(np.interp(at, np.log(grid), value))
    return grid, choice, chance, np.array([np.interp(at, np.log(grid), f) for f in fixed])


def run(market: MarketData, settings: GoalSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or GoalSettings()
    if s.initial <= 0:
        raise InputError(msg("the planner needs a starting amount above zero"))
    assets = list(market.assets)
    ppy = per_year(market.returns.index)
    daily = market.returns.to_numpy(dtype=float)
    mu = daily.mean(axis=0) * ppy
    target = (1 - s.mean_shrink) * mu + s.mean_shrink * mu.mean()
    cov = shrunk_covariance(daily) * ppy
    mixes = frontier_mixes(target, cov, market.constraints, s.mixes)
    vol = np.sqrt(np.einsum("ij,jk,ik->i", mixes, cov, mixes))
    log_mean = 12.0 * np.log(np.maximum(1.0 + mixes @ target / 12.0, 0.05)) - vol**2 / 2  # monthly compounding
    monthly = market.prices.resample("ME").last().pct_change().dropna().to_numpy(dtype=float)
    if len(monthly) < 24:
        raise InputError(msg("the planner needs at least two years of shared prices"))
    monthly = np.maximum(monthly - monthly.mean(axis=0) + target / 12.0, -0.99)
    rng = np.random.default_rng(0)
    starts = rng.integers(0, len(monthly), (s.simulations, s.horizon, 12 // BLOCK))
    rows = (starts[..., None] + np.arange(BLOCK)) % len(monthly)
    per_mix = monthly @ mixes.T
    factors = np.ones((s.simulations, s.horizon, s.mixes))
    for block in range(rows.shape[2]):
        for k in range(BLOCK):
            factors *= 1.0 + per_mix[rows[:, :, block, k]]
    moved = np.abs(mixes[:, None, :] - mixes[None, :, :]).sum(axis=2) * s.cost_bp / 1e4

    def follow(rule) -> np.ndarray:
        """Wealth of every future at each year end; ``rule(year, wealth)`` gives the mix."""
        x, path, held = np.full(s.simulations, s.initial), [np.full(s.simulations, s.initial)], None
        for t in range(s.horizon):
            k = rule(t, x)
            x = x * (1.0 - (moved[held, k] if held is not None else 0.0))
            x, held = x * factors[np.arange(s.simulations), t, k] + s.yearly, k
            path.append(x)
        return np.array(path)

    def always(k: int):
        return lambda t, x: np.full(len(x), k)

    middle = follow(always(s.mixes // 2))
    goal = float(s.goal) if s.goal else float(np.median(middle[-1]))
    grid, choice, chance, fixed = plan(log_mean, vol, s.initial, s.yearly, goal, s.horizon)
    best = int(np.argmax(fixed))
    glide = np.round(np.linspace(s.mixes - 1, 0, s.horizon)).astype(int)
    cells = np.log(grid)
    span = cells[1] - cells[0]

    def dynamic(t, x):
        return choice[t][np.clip(np.round((np.log(np.maximum(x, 1e-9)) - cells[0]) / span).astype(int), 0, len(cells) - 1)]

    names = (N_("Goal planner"), N_("Best fixed mix"), N_("Glide path"))
    paths = dict(zip(names, (follow(dynamic), follow(always(best)), follow(lambda t, x: np.full(len(x), glide[t])))))
    won = {k: float((p[-1] >= goal).mean()) for k, p in paths.items()}
    strategies = {k: {"chance": won[k], "chance_in_model": {names[0]: chance, names[1]: float(fixed[best])}.get(k),
                      "median_of_goal": float(np.median(p[-1]) / goal), "bad_case_of_goal": float(np.percentile(p[-1], 10) / goal),
                      "good_case_of_goal": float(np.percentile(p[-1], 90) / goal)} for k, p in paths.items()}
    end = market.returns.index[-1]
    growth = pd.DataFrame({k: np.median(p, axis=1) / goal for k, p in paths.items()},
                          index=pd.DatetimeIndex([end + pd.DateOffset(years=t) for t in range(s.horizon + 1)]))
    diff = won[names[0]] - won[names[1]]
    error = float(np.std((paths[names[0]][-1] >= goal).astype(float) - (paths[names[1]][-1] >= goal)) / math.sqrt(s.simulations))
    now = int(dynamic(0, np.array([s.initial]))[0])
    show = (grid >= goal * 0.05) & (grid <= goal * 2.0)
    policy = pd.DataFrame(vol[choice[:, show]].T, index=grid[show] / goal, columns=range(1, s.horizon + 1))
    table = pd.DataFrame({"mix": np.arange(1, s.mixes + 1), "expected_return": mixes @ target, "volatility": vol,
                          "chance_if_fixed": fixed, **{a: tidy(mixes[:, j]) for j, a in enumerate(assets)}})
    return MethodResult(
        KEY, TITLE, tuple(assets), dict(market.names), market.start, market.end, {**asdict(s), "goal_used": goal},
        strategies, growth,
        {"value": diff, "unit": "points of probability", "label": msg("Chance of the goal over the best fixed mix"),
         "text": msg("{chance} chance of reaching {goal} in {years} years, against {fixed} for the best fixed mix "
                     "and {glide} for a glide path", chance=number(won[names[0]], ".0%"), goal=number(goal, ",.0f"),
                     years=s.horizon, fixed=number(won[names[1]], ".0%"), glide=number(won[names[2]], ".0%")),
         "detail": msg("start with mix {mix} of {n} ({volatility} volatility); in the worst tenth of futures it ends "
                       "below {planner} of the goal, the fixed mix below {fixed}", mix=now + 1, n=s.mixes,
                       volatility=number(vol[now], ".0%"),
                       planner=number(strategies[names[0]]["bad_case_of_goal"], ".0%"),
                       fixed=number(strategies[names[1]]["bad_case_of_goal"], ".0%"))},
        {}, tables={"start": pd.DataFrame({"asset": assets, "name": [market.names.get(a, a) for a in assets],
                                           "weight": tidy(mixes[now])}), "mixes": table},
        extras={"policy": policy, "cards": [
            (msg("Goal planner's chance"), number(won[names[0]], ".0%"),
             msg("Share of {n} simulated futures that reach {goal}", n=number(s.simulations, ","),
                 goal=number(goal, ",.0f"))),
            (msg("Best fixed mix's chance"), number(won[names[1]], ".0%"),
             msg("The single mix with the highest chance, held throughout"))]},
        notes=[*market.notes, msg("Simulated futures, not a forecast: they repeat this history's risks around "
                                  "shrunken means.")],
        rf_source=market.rf_source,
        verdict_text=msg("simulated, give or take {points} points; a better chance of the goal, not a higher return",
                         points=number(2 * error * 100, ".1f")))
