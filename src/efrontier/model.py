"""Core value types: market inputs, constraints, portfolios and frontier results.

All return and risk figures are annualised decimals (0.08 means 8% a year).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

import numpy as np
import pandas as pd

from .errors import InputError
from .i18n import listing, msg, number

# Relative tolerance used to decide whether a symmetric matrix is positive semi-definite.
PSD_REL_TOL = 1e-8
#: An asset whose volatility is below this fraction of the most volatile asset's counts as riskless
#: (a fixed-growth unit measured weekly, cash typed in with zero volatility).
RISKLESS_REL = 1e-6
#: Portfolio volatility below this (annualised) is zero for the Sharpe ratio: no ratio is reported.
VOL_EPS = 1e-9


def _names(assets: Iterable[object]) -> tuple[str, ...]:
    names = tuple(str(a) for a in assets)
    if not names:
        raise InputError(msg("at least one asset is required"))
    seen: set[str] = set()
    dupes: set[str] = set()
    for name in names:
        if name in seen:
            dupes.add(name)
        seen.add(name)
    if dupes:
        raise InputError(msg("duplicate asset names: {dupes}", dupes=listing(sorted(dupes))))
    return names


def _frozen(a: np.ndarray) -> np.ndarray:
    a = np.array(a, dtype=float, copy=True)
    a.setflags(write=False)
    return a


# --------------------------------------------------------------------------- inputs


@dataclass(frozen=True)
class MarketInputs:
    """Annualised expected returns ``mu`` and covariance ``cov`` for named assets."""

    assets: tuple[str, ...]
    mu: np.ndarray
    cov: np.ndarray

    def __post_init__(self) -> None:
        names = _names(self.assets)
        n = len(names)
        mu = np.asarray(self.mu, dtype=float).reshape(-1)
        cov = np.asarray(self.cov, dtype=float)
        if mu.shape != (n,):
            raise InputError(msg("expected {n} expected returns, got {size}", n=n, size=mu.size))
        if cov.shape != (n, n):
            raise InputError(msg("expected a {n}x{n} covariance matrix, got {shape}", n=n, shape=cov.shape))
        if not (np.isfinite(mu).all() and np.isfinite(cov).all()):
            raise InputError(msg("expected returns and covariance must be finite numbers"))
        scale = float(np.max(np.abs(cov))) or 1.0
        if float(np.max(np.abs(cov - cov.T))) > 1e-8 * scale:
            raise InputError(msg("covariance matrix must be symmetric"))
        cov = 0.5 * (cov + cov.T)
        if (np.diag(cov) < 0).any():
            raise InputError(msg("covariance matrix has negative variances"))
        eig = np.linalg.eigvalsh(cov)
        if eig[0] < -PSD_REL_TOL * max(eig[-1], 1e-300):
            raise InputError(
                msg("covariance matrix is not positive semi-definite (smallest eigenvalue {value})",
                    value=number(eig[0], ".3e"))
            )
        object.__setattr__(self, "assets", names)
        object.__setattr__(self, "mu", _frozen(mu))
        object.__setattr__(self, "cov", _frozen(cov))

    # ---- constructors

    @classmethod
    def from_vol_corr(
        cls,
        assets: Sequence[str],
        mu: Sequence[float],
        vol: Sequence[float],
        corr: Sequence[Sequence[float]] | None = None,
    ) -> MarketInputs:
        """Build inputs from expected returns, volatilities and a correlation matrix.

        ``corr`` defaults to the identity (uncorrelated assets).
        """
        n = len(assets)
        vol_a = np.asarray(vol, dtype=float).reshape(-1)
        if vol_a.shape != (n,):
            raise InputError(msg("expected {n} volatilities, got {size}", n=n, size=vol_a.size))
        if (vol_a < 0).any():
            raise InputError(msg("volatilities must be non-negative"))
        c = np.eye(n) if corr is None else np.asarray(corr, dtype=float)
        if c.shape != (n, n):
            raise InputError(msg("expected a {n}x{n} correlation matrix, got {shape}", n=n, shape=c.shape))
        if not np.allclose(np.diag(c), 1.0, atol=1e-9):
            raise InputError(msg("correlation matrix must have ones on the diagonal"))
        if (np.abs(c) > 1 + 1e-12).any():
            raise InputError(msg("correlations must lie in [-1, 1]"))
        if not np.allclose(c, c.T, atol=1e-12):
            raise InputError(msg("correlation matrix must be symmetric"))
        cov = c * np.outer(vol_a, vol_a)
        return cls(tuple(assets), np.asarray(mu, dtype=float), cov)

    # ---- views

    @property
    def n(self) -> int:
        return len(self.assets)

    @property
    def vol(self) -> np.ndarray:
        return np.sqrt(np.clip(np.diag(self.cov), 0.0, None))

    @property
    def riskless(self) -> np.ndarray:
        """Assets with (numerically) no risk: volatility at most ``RISKLESS_REL`` of the largest."""
        v = self.vol
        top = float(v.max()) if v.size else 0.0
        return v <= RISKLESS_REL * top if top > 0 else np.ones(self.n, dtype=bool)

    def riskless_names(self) -> dict:
        """The assets without risk, as the values of a message about them."""
        names = [a for a, r in zip(self.assets, self.riskless) if r]
        return {"assets": listing(names), "n": len(names)}

    @property
    def corr(self) -> np.ndarray:
        v = self.vol
        with np.errstate(divide="ignore", invalid="ignore"):
            c = self.cov / np.outer(v, v)
        c[~np.isfinite(c)] = 0.0
        np.fill_diagonal(c, 1.0)
        return c

    def index_of(self, asset: str) -> int:
        try:
            return self.assets.index(asset)
        except ValueError:
            raise InputError(msg("unknown asset '{asset}'; known: {names}", asset=asset,
                                 names=listing(self.assets))) from None

    def subset(self, assets: Sequence[str]) -> MarketInputs:
        idx = [self.index_of(a) for a in assets]
        return MarketInputs(tuple(assets), self.mu[idx], self.cov[np.ix_(idx, idx)])

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            {"expected_return": self.mu, "volatility": self.vol}, index=pd.Index(self.assets, name="asset")
        )

    def portfolio(self, weights: Sequence[float], risk_free_rate: float | None = None, label: str | None = None):
        return Portfolio.from_weights(weights, self, risk_free_rate=risk_free_rate, label=label)


# --------------------------------------------------------------------------- constraints


@dataclass(frozen=True)
class GroupConstraint:
    """Bounds on the total weight of a group of assets, for example ``crypto <= 0.3``."""

    name: str
    members: tuple[str, ...]
    min: float | None = None
    max: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "members", tuple(self.members))
        if not self.members:
            raise InputError(msg("group '{name}' has no members", name=self.name))
        if self.min is None and self.max is None:
            raise InputError(msg("group '{name}' needs a min, a max or both", name=self.name))
        if self.min is not None and self.max is not None and self.min > self.max:
            raise InputError(msg("group '{name}': min {min} exceeds max {max}", name=self.name, min=self.min,
                                 max=self.max))


@dataclass(frozen=True)
class Constraints:
    """Linear constraints on portfolio weights.

    The budget constraint (weights sum to one) is always applied. ``lower`` and ``upper`` hold
    per-asset bounds, with ``-inf`` and ``+inf`` meaning unbounded.
    """

    assets: tuple[str, ...]
    lower: np.ndarray
    upper: np.ndarray
    groups: tuple[GroupConstraint, ...] = ()

    def __post_init__(self) -> None:
        names = _names(self.assets)
        n = len(names)
        lo = np.asarray(self.lower, dtype=float).reshape(-1)
        hi = np.asarray(self.upper, dtype=float).reshape(-1)
        if lo.shape != (n,) or hi.shape != (n,):
            raise InputError(msg("lower and upper bounds must have one entry per asset"))
        if np.isnan(lo).any() or np.isnan(hi).any():
            raise InputError(msg("bounds must not be NaN; use -inf or +inf for no bound"))
        bad = [names[i] for i in np.flatnonzero(lo > hi)]
        if bad:
            raise InputError(msg("lower bound exceeds upper bound for: {bad}", bad=listing(bad)))
        for g in self.groups:
            missing = [m for m in g.members if m not in names]
            if missing:
                raise InputError(msg("group '{name}' refers to unknown assets: {missing}", name=g.name,
                                     missing=listing(missing)))
        if lo.sum() > 1 + 1e-12:
            raise InputError(msg("lower bounds sum to {sum} > 1, so no portfolio is feasible",
                                 sum=number(lo.sum(), ".4f")))
        if hi.sum() < 1 - 1e-12:
            raise InputError(msg("upper bounds sum to {sum} < 1, so no portfolio is feasible",
                                 sum=number(hi.sum(), ".4f")))
        object.__setattr__(self, "assets", names)
        object.__setattr__(self, "lower", _frozen(lo))
        object.__setattr__(self, "upper", _frozen(hi))
        object.__setattr__(self, "groups", tuple(self.groups))

    # ---- constructors

    @classmethod
    def long_only(cls, assets: Sequence[str], max_weight: float = 1.0) -> Constraints:
        n = len(assets)
        return cls(tuple(assets), np.zeros(n), np.full(n, float(max_weight)))

    @classmethod
    def unconstrained(cls, assets: Sequence[str]) -> Constraints:
        n = len(assets)
        return cls(tuple(assets), np.full(n, -np.inf), np.full(n, np.inf))

    @classmethod
    def build(
        cls,
        assets: Sequence[str],
        *,
        short_selling: bool = False,
        default_bounds: tuple[float | None, float | None] | None = None,
        bounds: Mapping[str, tuple[float | None, float | None]] | None = None,
        groups: Iterable[GroupConstraint] = (),
    ) -> Constraints:
        """Build constraints from the configuration vocabulary.

        Without ``default_bounds``, long-only means every weight in [0, 1] and short selling means
        no per-asset bounds at all. ``None`` inside a bound pair means "no bound on that side".
        """
        names = _names(assets)
        n = len(names)
        if default_bounds is None:
            default_bounds = (None, None) if short_selling else (0.0, 1.0)
        lo_d, hi_d = _bound_pair(default_bounds)
        if not short_selling and lo_d < 0:
            raise InputError(msg("default lower bound is negative but short_selling is false"))
        lo = np.full(n, lo_d)
        hi = np.full(n, hi_d)
        for asset, pair in (bounds or {}).items():
            if asset not in names:
                raise InputError(msg("bounds refer to unknown asset '{asset}'; known: {names}", asset=asset,
                                     names=listing(names)))
            i = names.index(asset)
            lo[i], hi[i] = _bound_pair(pair)
            if not short_selling and lo[i] < 0:
                raise InputError(msg("negative lower bound for '{asset}' but short_selling is false", asset=asset))
        return cls(names, lo, hi, tuple(groups))

    # ---- queries

    @property
    def n(self) -> int:
        return len(self.assets)

    @property
    def is_budget_only(self) -> bool:
        """True when only the budget constraint applies (the classic closed-form case)."""
        return bool(np.isneginf(self.lower).all() and np.isposinf(self.upper).all() and not self.groups)

    @property
    def allows_short(self) -> bool:
        return bool((self.lower < 0).any())

    def group_index(self, group: GroupConstraint) -> np.ndarray:
        return np.array([self.assets.index(m) for m in group.members], dtype=int)

    def max_violation(self, weights: Sequence[float]) -> float:
        """Largest violation of any constraint by ``weights`` (0 when feasible)."""
        w = np.asarray(weights, dtype=float)
        v = [abs(w.sum() - 1.0)]
        v.append(float(np.max(np.clip(self.lower - w, 0, None), initial=0.0)))
        v.append(float(np.max(np.clip(w - self.upper, 0, None), initial=0.0)))
        for g in self.groups:
            s = w[self.group_index(g)].sum()
            if g.min is not None:
                v.append(max(g.min - s, 0.0))
            if g.max is not None:
                v.append(max(s - g.max, 0.0))
        return float(max(v))

    def describe(self) -> dict:
        def _f(x: float) -> float | None:
            return None if not np.isfinite(x) else float(x)

        return {
            "budget": "sum of weights = 1",
            "short_selling": self.allows_short or bool(np.isneginf(self.lower).any()),
            "bounds": {a: [_f(lo), _f(hi)] for a, lo, hi in zip(self.assets, self.lower, self.upper)},
            "groups": [
                {"name": g.name, "members": list(g.members), "min": g.min, "max": g.max} for g in self.groups
            ],
        }


def _bound_pair(pair: tuple[float | None, float | None] | Sequence[float | None]) -> tuple[float, float]:
    if pair is None or len(pair) != 2:
        raise InputError(msg("a bound must be a pair [lower, upper], got {pair}", pair=repr(pair)))
    lo = -np.inf if pair[0] is None else float(pair[0])
    hi = np.inf if pair[1] is None else float(pair[1])
    if lo > hi:
        raise InputError(msg("lower bound {lo} exceeds upper bound {hi}", lo=lo, hi=hi))
    return lo, hi


# --------------------------------------------------------------------------- results


@dataclass(frozen=True)
class Portfolio:
    """A fully invested portfolio with its annualised expected return and volatility."""

    weights: np.ndarray
    expected_return: float
    volatility: float
    sharpe: float | None = None
    label: str | None = None

    @classmethod
    def from_weights(
        cls,
        weights: Sequence[float],
        inputs: MarketInputs,
        risk_free_rate: float | None = None,
        label: str | None = None,
    ) -> Portfolio:
        w = np.asarray(weights, dtype=float).reshape(-1)
        if w.shape != (inputs.n,):
            raise InputError(msg("expected {n} weights, got {size}", n=inputs.n, size=w.size))
        ret = float(inputs.mu @ w)
        var = float(w @ inputs.cov @ w)
        vol = float(np.sqrt(max(var, 0.0)))
        sharpe = None
        if risk_free_rate is not None and vol > VOL_EPS:
            sharpe = (ret - risk_free_rate) / vol
        return cls(_frozen(w), ret, vol, sharpe, label)

    def weights_dict(self, assets: Sequence[str]) -> dict[str, float]:
        return {a: float(x) for a, x in zip(assets, self.weights)}

    def to_dict(self, assets: Sequence[str]) -> dict:
        return {
            "label": self.label,
            "expected_return": self.expected_return,
            "volatility": self.volatility,
            "sharpe": self.sharpe,
            "weights": self.weights_dict(assets),
        }


@dataclass
class FrontierResult:
    """The minimum-variance set of a universe under constraints.

    ``efficient`` runs from the global minimum-variance (GMV) portfolio upwards in expected
    return. ``inefficient`` holds the lower branch, from the GMV downwards.
    """

    assets: tuple[str, ...]
    engine: str
    efficient: list[Portfolio]
    inefficient: list[Portfolio]
    gmv: Portfolio
    max_return: Portfolio | None
    tangency: Portfolio | None
    risk_free_rate: float | None
    constraints: Constraints
    warnings: list[str] = field(default_factory=list)
    info: dict = field(default_factory=dict)

    def to_frame(self, branch: str = "efficient") -> pd.DataFrame:
        """One row per frontier portfolio: return, volatility, Sharpe and weights."""
        pts = {"efficient": self.efficient, "inefficient": self.inefficient}.get(branch)
        if pts is None:
            raise InputError(msg("branch must be 'efficient' or 'inefficient'"))
        rows = []
        for p in pts:
            row = {"expected_return": p.expected_return, "volatility": p.volatility, "sharpe": p.sharpe}
            row.update({f"w_{a}": float(x) for a, x in zip(self.assets, p.weights)})
            rows.append(row)
        return pd.DataFrame(rows)

    def summary(self) -> dict:
        return {
            "engine": self.engine,
            "points": len(self.efficient),
            "risk_free_rate": self.risk_free_rate,
            "gmv": self.gmv.to_dict(self.assets),
            "max_return": None if self.max_return is None else self.max_return.to_dict(self.assets),
            "tangency": None if self.tangency is None else self.tangency.to_dict(self.assets),
            "constraints": self.constraints.describe(),
            "warnings": list(self.warnings),
            "info": dict(self.info),
        }
