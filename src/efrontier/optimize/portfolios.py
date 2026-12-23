"""Portfolios beyond the frontier grid: reference allocations and chosen points on the frontier.

Reference allocations (compared against the frontier in charts and tables):

* equal weight: 1/N in every asset;
* inverse volatility: weights proportional to 1/sigma_i;
* risk parity (equal risk contribution): every asset contributes the same share of variance,
  long-only, found by cyclical coordinate descent (Griveau-Billion, Richard and Roncalli, 2013);
* maximum diversification: maximises sum(w_i sigma_i) / sigma_p under your constraints
  (Choueifaty and Coignard, 2008), solved as a convex QP like the tangency portfolio.

The first three ignore per-asset bounds and group limits; any breach is reported, never hidden.

Chosen points: ``at_return`` (minimum variance for a target return), ``at_volatility``
(maximum return for a target volatility) and ``max_utility`` (mean minus risk aversion times half
the variance), all under your constraints.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..errors import EfrontierError, InputError, OptimisationError
from ..i18n import N_, listing, msg, number, reason
from ..model import Constraints, MarketInputs, Portfolio
from .qp import _Model, clean_weights, is_riskless

REFERENCE = ("equal_weight", "inverse_volatility", "risk_parity", "max_diversification")
LABELS = {
    "equal_weight": N_("Equal weight"),
    "inverse_volatility": N_("Inverse volatility"),
    "risk_parity": N_("Risk parity"),
    "max_diversification": N_("Max diversification"),
}


@dataclass(frozen=True)
class Reference:
    key: str
    portfolio: Portfolio
    within_constraints: bool


def equal_weight(inputs: MarketInputs) -> np.ndarray:
    return np.full(inputs.n, 1.0 / inputs.n)


def inverse_volatility(inputs: MarketInputs) -> np.ndarray:
    vol = inputs.vol
    if inputs.n > 1 and inputs.riskless.any():
        raise InputError(msg("inverse-volatility weights divide by volatility, and {assets} {n|has|have} none",
                             **inputs.riskless_names()))
    if (vol <= 0).any():
        raise InputError(msg("inverse-volatility weights need every asset to have a positive volatility"))
    w = 1.0 / vol
    return w / w.sum()


def risk_parity(inputs: MarketInputs, budgets: np.ndarray | None = None, tol: float = 1e-12, max_sweeps: int = 10_000) -> np.ndarray:
    """Long-only weights whose risk contributions match ``budgets`` (equal by default).

    Solves y_i (S y)_i = b_i coordinate by coordinate: each step is the positive root of
    S_ii y_i^2 + c_i y_i - b_i = 0 with c_i = sum_{j != i} S_ij y_j; then w = y / sum(y).
    """
    cov = inputs.cov
    n = inputs.n
    b = np.full(n, 1.0 / n) if budgets is None else np.asarray(budgets, dtype=float)
    if n > 1 and inputs.riskless.any():
        raise InputError(msg("risk parity needs every asset to carry risk, and {assets} {n|has|have} none",
                             **inputs.riskless_names()))
    if (np.diag(cov) <= 0).any():
        raise InputError(msg("risk parity needs every asset to have a positive variance"))
    y = 1.0 / np.sqrt(np.diag(cov))
    y = y / np.sqrt(y @ cov @ y)  # start at unit volatility
    for _ in range(max_sweeps):
        y_old = y.copy()
        for i in range(n):
            c = cov[i] @ y - cov[i, i] * y[i]
            y[i] = (-c + np.sqrt(c * c + 4.0 * cov[i, i] * b[i])) / (2.0 * cov[i, i])
        if np.max(np.abs(y - y_old)) <= tol * max(1.0, np.max(np.abs(y))):
            break
    else:  # pragma: no cover - convergence is guaranteed for positive-definite matrices
        raise OptimisationError(msg("risk parity did not converge"))
    return y / y.sum()


def _model(inputs: MarketInputs, constraints: Constraints | None) -> _Model:
    constraints = constraints or Constraints.long_only(inputs.assets)
    return _Model(inputs, constraints, None)


def max_diversification(inputs: MarketInputs, constraints: Constraints | None = None) -> np.ndarray:
    if inputs.n > 1 and inputs.riskless.any():
        raise InputError(msg("the maximum-diversification portfolio is not unique when an asset has no risk "
                             "({assets} {n|has|have} none): any share of it gives the same ratio",
                             **inputs.riskless_names()))
    m = _model(inputs, constraints)
    w, note = m.max_ratio(inputs.vol, msg("maximum-diversification portfolio"))
    if w is None:
        raise OptimisationError(msg("maximum-diversification portfolio not found ({note})", note=note))
    if is_riskless(w, inputs):
        raise OptimisationError(msg("a mix of these assets has (almost) no risk, so the diversification ratio has no "
                                    "maximum"))
    return clean_weights(w, m.constraints)


def at_return(inputs: MarketInputs, constraints: Constraints | None, target: float, rf: float | None = None) -> Portfolio:
    """Minimum-variance portfolio with expected return at least ``target``."""
    m = _model(inputs, constraints)
    w = m.at_return(float(target), upward=True)
    return Portfolio.from_weights(clean_weights(w, m.constraints), inputs, rf,
                                  msg("Target return {value}", value=number(target, ".2%")))


def at_volatility(inputs: MarketInputs, constraints: Constraints | None, target: float, rf: float | None = None) -> Portfolio:
    """Highest expected return with volatility at most ``target``."""
    m = _model(inputs, constraints)
    w = m.at_volatility(float(target))
    return Portfolio.from_weights(clean_weights(w, m.constraints), inputs, rf,
                                  msg("Target volatility {value}", value=number(target, ".2%")))


def max_utility(inputs: MarketInputs, constraints: Constraints | None, risk_aversion: float, rf: float | None = None) -> Portfolio:
    if risk_aversion <= 0:
        raise InputError(msg("risk aversion must be positive"))
    m = _model(inputs, constraints)
    w = m.max_utility(float(risk_aversion))
    return Portfolio.from_weights(clean_weights(w, m.constraints), inputs, rf,
                                  msg("Risk aversion {value}", value=number(risk_aversion, "g")))


def reference_portfolios(
    inputs: MarketInputs,
    constraints: Constraints | None = None,
    rf: float | None = None,
    which: tuple[str, ...] = REFERENCE,
    skipped: dict[str, str] | None = None,
) -> dict[str, Reference]:
    """Reference allocations, each flagged when it breaks the constraints.

    A reference these inputs cannot support (inverse volatility with a riskless asset, risk parity
    or maximum diversification when some mix has no risk) raises, unless ``skipped`` is given:
    then the reason is stored there under the reference's key and the others are still built.
    """
    constraints = constraints or Constraints.long_only(inputs.assets)
    builders = {
        "equal_weight": lambda: equal_weight(inputs),
        "inverse_volatility": lambda: inverse_volatility(inputs),
        "risk_parity": lambda: risk_parity(inputs),
        "max_diversification": lambda: max_diversification(inputs, constraints),
    }
    out: dict[str, Reference] = {}
    for key in which:
        if key not in builders:
            raise InputError(msg("unknown reference portfolio '{name}'; choose from {names}", name=key,
                                 names=listing(REFERENCE)))
        try:
            w = builders[key]()
        except EfrontierError as exc:
            if skipped is None:
                raise
            skipped[key] = reason(exc)
            continue
        p = Portfolio.from_weights(w, inputs, rf, LABELS[key])
        out[key] = Reference(key, p, constraints.max_violation(w) <= 1e-7)
    return out
