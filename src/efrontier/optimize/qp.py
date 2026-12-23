"""Constrained minimum-variance frontier, solved as a sequence of convex QPs with cvxpy.

For each target return r on a grid between the GMV return and the highest feasible return:

    minimise    w' S w
    subject to  sum(w) = 1,  lower <= w <= upper,  group bounds,  mu'w >= r

Using ``mu'w >= r`` rather than an equality keeps every sub-problem strictly feasible below the
maximum return and returns only efficient (upper-branch) portfolios. The objective is written as
``||F'w||^2`` with ``S = F F'`` from an eigen-decomposition, which stays valid for singular S.

The tangency (maximum-Sharpe) portfolio uses a Charnes-Cooper style homogenisation, which turns
the ratio objective into a convex QP: minimise ``y'S y`` subject to ``(mu - rf)'y = 1``,
``sum(y) = k``, every bound and group limit scaled by ``k >= 0``; then ``w = y / k``.
"""

from __future__ import annotations

import warnings as _warnings
from typing import Sequence

import numpy as np

from ..errors import InfeasibleError, InputError, OptimisationError
from ..i18n import Text, listing, msg, number
from ..model import Constraints, FrontierResult, MarketInputs, Portfolio
from .analytic import default_vol_cap

SOLVER_ORDER = ("CLARABEL", "OSQP", "SCS")
SOLVER_OPTIONS = {
    "CLARABEL": {},
    "OSQP": {"eps_abs": 1e-10, "eps_rel": 1e-10, "max_iter": 400000, "polish": True},
    "SCS": {"eps_abs": 1e-9, "eps_rel": 1e-9, "max_iters": 400000},
}
SNAP_TOL = 1e-7


def _cvxpy():
    try:
        import cvxpy as cp
    except ImportError as exc:  # pragma: no cover - cvxpy is a hard dependency
        raise OptimisationError(msg("cvxpy is required for the qp engine: pip install cvxpy")) from exc
    return cp


def sqrt_factor(cov: np.ndarray) -> np.ndarray:
    """Return F with ``cov = F F'``, dropping numerically null directions."""
    eigval, eigvec = np.linalg.eigh(cov)
    eigval = np.clip(eigval, 0.0, None)
    keep = eigval > max(eigval.max(), 1e-300) * 1e-14
    return eigvec[:, keep] * np.sqrt(eigval[keep])


def is_riskless(w: np.ndarray, inputs: MarketInputs, rel: float = 1e-5) -> bool:
    """True when ``w`` has (numerically) no volatility next to the most volatile asset.

    Ratio portfolios (maximum Sharpe, maximum diversification) have no maximum when such a mix
    exists, and a solver then returns it with an enormous, meaningless ratio.
    """
    w = np.asarray(w, dtype=float)
    vol = float(np.sqrt(max(float(w @ inputs.cov @ w), 0.0)))
    scale = float(np.max(inputs.vol))
    return scale <= 0.0 or vol <= rel * scale * max(1.0, float(np.abs(w).sum()))


def clean_weights(w: np.ndarray, constraints: Constraints) -> np.ndarray:
    """Snap solver noise onto active bounds and restore the budget on the free coordinates."""
    w = np.asarray(w, dtype=float).copy()
    lo, hi = constraints.lower, constraints.upper
    at_lo = np.isfinite(lo) & (np.abs(w - lo) < SNAP_TOL)
    at_hi = np.isfinite(hi) & (np.abs(w - hi) < SNAP_TOL)
    w[at_lo] = lo[at_lo]
    w[at_hi] = hi[at_hi]
    free = ~(at_lo | at_hi)
    residual = 1.0 - w.sum()
    if free.any() and residual != 0.0:
        w[free] += residual / free.sum()
    return w


INFEASIBLE, UNBOUNDED, UNATTAINED = msg("infeasible"), msg("unbounded"), msg("unattained")


def _status(what: str, status: str) -> Text:
    return msg("{what}: solver status {status}", what=what, status=status)


