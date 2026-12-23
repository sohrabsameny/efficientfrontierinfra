"""Wasserstein distributionally robust optimisation (DRO): portfolios chosen for the worst case.

The historical returns are one sample from an unknown distribution. A Wasserstein ball of radius
r around their empirical distribution holds every distribution that can be reached by moving the
historical return vectors an average Euclidean distance of at most r (type 1), or a root mean
square distance of at most r (type 2). A minimax portfolio minimises the worst case of its
objective over that ball.

Worst-case mean-CVaR (Mohajerin Esfahani and Kuhn, 2018), the portfolio marked "Wasserstein DRO":

    min_w  max_{P: W1(P, P_N) <= r}  E_P[-R'w] + rho CVaR_beta,P(-R'w)

The paper writes the loss as max_k (a_k R'w + b_k tau) with a = (-1, -1 - rho / (1 - beta)) (its
equation 26, where its tail probability alpha is 1 - beta), piecewise linear in the returns. With
Euclidean transport cost and returns allowed anywhere, its Corollary 5.1 (no support constraints)
gives the inner maximum in closed form: the historical objective plus r times the largest slope
in the dual norm, r (1 + rho / (1 - beta)) ||w||_2. So the minimax portfolio solves one convex
program that keeps all the run's limits. The worst case pushes returns in the tail further
against the portfolio: the mean return falls by r ||w||_2 and the CVaR rises by
r ||w||_2 / (1 - beta). As r grows the penalty dominates and the weights move towards equal
weights (the paper's Proposition 7.2; Pflug, Pichler and Wozabal, 2012).

The radius comes from blocked k-fold cross-validation, as in the paper's experiments (k = 5):
the returns are cut into k consecutive blocks; for each block the portfolio is fitted on the
others at every radius on a grid and scored on the held-out block (mean loss plus rho times the
CVaR, both per period); the block's radius is the one with the lowest out-of-sample cost, and the
run's radius is the average over the blocks. The grid is 0 and 1, 2, 3, 5 and 7 times 10^-3 to
10^0 of the median asset volatility per period, so daily, weekly and monthly data are treated
alike. Consecutive blocks, rather than random folds, keep the order the returns came in.

Robust mean-variance frontier (Blanchet, Chen and Zhou, 2022):

    min_w max_{P: W2(P, P_N)^2 <= delta} Var_P(R'w)  subject to  min_P E_P[R'w] >= target

Their Theorem 1 gives the worst-case standard deviation sqrt(w' S w) + sqrt(delta) ||w||_2 and
the worst-case mean m'w - sqrt(delta) ||w||_2 (Euclidean cost, so the norm is the 2-norm). The
robust frontier plots these worst-case figures for the portfolios that minimise the first for
each target of the second. Here sqrt(delta) = r, the same radius as above: a type-2 ball of radius
r lies inside the type-1 ball of radius r, because W1 <= W2. The centre's mean m and covariance S
are the run's estimates per period, so at r = 0 the robust frontier is the run's frontier.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np
import pandas as pd

from .errors import EfrontierError, InputError, OptimisationError
from .i18n import N_, Text, listing, msg, number, reason
from .model import Constraints, FrontierResult, MarketInputs, Portfolio

LABEL = N_("Wasserstein DRO")
RADIUS_UNITS = ("volatility", "return")
GRID_MULTIPLES = (0.0,) + tuple(b * 10.0**k for k in (-3, -2, -1, 0) for b in (1, 2, 3, 5, 7))
MIN_BLOCK = 20  # held-out returns per fold, at least
ROBUST_POINTS = 50


@dataclass(frozen=True)
class DROSettings:
    """``radius`` None means cross-validation; ``radius_unit`` "volatility" reads it in multiples of the
    median asset volatility per period, "return" in return units per period. ``cvar_level`` is beta
    (0.95: the CVaR is the mean loss of the worst 5% of periods)."""

    radius: float | None = None
    radius_unit: str = "volatility"
    risk_aversion: float = 1.0
    cvar_level: float = 0.95
    folds: int = 5
    robust_frontier: bool = True

    def __post_init__(self) -> None:
        if self.radius is not None and not (math.isfinite(self.radius) and self.radius >= 0):
            raise InputError(msg("the Wasserstein radius must be zero or a positive number"))
        if self.radius_unit not in RADIUS_UNITS:
            raise InputError(msg("the radius unit must be one of {choices}", choices=listing(RADIUS_UNITS)))
        if not (math.isfinite(self.risk_aversion) and self.risk_aversion >= 0):
            raise InputError(msg("the CVaR weight must be zero or a positive number"))
        if not 0.5 <= self.cvar_level < 1:
            raise InputError(msg("the CVaR level must lie between 0.5 and 1 (for example 0.95)"))
        if not 2 <= int(self.folds) <= 10:
            raise InputError(msg("cross-validation needs between 2 and 10 folds"))

    @property
    def slope(self) -> float:
        """Largest slope of the mean-CVaR loss in the returns: 1 + rho / (1 - beta)."""
        return 1.0 + self.risk_aversion / (1.0 - self.cvar_level)


# --------------------------------------------------------------------------- the objective


def cvar(losses: np.ndarray, level: float) -> float:
    """Sample CVaR at ``level`` (Rockafellar and Uryasev): min_t t + mean((L - t)+) / (1 - level)."""
    x = np.sort(np.asarray(losses, dtype=float))
    t = len(x)
    if t == 0:
        return float("nan")
    # The minimum over t is reached at an order statistic; evaluate them all with running sums.
    above = np.cumsum(x[::-1])[::-1]  # sum of x[j:]
    count = t - np.arange(t)
    values = x + (above - count * x) / ((1.0 - level) * t)
    return float(values.min())


def mean_cvar_cost(returns: np.ndarray, weights: np.ndarray, risk_aversion: float, level: float) -> float:
    """Mean loss plus ``risk_aversion`` times the CVaR of the loss, per period, on these returns."""
    losses = -(np.asarray(returns, dtype=float) @ np.asarray(weights, dtype=float))
    return float(losses.mean() + risk_aversion * cvar(losses, level))


def _limits(cp, w, constraints: Constraints) -> list:
    out = [cp.sum(w) == 1]
    lo, hi = constraints.lower, constraints.upper
    li, ui = np.flatnonzero(np.isfinite(lo)), np.flatnonzero(np.isfinite(hi))
    if li.size:
        out.append(w[li] >= lo[li])
    if ui.size:
        out.append(w[ui] <= hi[ui])
    for g in constraints.groups:
        total = cp.sum(w[constraints.group_index(g)])
        if g.min is not None:
            out.append(total >= g.min)
        if g.max is not None:
            out.append(total <= g.max)
    return out


def _conic_solvers(cp) -> list[str]:
    from .optimize.qp import SOLVER_ORDER

    installed = set(cp.installed_solvers())
    return [s for s in SOLVER_ORDER if s in installed and s != "OSQP"] or sorted(installed)  # OSQP has no cones


class MeanCVaR:
    """The worst-case mean-CVaR problem on fixed returns, compiled once and solved for any radius.

    Returns are divided by ``scale`` (and the radius with them), which leaves the optimal weights
    unchanged and keeps the solver well conditioned.
    """

    def __init__(self, returns: np.ndarray, constraints: Constraints, settings: DROSettings, scale: float):
        import cvxpy as cp

        r = np.asarray(returns, dtype=float) / scale
        t, n = r.shape
        self.cp, self.scale, self.constraints = cp, scale, constraints
        self.radius = cp.Parameter(nonneg=True)
        self.w = cp.Variable(n)
        tau = cp.Variable()
        excess = cp.Variable(t, nonneg=True)
        loss = -r @ self.w
        rho, tail = settings.risk_aversion, 1.0 - settings.cvar_level
        objective = (cp.sum(loss) / t + rho * (tau + cp.sum(excess) / (tail * t))
                     + self.radius * settings.slope * cp.norm(self.w, 2))
        self.problem = cp.Problem(cp.Minimize(objective), [excess >= loss - tau, *_limits(cp, self.w, constraints)])
        self.solvers = _conic_solvers(cp)

    def solve(self, radius: float) -> np.ndarray:
        from .optimize.qp import clean_weights

        cp = self.cp
        self.radius.value = max(float(radius), 0.0) / self.scale
        status = None
        for name in self.solvers:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    self.problem.solve(solver=name)
            except Exception:  # noqa: BLE001 - cvxpy raises SolverError and, rarely, others
                continue
            status = self.problem.status
            if status in (cp.OPTIMAL, cp.OPTIMAL_INACCURATE) and self.w.value is not None:
                return clean_weights(np.asarray(self.w.value, dtype=float), self.constraints)
            if status in (cp.UNBOUNDED, cp.UNBOUNDED_INACCURATE, cp.INFEASIBLE, cp.INFEASIBLE_INACCURATE):
                break
        if status in (cp.UNBOUNDED, cp.UNBOUNDED_INACCURATE):
            raise OptimisationError(msg("the worst-case mean-CVaR problem is unbounded: limit the positions"))
        raise OptimisationError(msg("the worst-case mean-CVaR problem was not solved (status {status})", status=status))


# --------------------------------------------------------------------------- radius


@dataclass
class CrossValidation:
    """Out-of-sample costs (per period) of each fold at each radius, and the radii they pick."""

    grid: np.ndarray
    costs: np.ndarray  # folds x radii
    fold_radii: list[float]
    radius: float
    blocks: list[tuple[int, int]]  # first and last row of each held-out block

    @property
    def folds(self) -> int:
        return len(self.fold_radii)

    def to_dict(self) -> dict:
        return {"grid": self.grid.tolist(), "mean_costs": self.costs.mean(axis=0).tolist(),
                "fold_costs": self.costs.tolist(), "fold_radii": list(self.fold_radii), "radius": self.radius,
                "held_out_blocks": [list(b) for b in self.blocks]}


def cross_validate(returns: np.ndarray, constraints: Constraints, settings: DROSettings, scale: float,
                   grid: Sequence[float]) -> CrossValidation:
    """Blocked k-fold cross-validation of the radius (k from ``settings.folds``, fewer if data are short)."""
    r = np.asarray(returns, dtype=float)
    t = len(r)
    k = min(int(settings.folds), t // MIN_BLOCK)
    if k < 2:
        raise InputError(msg("cross-validating the Wasserstein radius needs at least {least} returns and this run "
                             "has {n}; set the radius yourself", least=2 * MIN_BLOCK, n=t))
    grid = np.asarray(grid, dtype=float)
    blocks = np.array_split(np.arange(t), k)
    costs = np.empty((k, len(grid)))
    for i, held in enumerate(blocks):
        train = np.concatenate([b for j, b in enumerate(blocks) if j != i])
        model = MeanCVaR(r[train], constraints, settings, scale)
        for j, eps in enumerate(grid):
            costs[i, j] = mean_cvar_cost(r[held], model.solve(eps), settings.risk_aversion, settings.cvar_level)
    picks = [float(grid[int(np.argmin(row))]) for row in costs]
    return CrossValidation(grid, costs, picks, float(np.mean(picks)), [(int(b[0]), int(b[-1])) for b in blocks])


# --------------------------------------------------------------------------- robust mean-variance frontier


@dataclass
class RobustPoint:
    """A robust-frontier portfolio: its worst-case return and volatility a year, and its weights."""

    portfolio: Portfolio  # return, volatility and Sharpe ratio under the run's estimates
    worst_return: float
    worst_volatility: float

    def to_dict(self, assets: Sequence[str]) -> dict:
        return {**self.portfolio.to_dict(assets), "worst_case_return": self.worst_return,
                "worst_case_volatility": self.worst_volatility}


def worst_case_moments(weights: np.ndarray, inputs: MarketInputs, radius: float,
                       periods_per_year: float) -> tuple[float, float]:
    """Worst-case expected return and volatility a year over the ball of ``radius`` per period."""
    w = np.asarray(weights, dtype=float)
    shift = radius * float(np.linalg.norm(w))
    vol = float(np.sqrt(max(w @ inputs.cov @ w, 0.0)))
    return float(inputs.mu @ w) - shift * periods_per_year, vol + shift * math.sqrt(periods_per_year)


def robust_frontier(inputs: MarketInputs, constraints: Constraints, radius: float, periods_per_year: float,
                    risk_free_rate: float | None = None, points: int = ROBUST_POINTS,
                    reference: Sequence[np.ndarray] = ()) -> list[RobustPoint]:
    """Blanchet, Chen and Zhou's robust frontier at ``radius`` per period (see the module notes).

    ``reference`` portfolios (the run's frontier) bound the worst-case targets when positions are
    unlimited and the most robust return has no maximum.
    """
    import cvxpy as cp

    from .optimize.qp import clean_weights

    p = float(periods_per_year)
    mu, cov = inputs.mu / p, inputs.cov / p
    scale = float(np.sqrt(np.mean(np.diag(cov)))) or 1.0
    m, s, r = mu / scale, cov / scale**2, radius / scale
    vals, vecs = np.linalg.eigh(s)
    factor = vecs * np.sqrt(np.clip(vals, 0.0, None))  # S = F F'
    w = cp.Variable(inputs.n)
    sd = cp.norm(factor.T @ w, 2) + r * cp.norm(w, 2)
    mean = m @ w - r * cp.norm(w, 2)
    base = _limits(cp, w, constraints)
    target = cp.Parameter()
    solvers = _conic_solvers(cp)

    def solve(problem) -> np.ndarray | None:
        for name in solvers:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    problem.solve(solver=name)
            except Exception:  # noqa: BLE001
                continue
            if problem.status in (cp.OPTIMAL, cp.OPTIMAL_INACCURATE) and w.value is not None:
                return clean_weights(np.asarray(w.value, dtype=float), constraints)
            if problem.status in (cp.UNBOUNDED, cp.UNBOUNDED_INACCURATE, cp.INFEASIBLE, cp.INFEASIBLE_INACCURATE):
                return None
        return None

    def worst_mean(x: np.ndarray) -> float:
        return float(m @ x) - r * float(np.linalg.norm(x))

    w_low = solve(cp.Problem(cp.Minimize(sd), base))
    if w_low is None:
        raise OptimisationError(msg("no robust minimum-risk portfolio"))
    w_high = solve(cp.Problem(cp.Maximize(mean), base))
    low = worst_mean(w_low)
    if w_high is not None:
        high = worst_mean(w_high)
    else:  # unlimited positions: stay within the run's frontier
        high = max((worst_mean(np.asarray(x)) for x in reference), default=low)
    problem = cp.Problem(cp.Minimize(sd), [*base, mean >= target])
    out: list[RobustPoint] = []
    targets = np.linspace(low, max(high, low), max(int(points), 2))
    for i, tgt in enumerate(targets):
        if i == 0:
            x = w_low
        elif i == len(targets) - 1 and w_high is not None:
            x = w_high  # the end of the curve, where the target leaves a single feasible point
        else:
            target.value = float(tgt)
            x = solve(problem)
        if x is None:
            continue
        wr, wv = worst_case_moments(x, inputs, radius, p)
        out.append(RobustPoint(Portfolio.from_weights(x, inputs, risk_free_rate, "Robust frontier"), wr, wv))
    return out


# --------------------------------------------------------------------------- one run


@dataclass
class PathPoint:
    """The minimax portfolio at one radius of the grid: weights and in-sample costs per period."""

    radius: float
    weights: np.ndarray
    cost: float  # historical mean loss + rho CVaR
    worst_cost: float  # the same in the worst case

    def to_dict(self, assets: Sequence[str]) -> dict:
        return {"radius": self.radius, "cost": self.cost, "worst_case_cost": self.worst_cost,
                "weights": dict(zip(assets, map(float, self.weights)))}


def portfolio_stats(returns: np.ndarray, weights: np.ndarray, settings: DROSettings, radius: float) -> dict:
    """Historical and worst-case CVaR and mean-CVaR cost of one portfolio, per period."""
    w = np.asarray(weights, dtype=float)
    losses = -(np.asarray(returns, dtype=float) @ w)
    shift = radius * float(np.linalg.norm(w))
    c = cvar(losses, settings.cvar_level)
    cost = float(losses.mean()) + settings.risk_aversion * c
    return {
        "cvar_period": c,
        "worst_case_cvar_period": c + shift / (1.0 - settings.cvar_level),
        "cost_period": cost,
        "worst_case_cost_period": cost + shift * settings.slope,
    }


@dataclass
class DROResult:
    """The minimax portfolio of a run, how its radius was chosen, and the robust frontier."""

    settings: DROSettings
    radius: float  # per period, in return units
    scale: float  # median asset volatility per period
    periods_per_year: float
    portfolio: Portfolio
    path: list[PathPoint]
    returns: np.ndarray = field(repr=False)
    inputs: MarketInputs = field(repr=False)
    cv: CrossValidation | None = None
    robust: list[RobustPoint] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def radius_multiple(self) -> float:
        """The radius in multiples of the median asset volatility per period."""
        return self.radius / self.scale if self.scale > 0 else float("nan")

    @property
    def radius_from(self) -> str:
        return "cross-validation" if self.cv is not None else "setting"

    @property
    def stats(self) -> dict:
        return self.evaluate(self.portfolio.weights)

    def evaluate(self, weights: np.ndarray) -> dict:
        """Worst-case figures of any portfolio at this run's radius (return and volatility a year)."""
        w = np.asarray(weights, dtype=float)
        wr, wv = worst_case_moments(w, self.inputs, self.radius, self.periods_per_year)
        return {"radius": self.radius, "worst_case_return": wr, "worst_case_volatility": wv,
                **portfolio_stats(self.returns, w, self.settings, self.radius)}

    def radius_text(self) -> Text:
        how = msg("{folds}-fold cross-validation", folds=self.cv.folds) if self.cv is not None else msg("your setting")
        return msg("radius {radius} x the median asset volatility a period ({returns} in returns a period), from "
                   "{how}", radius=number(self.radius_multiple, ".3g"), returns=number(self.radius, ".3g"), how=how)

    def describe(self) -> Text:
        s = self.settings
        level = number(s.cvar_level, ".0%")
        if s.risk_aversion == 1:
            return msg("worst case of mean loss + CVaR {level} over a Wasserstein ball, {radius}", level=level,
                       radius=self.radius_text())
        return msg("worst case of mean loss + {weight} x CVaR {level} over a Wasserstein ball, {radius}",
                   weight=number(s.risk_aversion, "g"), level=level, radius=self.radius_text())

    def to_dict(self, assets: Sequence[str]) -> dict:
        s = self.settings
        return {
            "available": True,
            "problem": "worst-case mean-CVaR (Mohajerin Esfahani and Kuhn 2018), type-1 Wasserstein ball, Euclidean cost",
            "settings": {"radius": s.radius, "radius_unit": s.radius_unit, "risk_aversion": s.risk_aversion,
                         "cvar_level": s.cvar_level, "folds": s.folds, "robust_frontier": s.robust_frontier},
            "radius_per_period": self.radius,
            "radius_from": self.radius_from,
            "median_asset_volatility_per_period": self.scale,
            "radius_in_volatilities": self.radius_multiple,
            "periods_per_year": self.periods_per_year,
            "portfolio": {**self.portfolio.to_dict(assets), **self.stats},
            "cross_validation": self.cv.to_dict() if self.cv is not None else None,
            "path": [p.to_dict(assets) for p in self.path],
            "robust_frontier": {
                "problem": "Blanchet, Chen and Zhou (2022), type-2 Wasserstein ball of the same radius",
                "points": [p.to_dict(assets) for p in self.robust],
            },
            "notes": list(self.notes),
        }


def compute(
    returns: pd.DataFrame | np.ndarray,
    inputs: MarketInputs,
    frontier: FrontierResult,
    periods_per_year: float,
    risk_free_rate: float | None = None,
    settings: DROSettings | None = None,
) -> DROResult:
    """The worst-case mean-CVaR portfolio, its radius, its path and the robust mean-variance frontier."""
    from .dsr import _boxed, _on_cap

    settings = settings or DROSettings()
    if isinstance(returns, pd.DataFrame):
        missing = [a for a in inputs.assets if a not in returns.columns]
        if missing:
            raise InputError(msg("no returns for {missing}", missing=listing(missing)))
        returns = returns[list(inputs.assets)].to_numpy(dtype=float)
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r).all(axis=1)]
    if len(r) < 10:
        raise InputError(msg("the Wasserstein DRO needs at least 10 returns; this run has {n}", n=len(r)))
    if not periods_per_year or periods_per_year <= 0:
        raise InputError(msg("the Wasserstein DRO needs the number of return periods per year"))
    vols = r.std(axis=0, ddof=1)
    scale = float(np.median(vols[vols > 0])) if (vols > 0).any() else 1.0
    notes: list[str] = []
    # Unlimited positions are capped, as in the DSR search, so the historical problem stays bounded.
    w_front = np.array([p.weights for p in frontier.efficient]) if frontier.efficient else np.empty((0, inputs.n))
    box, cap = _boxed(frontier.constraints, w_front)
    grid = scale * np.asarray(GRID_MULTIPLES)
    cv = None
    if settings.radius is None:
        cv = cross_validate(r, box, settings, scale, grid)
        radius = cv.radius
        if cv.folds < settings.folds:
            notes.append(msg("Only {n} returns, so the radius comes from {folds} folds of at least {least} returns "
                             "each instead of {wanted}.", n=len(r), folds=cv.folds, least=MIN_BLOCK,
                             wanted=settings.folds))
        if radius == 0:
            notes.append(msg("Every fold did best out of sample at radius 0, so the worst-case portfolio is the "
                             "historical mean-CVaR optimum: the held-out data did not reward robustness here."))
    else:
        radius = float(settings.radius) * (scale if settings.radius_unit == "volatility" else 1.0)
    model = MeanCVaR(r, box, settings, scale)
    path = []
    for eps in grid:
        w = model.solve(eps)
        st = portfolio_stats(r, w, settings, eps)
        path.append(PathPoint(float(eps), w, st["cost_period"], st["worst_case_cost_period"]))
    w_best = model.solve(radius)
    if cap and _on_cap(w_best, frontier.constraints, cap):
        notes.append(msg("Short selling has no position limits here, so the search caps each position at {cap} times "
                         "capital, and the worst-case portfolio rests on that cap.", cap=number(cap, ".1f")))
    portfolio = Portfolio.from_weights(w_best, inputs, risk_free_rate, LABEL)
    robust: list[RobustPoint] = []
    if settings.robust_frontier:
        if radius > 0:
            try:
                robust = robust_frontier(inputs, box, radius, periods_per_year, risk_free_rate,
                                         reference=list(w_front))
            except EfrontierError as exc:
                notes.append(msg("No robust mean-variance frontier: {reason}.", reason=reason(exc)))
        else:
            notes.append(msg("At radius 0 the robust mean-variance frontier is the efficient frontier itself."))
    return DROResult(settings, float(radius), scale, float(periods_per_year), portfolio, path, r, inputs, cv, robust,
                     notes)
