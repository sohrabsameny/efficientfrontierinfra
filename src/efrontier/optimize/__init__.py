"""Frontier engines and the dispatcher that picks one."""

from __future__ import annotations

from ..errors import InputError
from ..i18n import listing, msg
from ..model import Constraints, FrontierResult, MarketInputs
from .analytic import FrontierConstants, analytic_frontier, frontier_constants
from .qp import qp_frontier
from .portfolios import (
    LABELS as REFERENCE_LABELS,
    REFERENCE,
    Reference,
    at_return,
    at_volatility,
    equal_weight,
    inverse_volatility,
    max_diversification,
    max_utility,
    reference_portfolios,
    risk_parity,
)
from .sampling import random_portfolios

ENGINES = ("auto", "analytic", "qp")


def compute_frontier(
    inputs: MarketInputs,
    constraints: Constraints | None = None,
    *,
    risk_free_rate: float | None = None,
    n_points: int = 100,
    engine: str = "auto",
    include_inefficient: bool = True,
    solver: str | None = None,
) -> FrontierResult:
    """Compute the minimum-variance set for ``inputs`` under ``constraints``.

    ``constraints`` defaults to long-only (every weight in [0, 1]). ``engine="auto"`` uses the
    closed form when only the budget constraint applies and the QP engine otherwise.
    """
    if constraints is None:
        constraints = Constraints.long_only(inputs.assets)
    if tuple(constraints.assets) != tuple(inputs.assets):
        raise InputError(msg("constraints and inputs must list the same assets in the same order"))
    engine = (engine or "auto").lower()
    if engine not in ENGINES:
        raise InputError(msg("unknown engine '{engine}'; choose one of {engines}", engine=engine,
                             engines=listing(ENGINES)))
    if engine == "auto":  # the closed form needs an invertible covariance: no riskless asset
        engine = "analytic" if constraints.is_budget_only and not inputs.riskless.any() else "qp"
    if engine == "analytic":
        if not constraints.is_budget_only:
            raise InputError(
                msg("the analytic engine supports only the budget constraint (short selling allowed, no bounds, no "
                    "groups); use engine 'qp' for these constraints")
            )
        return analytic_frontier(
            inputs, n_points=n_points, risk_free_rate=risk_free_rate, include_inefficient=include_inefficient
        )
    return qp_frontier(
        inputs,
        constraints,
        n_points=n_points,
        risk_free_rate=risk_free_rate,
        include_inefficient=include_inefficient,
        solver=solver,
    )


__all__ = [
    "ENGINES",
    "REFERENCE",
    "REFERENCE_LABELS",
    "Reference",
    "at_return",
    "at_volatility",
    "equal_weight",
    "inverse_volatility",
    "max_diversification",
    "max_utility",
    "reference_portfolios",
    "risk_parity",
    "FrontierConstants",
    "analytic_frontier",
    "compute_frontier",
    "frontier_constants",
    "qp_frontier",
    "random_portfolios",
]