class _Model:
    """Compiled cvxpy problems sharing one weight variable and one constraint set."""

    def __init__(self, inputs: MarketInputs, constraints: Constraints, solver: str | None):
        cp = _cvxpy()
        self.cp = cp
        self.inputs = inputs
        self.constraints = constraints
        n = inputs.n
        scale = float(np.mean(np.diag(inputs.cov))) or 1.0
        self.F = sqrt_factor(inputs.cov) / np.sqrt(scale)
        self.w = cp.Variable(n)
        self.base = [cp.sum(self.w) == 1] + self._bounds(self.w, 1.0) + self._groups(self.w, 1.0)
        self.risk = cp.sum_squares(self.F.T @ self.w)
        self.ret = inputs.mu @ self.w
        self.r = cp.Parameter()
        installed = set(cp.installed_solvers())
        if solver:
            if solver.upper() not in installed:
                raise InputError(msg("solver '{solver}' is not installed; available: {installed}", solver=solver,
                                     installed=listing(sorted(installed))))
            self.solvers = [solver.upper()]
        else:
            self.solvers = [s for s in SOLVER_ORDER if s in installed] or sorted(installed)
        self.stats = {"solves": 0, "inaccurate": 0, "solver_used": set()}
        self._up = cp.Problem(cp.Minimize(self.risk), self.base + [self.ret >= self.r])
        self._down = cp.Problem(cp.Minimize(self.risk), self.base + [self.ret <= self.r])

    # bounds scaled by a (possibly variable) budget k, for reuse in the tangency problem
    def _bounds(self, x, k) -> list:
        lo, hi = self.constraints.lower, self.constraints.upper
        out = []
        li = np.flatnonzero(np.isfinite(lo))
        hi_i = np.flatnonzero(np.isfinite(hi))
        if li.size:
            out.append(x[li] >= lo[li] * k)
        if hi_i.size:
            out.append(x[hi_i] <= hi[hi_i] * k)
        return out

    def _groups(self, x, k) -> list:
        cp = self.cp
        out = []
        for g in self.constraints.groups:
            idx = self.constraints.group_index(g)
            total = cp.sum(x[idx])
            if g.min is not None:
                out.append(total >= g.min * k)
            if g.max is not None:
                out.append(total <= g.max * k)
        return out

    def solve(self, problem, what: str) -> str:
        cp = self.cp
        last = "no solver available"
        for name in self.solvers:
            try:
                with _warnings.catch_warnings():
                    _warnings.simplefilter("ignore")
                    problem.solve(solver=name, warm_start=True, **SOLVER_OPTIONS.get(name, {}))
            except Exception as exc:  # cvxpy raises SolverError and, rarely, others
                last = f"{name}: {exc}"
                continue
            self.stats["solves"] += 1
            status = problem.status
            if status in (cp.OPTIMAL, cp.OPTIMAL_INACCURATE):
                if status == cp.OPTIMAL_INACCURATE:
                    self.stats["inaccurate"] += 1
                self.stats["solver_used"].add(name)
                return "optimal"
            if status in (cp.INFEASIBLE, cp.INFEASIBLE_INACCURATE):
                return INFEASIBLE
            if status in (cp.UNBOUNDED, cp.UNBOUNDED_INACCURATE):
                return UNBOUNDED
            last = msg("{solver}: status {status}", solver=name, status=status)
        raise OptimisationError(msg("{what}: no solver returned a solution ({last})", what=what, last=last))

    def portfolio(self, w: np.ndarray, rf: float | None, label: str | None = None) -> Portfolio:
        return Portfolio.from_weights(clean_weights(w, self.constraints), self.inputs, rf, label)

    def min_variance(self) -> np.ndarray:
        cp = self.cp
        status = self.solve(cp.Problem(cp.Minimize(self.risk), self.base), what := msg("minimum-variance portfolio"))
        if status == "infeasible":
            raise InfeasibleError(msg("the constraints admit no portfolio (check bounds and group limits)"))
        if status != "optimal":
            raise OptimisationError(_status(what, status))
        return np.asarray(self.w.value, dtype=float)

    def extreme_return(self, maximise: bool) -> float | None:
        """Highest (or lowest) feasible expected return, or None when unbounded."""
        cp = self.cp
        objective = cp.Maximize(self.ret) if maximise else cp.Minimize(self.ret)
        status = self.solve(cp.Problem(objective, self.base), what := msg("extreme-return portfolio"))
        if status == "unbounded":
            return None
        if status != "optimal":
            raise OptimisationError(_status(what, status))
        return float(self.inputs.mu @ self.w.value)

    def at_return(self, r: float, upward: bool = True) -> np.ndarray:
        self.r.value = float(r)
        problem = self._up if upward else self._down
        status = self.solve(problem, what := msg("frontier point at return {value}", value=number(r, ".6g")))
        if status != "optimal":
            raise OptimisationError(_status(what, status))
        return np.asarray(self.w.value, dtype=float)

    def return_for_volatility(self, r0: float, vol0: float, cap: float, upward: bool) -> float:
        """For unbounded frontiers: the return at which frontier volatility reaches ``cap``."""
        sign = 1.0 if upward else -1.0
        step = max(abs(r0), float(np.abs(self.inputs.mu).max()), 0.01)

        def vol_at(r: float) -> float:
            w = self.at_return(r, upward)
            return float(np.sqrt(max(w @ self.inputs.cov @ w, 0.0)))

        lo_r, hi_r = r0, r0 + sign * step
        for _ in range(60):
            if vol_at(hi_r) >= cap:
                break
            lo_r, hi_r = hi_r, r0 + sign * (abs(hi_r - r0) * 2)
        for _ in range(50):
            mid = 0.5 * (lo_r + hi_r)
            v = vol_at(mid)
            if abs(v - cap) <= 1e-4 * cap:
                return mid
            if v < cap:
                lo_r = mid
            else:
                hi_r = mid
        return 0.5 * (lo_r + hi_r)

    def max_ratio(self, numerator: np.ndarray, what: str) -> tuple[np.ndarray | None, str]:
        """Maximise ``numerator'w / sqrt(w'Sw)`` under the constraints (homogenised to a QP).

        With ``numerator = mu - rf`` this is the tangency (maximum-Sharpe) portfolio; with the asset
        volatilities it is the maximum-diversification portfolio.
        """
        cp = self.cp
        n = self.inputs.n
        y = cp.Variable(n)
        k = cp.Variable(nonneg=True)
        cons = [np.asarray(numerator, dtype=float) @ y == 1, cp.sum(y) == k] + self._bounds(y, k) + self._groups(y, k)
        status = self.solve(cp.Problem(cp.Minimize(cp.sum_squares(self.F.T @ y)), cons), what)
        if status == "infeasible":
            return None, INFEASIBLE
        if status != "optimal":
            return None, _status(what, status)
        kv = float(k.value)
        if kv <= 1e-9:
            return None, UNATTAINED
        return np.asarray(y.value, dtype=float) / kv, ""

    def tangency(self, rf: float) -> tuple[np.ndarray | None, str]:
        w, note = self.max_ratio(self.inputs.mu - rf, msg("tangency portfolio"))
        if note == "infeasible":
            return None, msg("no feasible portfolio has an expected return above the risk-free rate")
        if note == "unattained":
            return None, msg("the maximum Sharpe ratio is approached but not attained (unbounded positions), so no "
                             "tangency portfolio is reported")
        if w is not None and is_riskless(w, self.inputs):
            return None, msg("a mix of these assets has (almost) no risk yet earns more than the risk-free rate, so "
                             "the Sharpe ratio has no maximum and no tangency portfolio is reported")
        return w, note

    def at_volatility(self, vol: float) -> np.ndarray:
        """Highest expected return with volatility at most ``vol`` (a second-order cone constraint)."""
        cp = self.cp
        F_raw = sqrt_factor(self.inputs.cov)
        problem = cp.Problem(cp.Maximize(self.ret), self.base + [cp.norm(F_raw.T @ self.w) <= float(vol)])
        status = self.solve(problem, what := msg("portfolio at volatility {value}", value=number(vol, ".4g")))
        if status == "infeasible":
            raise InfeasibleError(msg("no portfolio has a volatility as low as {vol} under these constraints",
                                      vol=number(vol, ".2%")))
        if status != "optimal":
            raise OptimisationError(_status(what, status))
        return np.asarray(self.w.value, dtype=float)

    def max_utility(self, risk_aversion: float) -> np.ndarray:
        """Maximise ``mu'w - (risk_aversion / 2) w'Sw`` under the constraints."""
        cp = self.cp
        F_raw = sqrt_factor(self.inputs.cov)
        objective = cp.Maximize(self.ret - 0.5 * float(risk_aversion) * cp.sum_squares(F_raw.T @ self.w))
        status = self.solve(cp.Problem(objective, self.base), what := msg("mean-variance utility portfolio"))
        if status != "optimal":
            raise OptimisationError(_status(what, status))
        return np.asarray(self.w.value, dtype=float)


