"""Random feasible portfolios: visual context behind the frontier, and starting points for searches."""

from __future__ import annotations

import numpy as np

from ..model import Constraints, MarketInputs


def random_weights(constraints: Constraints, n: int = 2000, seed: int = 0, max_batches: int = 20) -> np.ndarray:
    """Up to ``n`` feasible long-only weight vectors (one per row).

    Weights come from a mixture of Dirichlet distributions (concentration 0.3 and 1.0) so that both
    concentrated and diversified portfolios appear. Portfolios that break a bound or a group limit
    are rejected. When short selling is allowed there is no natural sampling distribution, so an
    empty array is returned.
    """
    k = constraints.n
    if n <= 0 or (constraints.lower < 0).any() or not np.isfinite(constraints.lower).all():
        return np.empty((0, k))
    rng = np.random.default_rng(seed)
    kept: list[np.ndarray] = []
    total = 0
    for _ in range(max_batches):
        alpha = np.where(rng.random(n) < 0.5, 0.3, 1.0)
        w = np.vstack([rng.dirichlet(np.full(k, a)) for a in alpha])
        ok = (w >= constraints.lower - 1e-12).all(axis=1) & (w <= constraints.upper + 1e-12).all(axis=1)
        for g in constraints.groups:
            s = w[:, constraints.group_index(g)].sum(axis=1)
            if g.min is not None:
                ok &= s >= g.min - 1e-12
            if g.max is not None:
                ok &= s <= g.max + 1e-12
        w = w[ok]
        kept.append(w)
        total += len(w)
        if total >= n:
            break
    if not kept or total == 0:
        return np.empty((0, k))
    return np.vstack(kept)[:n]


def random_portfolios(
    inputs: MarketInputs,
    constraints: Constraints,
    n: int = 2000,
    seed: int = 0,
    max_batches: int = 20,
) -> np.ndarray:
    """Sample up to ``n`` feasible long-only portfolios and return an array of (volatility, return)."""
    w = random_weights(constraints, n, seed, max_batches)
    if not len(w):
        return np.empty((0, 2))
    rets = w @ inputs.mu
    vols = np.sqrt(np.einsum("ij,jk,ik->i", w, inputs.cov, w).clip(min=0.0))
    return np.column_stack([vols, rets])
