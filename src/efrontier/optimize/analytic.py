"""Closed-form Markowitz frontier for the budget-only case (short selling allowed, no bounds).

With S the covariance matrix, mu the expected returns and 1 a vector of ones (Merton, 1972):

    A = 1'S^-1 1,   B = 1'S^-1 mu,   C = mu'S^-1 mu,   D = A C - B^2

    sigma^2(r) = (A r^2 - 2 B r + C) / D
    w(r)       = [(C - B r) S^-1 1 + (A r - B) S^-1 mu] / D
    GMV        : w = S^-1 1 / A,  r = B / A,  sigma^2 = 1 / A
    tangency   : w = S^-1 (mu - rf 1) / (B - A rf), defined only when B - A rf > 0,
                 with Sharpe ratio sqrt(C - 2 B rf + A rf^2)

Linear systems are solved through a Cholesky factorisation; S is never inverted explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import linalg

from ..errors import InputError
from ..i18n import msg, number
from ..model import Constraints, FrontierResult, MarketInputs, Portfolio

COND_WARN = 1e10


@dataclass(frozen=True)
class FrontierConstants:
    a: float
    b: float
    c: float
    d: float
    x1: np.ndarray  # S^-1 1
    xm: np.ndarray  # S^-1 mu
    condition_number: float

    @property
    def gmv_return(self) -> float:
        return self.b / self.a

    @property
    def gmv_volatility(self) -> float:
        return float(np.sqrt(1.0 / self.a))

    def volatility(self, r: np.ndarray | float) -> np.ndarray:
        r = np.asarray(r, dtype=float)
        var = (self.a * r**2 - 2 * self.b * r + self.c) / self.d
        return np.sqrt(np.clip(var, 0.0, None))

    def weights(self, r: float) -> np.ndarray:
        return ((self.c - self.b * r) * self.x1 + (self.a * r - self.b) * self.xm) / self.d

    def return_at_volatility(self, vol: float, upper: bool = True) -> float:
        """Return on the frontier at volatility ``vol`` (upper or lower branch)."""
        inside = self.d * (self.a * vol**2 - 1.0)
        half = np.sqrt(max(inside, 0.0)) / self.a
        return self.gmv_return + half if upper else self.gmv_return - half


def frontier_constants(inputs: MarketInputs) -> FrontierConstants:
    cov = inputs.cov
    if inputs.n > 1 and inputs.riskless.any():
        raise InputError(
            msg("{assets} {n|has|have} no risk, so the covariance matrix is singular and the closed-form frontier "
                "does not exist; use the qp engine", **inputs.riskless_names())
        )
    try:
        factor = linalg.cho_factor(cov, lower=True, check_finite=False)
    except linalg.LinAlgError:
        raise InputError(
            msg("covariance matrix is singular (an asset is a linear combination of others, or has zero variance), "
                "so the closed-form frontier does not exist; use a shrinkage estimator such as ledoit_wolf, remove "
                "duplicate assets, or use the qp engine")
        ) from None
    ones = np.ones(inputs.n)
    x1 = linalg.cho_solve(factor, ones, check_finite=False)
    xm = linalg.cho_solve(factor, inputs.mu, check_finite=False)
    a = float(ones @ x1)
    b = float(ones @ xm)
    c = float(inputs.mu @ xm)
    d = a * c - b * b
    eig = np.linalg.eigvalsh(cov)
    cond = float(eig[-1] / eig[0]) if eig[0] > 0 else float("inf")
    return FrontierConstants(a, b, c, d, x1, xm, cond)


def default_vol_cap(inputs: MarketInputs, gmv_vol: float) -> float:
    """Volatility up to which an unbounded frontier is traced: past the riskiest asset."""
    return float(max(1.25 * float(inputs.vol.max()), 2.0 * gmv_vol))


def analytic_frontier(
    inputs: MarketInputs,
    *,
    n_points: int = 100,
    risk_free_rate: float | None = None,
    include_inefficient: bool = True,
    vol_cap: float | None = None,
) -> FrontierResult:
    """Exact minimum-variance set when only the budget constraint applies."""
    if n_points < 2:
        raise InputError(msg("n_points must be at least 2"))
    k = frontier_constants(inputs)
    warnings: list[str] = []
    if k.condition_number > COND_WARN:
        warnings.append(
            msg("covariance matrix is ill-conditioned (condition number {condition_number}); frontier weights may be "
                "unstable, consider the ledoit_wolf estimator", condition_number=number(k.condition_number, ".2e"))
        )
    rf = risk_free_rate
    constraints = Constraints.unconstrained(inputs.assets)
    gmv = Portfolio.from_weights(k.x1 / k.a, inputs, rf, label="GMV")

    degenerate = k.d <= 1e-12 * max(k.a * k.c, k.b * k.b, 1e-300)
    if degenerate:
        warnings.append(msg("all assets have the same expected return, so the frontier is a single point (the GMV)"))
        efficient = [gmv]
        inefficient: list[Portfolio] = []
    else:
        cap = vol_cap if vol_cap is not None else default_vol_cap(inputs, gmv.volatility)
        cap = max(cap, gmv.volatility * (1 + 1e-6))
        r_top = k.return_at_volatility(cap, upper=True)
        r_grid = np.linspace(k.gmv_return, r_top, n_points)
        efficient = [gmv] + [Portfolio.from_weights(k.weights(r), inputs, rf) for r in r_grid[1:]]
        inefficient = []
        if include_inefficient:
            r_bot = k.return_at_volatility(cap, upper=False)
            m = max(n_points // 2, 10)
            inefficient = [Portfolio.from_weights(k.weights(r), inputs, rf) for r in np.linspace(k.gmv_return, r_bot, m)[1:]]

    tangency = None
    if rf is not None:
        s = k.b - k.a * rf
        if not degenerate and s > 1e-12 * (abs(k.b) + abs(k.a * rf) + 1e-300):
            tangency = Portfolio.from_weights((k.xm - rf * k.x1) / s, inputs, rf, label="Tangency")
        else:
            warnings.append(
                msg("the risk-free rate ({rf}) is not below the GMV return ({gmv_return}); with unrestricted short "
                    "selling the Sharpe ratio has no maximum, so no tangency portfolio is reported",
                    rf=number(rf, ".4%"), gmv_return=number(k.gmv_return, ".4%"))
            )

    return FrontierResult(
        assets=inputs.assets,
        engine="analytic",
        efficient=efficient,
        inefficient=inefficient,
        gmv=gmv,
        max_return=None,
        tangency=tangency,
        risk_free_rate=rf,
        constraints=constraints,
        warnings=warnings,
    )