def qp_frontier(
    inputs: MarketInputs,
    constraints: Constraints,
    *,
    n_points: int = 100,
    risk_free_rate: float | None = None,
    include_inefficient: bool = True,
    solver: str | None = None,
) -> FrontierResult:
    """Minimum-variance set under linear constraints (long-only, bounds, group limits)."""
    if n_points < 2:
        raise InputError(msg("n_points must be at least 2"))
    if tuple(constraints.assets) != tuple(inputs.assets):
        raise InputError(msg("constraints and inputs must list the same assets in the same order"))
    rf = risk_free_rate
    model = _Model(inputs, constraints, solver)
    warnings: list[str] = []

    gmv = model.portfolio(model.min_variance(), rf, "GMV")
    r_gmv = gmv.expected_return
    cap = default_vol_cap(inputs, gmv.volatility)

    # ---- upper (efficient) branch
    r_max = model.extreme_return(maximise=True)
    max_ret: Portfolio | None = None
    if r_max is None:
        warnings.append(msg("the feasible set is unbounded upwards; the frontier is traced up to a volatility cap"))
        r_top = model.return_for_volatility(r_gmv, gmv.volatility, cap, upward=True)
    else:
        r_top = r_max
    span = r_top - r_gmv
    tiny = 1e-10 * (1.0 + abs(r_gmv))
    if span <= tiny:
        warnings.append(msg("the GMV portfolio already has the highest feasible return; the frontier is a single "
                            "point"))
        efficient = [gmv]
        if r_max is not None:
            max_ret = Portfolio.from_weights(gmv.weights, inputs, rf, "Max return")
    else:
        tol = 1e-7 * max(span, 1e-12)
        if r_max is not None:
            max_ret = model.portfolio(model.at_return(r_max - tol, upward=True), rf, "Max return")
        grid = np.linspace(r_gmv, r_top, n_points)
        efficient = [gmv]
        for r in grid[1:-1]:
            efficient.append(model.portfolio(model.at_return(float(r), upward=True), rf))
        efficient.append(
            max_ret if max_ret is not None else model.portfolio(model.at_return(float(r_top), upward=True), rf)
        )

    # ---- lower (inefficient) branch
    inefficient: list[Portfolio] = []
    if include_inefficient:
        r_min = model.extreme_return(maximise=False)
        r_bot = r_min if r_min is not None else model.return_for_volatility(r_gmv, gmv.volatility, cap, upward=False)
        down_span = r_gmv - r_bot
        if down_span > tiny:
            m = max(n_points // 2, 10)
            tol = 1e-7 * down_span
            grid = np.linspace(r_gmv, r_bot, m)[1:]
            for i, r in enumerate(grid):
                target = float(r) + (tol if (i == len(grid) - 1 and r_min is not None) else 0.0)
                inefficient.append(model.portfolio(model.at_return(target, upward=False), rf))

    # ---- tangency
    tangency = None
    if rf is not None:
        w_t, note = model.tangency(rf)
        if w_t is None:
            warnings.append(note)
        else:
            tangency = model.portfolio(w_t, rf, "Tangency")
            best_grid = max((p.sharpe for p in efficient if p.sharpe is not None), default=None)
            if best_grid is not None and tangency.sharpe is not None and tangency.sharpe < best_grid - 1e-6:
                warnings.append(
                    msg("tangency solve is less accurate than the frontier grid (Sharpe {sharpe} vs {grid})",
                        sharpe=number(tangency.sharpe, ".6f"), grid=number(best_grid, ".6f"))
                )

    if model.stats["inaccurate"]:
        warnings.append(msg("{n} solves finished with reduced accuracy (optimal_inaccurate)",
                            n=model.stats["inaccurate"]))
    all_points: Sequence[Portfolio] = [*efficient, *inefficient, *([tangency] if tangency else [])]
    violation = max((constraints.max_violation(p.weights) for p in all_points), default=0.0)
    info = {
        "solver": sorted(model.stats["solver_used"]),
        "solves": model.stats["solves"],
        "max_constraint_violation": violation,
        "max_feasible_return": r_max,
    }
    return FrontierResult(
        assets=inputs.assets,
        engine="qp",
        efficient=efficient,
        inefficient=inefficient,
        gmv=gmv,
        max_return=max_ret,
        tangency=tangency,
        risk_free_rate=rf,
        constraints=constraints,
        warnings=warnings,
        info=info,
    )
