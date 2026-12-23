"""Deflated Sharpe ratio (DSR) and the portfolio that maximises it.

Choosing the best of many portfolios on one data set flatters the winner: even without skill, the
best of many tries shows a positive Sharpe ratio. The deflated Sharpe ratio (Bailey and López de
Prado, 2014) is the probability that the chosen portfolio's true Sharpe ratio beats SR0, the best
that the same search would show without skill, allowing for skewness and fat tails.

For T periodic returns with Sharpe ratio SR per period (excess over the per-period risk-free
rate, standard deviation with T - 1), skewness g3 and kurtosis g4 (3 for a normal distribution):

    PSR(SR*) = Phi( (SR - SR*) sqrt(T - 1) / sqrt(1 - g3 SR + (g4 - 1) / 4 SR^2) )
    DSR      = PSR(SR0)

Where SR0 comes from:

* ``simulated`` (the default): the search itself, run without skill. Each asset's mean excess
  return is removed, the return rows are resampled with replacement (``simulations`` times,
  200 by default, with a fixed seed), and on each resample the constrained maximum-Sharpe search
  runs again (a homogenised QP compiled once with cvxpy parameters). SR0 is the average best
  Sharpe ratio; its standard error and the implied N, the number of independent tries whose
  expected best with V = 1/(T - 1) is the same, are reported. An optimiser searching every mix of
  the assets is not a fixed number of separate tries, so this measures directly what the paper's
  formula approximates.
* From an N, with the paper's formula SR0 = sqrt(V) E[max of N independent standard normals]:
  ``assets`` (N = the number of assets), ``effective_assets`` (the participation ratio of the
  correlation eigenvalues, (sum of eigenvalues)^2 / (sum of squared eigenvalues) = k^2 / (sum of
  squared correlations): 1 when all k assets move together, k when they are uncorrelated), or
  your own N (``trials``), for example to count every configuration you tried. The effective
  count misses the low-variance directions in which an optimiser finds spurious Sharpe ratio, so
  it deflates too little as the universe grows. Frontier points do not count separately:
  neighbouring points are near copies, and the paper's average-correlation count,
  N = rho + (1 - rho) M, would grow with the number of plotted points M.
* V, used with an N, is by default 1/(T - 1): the variance of a Sharpe ratio estimate when the
  true ratio is zero, whatever the skewness and kurtosis. The paper uses the variance of the Sharpe
  ratios across your trials; you can give that figure instead (annualised, as in the paper's
  example V = 1/2).
* E[max] is computed exactly, as the integral of 1 - Phi(x)^N over x > 0 minus that of Phi(x)^N
  over x < 0, which holds for any N >= 1 (0 at N = 1). The paper's closed form,
  (1 - gamma) Phi^-1(1 - 1/N) + gamma Phi^-1(1 - 1/(N e)), approximates it for large N: within 1%
  at N = 100, but it turns negative near N = 1. ``expected_max_closed_form`` keeps it for checks.

Skewness and kurtosis are moment estimators (m3 / m2^1.5 and m4 / m2^2), for which
1 - g3 SR + (g4 - 1) / 4 SR^2 can never be negative.

The maximum-DSR portfolio is found among all portfolios that meet your constraints (SLSQP with an
analytic gradient of the DSR z-score, started from the frontier's best point, the in-sample
maximum-Sharpe portfolio, the best random portfolios and equal weights), or only among the
frontier points. The DSR scores realised returns over the estimation window. With historical
means the result sits on or next to the maximum-Sharpe portfolio; when expected returns come from
EWMA or your views, it can sit inside the frontier.

Track record needed: the number of returns after which the DSR would reach the confidence level
c at the same Sharpe ratio, skewness and kurtosis. With V = 1/(T - 1) (and the simulated SR0,
which scales the same way), SR0 itself shrinks as T grows, so
T = 1 + ((Phi^-1(c) sqrt(D) + E[max]) / SR)^2 with D = 1 - g3 SR + (g4 - 1) / 4 SR^2; with your
own V it is the minimum track record length of Bailey and López de Prado (2012),
T = 1 + D (Phi^-1(c) / (SR - SR0))^2.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np
import pandas as pd

from .errors import EfrontierError, InputError
from .i18n import N_, Listing, Number, Text, listing, msg, number
from .model import Constraints, FrontierResult, MarketInputs, Portfolio

EULER_GAMMA = 0.5772156649015329
MIN_OBSERVATIONS = 10
SEARCHES = ("all", "frontier")
SR0_SOURCES = ("simulated", "assets", "effective_assets")
LABEL = N_("Max DSR")
RANDOM_STARTS = 3


def probability(p: float | None) -> Text | Number:
    """A probability as a percentage with one decimal, rounded down, so that a value just below the
    confidence level never reads as reaching it (0.9496 shows as 94.9%, not 95.0%)."""
    if p is None or not np.isfinite(p):
        return msg("n/a")
    return Number(f"{math.floor(float(p) * 1000.0 + 1e-9) / 10.0:.1f}%")


def _ndtr(z):
    from scipy.special import ndtr

    return ndtr(z)


def _ndtri(p):
    from scipy.special import ndtri

    return ndtri(p)


# --------------------------------------------------------------------------- statistics


def expected_max(n: float) -> float:
    """Expected maximum of ``n`` independent standard normal variables, for any real ``n >= 1``.

    Uses E[max] = int_0^inf (1 - Phi(x)^n) dx - int_-inf^0 Phi(x)^n dx (Phi^n is the distribution
    function of the maximum). Exact for every ``n``, where the paper's closed form is a large-``n``
    approximation.
    """
    from scipy.integrate import quad
    from scipy.special import log_ndtr

    n = float(n)
    if not math.isfinite(n) or n < 1:
        raise InputError(msg("the number of trials must be a finite number of at least 1, got {n}", n=n))
    if n == 1.0:
        return 0.0
    mode = float(_ndtri(1.0 - 1.0 / n)) if n > 1 else 0.0
    edge = max(mode + 9.0, 1.0)  # beyond this, 1 - Phi^n is below 1e-15 for any n

    def above(x: float) -> float:
        return -math.expm1(n * float(log_ndtr(x)))

    def below(x: float) -> float:
        return math.exp(n * float(log_ndtr(x)))

    head, _ = quad(above, 0.0, edge, points=[max(mode, 0.0)] if 0.0 < mode < edge else None, limit=200)
    tail, _ = quad(above, edge, np.inf, limit=100)
    neg, _ = quad(below, -np.inf, 0.0, limit=200)
    return head + tail - neg


def expected_max_closed_form(n: float) -> float:
    """The paper's large-``n`` approximation of ``expected_max`` (Bailey and López de Prado, 2014)."""
    n = float(n)
    if n <= 1:
        raise InputError(msg("the closed form needs more than one trial"))
    return float((1 - EULER_GAMMA) * _ndtri(1 - 1 / n) + EULER_GAMMA * _ndtri(1 - 1 / (n * math.e)))


def psr_z(sharpe, benchmark, observations, skewness, kurtosis):
    """z-score of the probabilistic Sharpe ratio (all Sharpe ratios per period, kurtosis 3 for normal)."""
    sr = np.asarray(sharpe, dtype=float)
    d = 1.0 - np.asarray(skewness, dtype=float) * sr + (np.asarray(kurtosis, dtype=float) - 1.0) / 4.0 * sr**2
    return (sr - benchmark) * np.sqrt(observations - 1.0) / np.sqrt(np.maximum(d, 1e-12))


def psr(sharpe, benchmark, observations, skewness, kurtosis):
    """Probabilistic Sharpe ratio: probability that the true per-period Sharpe ratio exceeds ``benchmark``."""
    return _ndtr(psr_z(sharpe, benchmark, observations, skewness, kurtosis))


def effective_trials(returns: np.ndarray) -> float:
    """Effective number of independent series: the participation ratio of the correlation eigenvalues.

    Equal to k^2 / (sum of squared correlations) for the k columns with some variance; 1 when they
    move together, k when they are uncorrelated.
    """
    r = np.asarray(returns, dtype=float)
    if r.ndim != 2 or r.shape[0] < 3:
        return 1.0
    keep = r.std(axis=0) > 0
    k = int(keep.sum())
    if k <= 1:
        return 1.0
    c = np.corrcoef(r[:, keep], rowvar=False)
    return float(max(1.0, k * k / float(np.sum(c * c))))


def sample_moments(x: np.ndarray, rf: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per column: Sharpe ratio (excess over ``rf``, standard deviation with T - 1), skewness, kurtosis.

    Columns without variance get NaN.
    """
    x = np.asarray(x, dtype=float)
    if x.ndim == 1:
        x = x[:, None]
    t = x.shape[0]
    mean = x.mean(axis=0)
    d = x - mean
    m2 = np.mean(d**2, axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        ok = m2 > 1e-300
        sd = np.sqrt(m2 * t / (t - 1.0))
        sharpe = np.where(ok, (mean - rf) / sd, np.nan)
        skew = np.where(ok, np.mean(d**3, axis=0) / m2**1.5, np.nan)
        kurt = np.where(ok, np.mean(d**4, axis=0) / m2**2, np.nan)
    return sharpe, skew, kurt


def _sharpe_columns(x: np.ndarray) -> np.ndarray:
    """The Sharpe ratio of each column, as ``sample_moments`` gives it, without the higher moments."""
    t = x.shape[0]
    mean = x.mean(axis=0)
    m2 = np.mean((x - mean) ** 2, axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(m2 > 1e-300, mean / np.sqrt(m2 * t / (t - 1.0)), np.nan)


# --------------------------------------------------------------------------- settings and benchmark


@dataclass(frozen=True)
class DSRSettings:
    """How SR0 is set, the confidence level and where the best portfolio is searched.

    ``sr0_from``: ``simulated`` (the default; the no-skill best of your own search), ``assets``
    (N = the number of assets) or ``effective_assets`` (N = the participation ratio). ``trials``
    (your own N) overrides it. ``trials_variance`` (annualised V) applies whenever SR0 comes from
    an N; the simulation does not need it.
    """

    sr0_from: str = "simulated"
    trials: float | None = None
    trials_variance: float | None = None
    confidence: float = 0.95
    search: str = "all"
    simulations: int = 200
    seed: int = 0

    def __post_init__(self) -> None:
        if self.sr0_from not in SR0_SOURCES:
            raise InputError(msg("{name} must be one of {choices}", name="sr0_from", choices=listing(SR0_SOURCES)))
        if self.trials is not None and not (math.isfinite(self.trials) and self.trials >= 1):
            raise InputError(msg("the number of trials must be at least 1"))
        if self.trials_variance is not None and not (math.isfinite(self.trials_variance) and self.trials_variance > 0):
            raise InputError(msg("the variance of the trials' Sharpe ratios must be a positive number"))
        if not 0.5 < self.confidence < 1:
            raise InputError(msg("the confidence level must lie strictly between 0.5 and 1"))
        if self.search not in SEARCHES:
            raise InputError(msg("{name} must be one of {choices}", name="search", choices=listing(SEARCHES)))
        if not 20 <= int(self.simulations) <= 5000:
            raise InputError(msg("the number of simulations must lie between 20 and 5000"))

    @property
    def simulated(self) -> bool:
        return self.trials is None and self.sr0_from == "simulated"


@dataclass(frozen=True)
class Benchmark:
    """What a portfolio's realised Sharpe ratio is compared with (all ratios per period).

    For a simulated SR0, ``trials`` is the implied N: the number of independent tries whose
    expected best, with V = 1/(T - 1), equals the simulated SR0.
    """

    observations: int
    periods_per_year: float
    rf_period: float
    trials: float
    trials_from: str  # "simulated", "assets", "effective assets" or "setting"
    number_of_assets: int
    effective_assets: float
    variance: float
    variance_from: str  # "no skill" (1/(T - 1)) or "setting"
    expected_max: float
    sr0: float
    confidence: float
    simulations: int = 0
    sr0_se: float | None = None  # Monte Carlo standard error of a simulated SR0

    @property
    def sr0_annual(self) -> float:
        return self.sr0 * math.sqrt(self.periods_per_year)

    @property
    def sr0_se_annual(self) -> float | None:
        return None if self.sr0_se is None else self.sr0_se * math.sqrt(self.periods_per_year)

    def trials_text(self) -> Text:
        n = Number(f"{self.trials:.1f}".rstrip("0").rstrip("."))
        if self.trials_from == "simulated":
            return msg("SR0 from {simulations} no-skill resamples of your search (implied N = {n})",
                       simulations=self.simulations, n=n)
        if self.trials_from == "assets":
            return msg("N = {n} assets", n=n)
        if self.trials_from == "effective assets":
            return msg("N = {n} effective assets", n=n)
        return msg("N = {n} (your setting)", n=n)

    def sr0_text(self) -> Text:
        sr0 = number(self.sr0_annual, ".2f")
        if self.sr0_se_annual is None:
            return msg("SR0 {sr0} a year", sr0=sr0)
        return msg("SR0 {sr0} ± {error} a year", sr0=sr0, error=number(self.sr0_se_annual, ".2f"))

    def describe(self) -> Listing:
        return listing([self.trials_text(), self.sr0_text(), msg("{n} returns", n=number(self.observations, ",")),
                        msg("{confidence} confidence", confidence=number(self.confidence, ".0%"))])

    def to_dict(self) -> dict:
        return {
            "observations": self.observations,
            "periods_per_year": self.periods_per_year,
            "risk_free_rate_per_period": self.rf_period,
            "trials": self.trials,
            "trials_from": self.trials_from,
            "number_of_assets": self.number_of_assets,
            "effective_assets": self.effective_assets,
            "trials_variance_per_period": self.variance,
            "trials_variance_annual": self.variance * self.periods_per_year,
            "variance_from": self.variance_from,
            "expected_max_of_trials": self.expected_max,
            "sr0_per_period": self.sr0,
            "sr0_annual": self.sr0_annual,
            "sr0_standard_error_annual": self.sr0_se_annual,
            "simulations": self.simulations,
            "confidence": self.confidence,
        }


def implied_trials(expected: float) -> float:
    """The N whose ``expected_max`` equals ``expected`` (1 when ``expected`` is 0 or less)."""
    if not expected > 0:
        return 1.0
    lo, hi = 1.0, 1e15
    if expected >= expected_max(hi):
        return hi
    for _ in range(100):
        mid = math.sqrt(lo * hi)
        if expected_max(mid) < expected:
            lo = mid
        else:
            hi = mid
        if hi / lo < 1 + 1e-9:
            break
    return math.sqrt(lo * hi)


class _MaxSharpe:
    """In-sample maximum-Sharpe weights under fixed constraints, re-solved for new means and covariances.

    The homogenised problem (minimise y'Sy with mu'y = 1, sum(y) = k >= 0, every limit scaled by
    k, then w = y / k) is compiled once with cvxpy parameters, so each resample is a quick solve.
    """

    def __init__(self, constraints: Constraints):
        import cvxpy as cp

        from .optimize.qp import SOLVER_ORDER

        n = constraints.n
        self.cp = cp
        self.mu = cp.Parameter(n)
        self.factor = cp.Parameter((n, n))
        self.y = cp.Variable(n)
        self.k = cp.Variable(nonneg=True)
        y, k = self.y, self.k
        cons = [self.mu @ y == 1, cp.sum(y) == k]
        lo, hi = constraints.lower, constraints.upper
        li, hi_i = np.flatnonzero(np.isfinite(lo)), np.flatnonzero(np.isfinite(hi))
        if li.size:
            cons.append(y[li] >= lo[li] * k)
        if hi_i.size:
            cons.append(y[hi_i] <= hi[hi_i] * k)
        for g in constraints.groups:
            total = cp.sum(y[constraints.group_index(g)])
            if g.min is not None:
                cons.append(total >= g.min * k)
            if g.max is not None:
                cons.append(total <= g.max * k)
        self.problem = cp.Problem(cp.Minimize(cp.sum_squares(self.factor.T @ y)), cons)
        installed = set(cp.installed_solvers())
        self.solvers = [s for s in SOLVER_ORDER if s in installed] or sorted(installed)

    def solve(self, mu: np.ndarray, cov: np.ndarray) -> np.ndarray | None:
        scale = float(np.sqrt(np.mean(np.diag(cov)))) or 1.0  # the weights do not depend on a common scale
        c = cov / scale**2
        try:
            factor = np.linalg.cholesky(c + np.eye(len(c)) * 1e-12 * float(np.trace(c)))
        except np.linalg.LinAlgError:
            vals, vecs = np.linalg.eigh(c)
            factor = vecs * np.sqrt(np.clip(vals, 0.0, None))
        self.mu.value = np.asarray(mu, dtype=float) / scale
        self.factor.value = factor
        for name in self.solvers:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")  # "solution may be inaccurate": the status says so
                    self.problem.solve(solver=name, warm_start=True)
            except Exception:  # noqa: BLE001 - cvxpy raises SolverError and, rarely, others
                continue
            if self.problem.status in (self.cp.OPTIMAL, self.cp.OPTIMAL_INACCURATE):
                kv = float(self.k.value)
                return None if kv <= 1e-9 else np.asarray(self.y.value, dtype=float) / kv
            if self.problem.status in (self.cp.INFEASIBLE, self.cp.INFEASIBLE_INACCURATE):
                return None
        return None


def simulate_sr0(excess: np.ndarray, constraints: Constraints, simulations: int = 200,
                 seed: int = 0) -> tuple[float, float]:
    """Average best Sharpe ratio (per period) that the maximum-Sharpe search reaches without skill.

    Each asset's mean excess return is removed (no skill), the rows are resampled with
    replacement (keeping each period's cross-section, skewness and fat tails), and the same
    constrained search runs on every resample. Returns the mean of the best Sharpe ratios and its
    standard error.
    """
    from .optimize.sampling import random_weights

    null = np.asarray(excess, dtype=float)
    null = null - null.mean(axis=0)
    t, n = null.shape
    rng = np.random.default_rng(seed)
    solver = _MaxSharpe(constraints)
    # When no mix has a positive mean on a resample, the best Sharpe ratio is negative and the
    # homogenised problem has no solution; the best of these feasible portfolios stands in.
    backups = [w for w in (*random_weights(constraints, 300, seed=seed), np.full(n, 1.0 / n), *np.eye(n))
               if constraints.max_violation(w) <= 1e-9]
    backup = np.array(backups) if backups else np.empty((0, n))
    # The backups' returns on the original rows: a resample only picks rows of this matrix.
    backup_returns = null @ backup.T if len(backup) else None
    best = np.empty(simulations)
    for b in range(simulations):
        rows = rng.integers(0, t, t)
        sample = null[rows]
        w = solver.solve(sample.mean(axis=0), np.cov(sample, rowvar=False, ddof=1))
        if w is not None and np.isfinite(w).all():
            x = sample @ w
            sd = x.std(ddof=1)
            best[b] = x.mean() / sd if sd > 0 else 0.0
        elif backup_returns is not None:
            sr = _sharpe_columns(backup_returns[rows])
            best[b] = float(np.nanmax(sr)) if np.isfinite(sr).any() else 0.0
        else:
            best[b] = 0.0
    return float(best.mean()), float(best.std(ddof=1) / math.sqrt(simulations))


def make_benchmark(returns: np.ndarray, periods_per_year: float, rf_annual: float | None,
                   settings: DSRSettings, constraints: Constraints | None = None) -> Benchmark:
    """SR0 for these asset returns (rows are periods) under ``settings``.

    A simulated SR0 needs the ``constraints`` the search runs under.
    """
    r = np.asarray(returns, dtype=float)
    t, n_assets = int(r.shape[0]), int(r.shape[1])
    if t < MIN_OBSERVATIONS:
        raise InputError(msg("the deflated Sharpe ratio needs at least {least} returns; this run has {n}",
                             least=MIN_OBSERVATIONS, n=t))
    if not periods_per_year or periods_per_year <= 0:
        raise InputError(msg("the deflated Sharpe ratio needs the number of return periods per year"))
    rf_period = (rf_annual or 0.0) / periods_per_year
    eff = effective_trials(r)
    common = {"observations": t, "periods_per_year": float(periods_per_year), "rf_period": rf_period,
              "number_of_assets": n_assets, "effective_assets": eff, "confidence": float(settings.confidence)}
    if settings.simulated:
        if constraints is None:
            raise InputError(msg("a simulated SR0 needs the constraints of the search"))
        sr0, se = simulate_sr0(r - rf_period, constraints, int(settings.simulations), settings.seed)
        em = sr0 * math.sqrt(t - 1.0)
        return Benchmark(trials=implied_trials(em), trials_from="simulated", variance=1.0 / (t - 1.0),
                         variance_from="no skill", expected_max=em, sr0=sr0, simulations=int(settings.simulations),
                         sr0_se=se, **common)
    if settings.trials is not None:
        n, n_from = float(settings.trials), "setting"
    elif settings.sr0_from == "assets":
        n, n_from = float(n_assets), "assets"
    else:
        n, n_from = eff, "effective assets"
    if settings.trials_variance is not None:
        v, v_from = float(settings.trials_variance) / periods_per_year, "setting"
    else:
        v, v_from = 1.0 / (t - 1.0), "no skill"
    em = expected_max(n)
    return Benchmark(trials=n, trials_from=n_from, variance=v, variance_from=v_from, expected_max=em,
                     sr0=math.sqrt(v) * em, **common)


# --------------------------------------------------------------------------- scores


@dataclass(frozen=True)
class DSRStats:
    """Realised statistics of one portfolio and its probabilistic and deflated Sharpe ratios."""

    sharpe: float  # per period
    skewness: float
    kurtosis: float
    psr0: float
    dsr: float
    z: float
    needed: float | None  # returns needed for the DSR to reach the confidence level; None: never at this SR
    observations: int
    periods_per_year: float

    @property
    def sharpe_annual(self) -> float:
        return self.sharpe * math.sqrt(self.periods_per_year)

    @property
    def needed_years(self) -> float | None:
        return None if self.needed is None else self.needed / self.periods_per_year

    def passes(self, confidence: float) -> bool:
        return bool(np.isfinite(self.dsr) and self.dsr >= confidence)

    def to_dict(self) -> dict:
        return {
            "realised_sharpe_annual": self.sharpe_annual,
            "realised_sharpe_per_period": self.sharpe,
            "skewness": self.skewness,
            "kurtosis": self.kurtosis,
            "psr_0": self.psr0,
            "dsr": self.dsr,
            "dsr_z": self.z,
            "returns_needed": self.needed,
            "years_needed": self.needed_years,
            "observations": self.observations,
        }


def _needed(sr: float, d: float, bench: Benchmark) -> float | None:
    zc = float(_ndtri(bench.confidence))
    if not (np.isfinite(sr) and np.isfinite(d)):
        return None
    if bench.variance_from == "no skill":  # SR0 = E[max] / sqrt(T - 1) shrinks as T grows
        if sr <= 0:
            return None
        return 1.0 + ((zc * math.sqrt(max(d, 0.0)) + bench.expected_max) / sr) ** 2
    if sr <= bench.sr0:
        return None
    return 1.0 + max(d, 0.0) * (zc / (sr - bench.sr0)) ** 2


def score(weights: np.ndarray, returns: np.ndarray, bench: Benchmark) -> list[DSRStats]:
    """DSR statistics for each row of ``weights`` (or one weight vector), from returns with periods as rows."""
    w = np.atleast_2d(np.asarray(weights, dtype=float))
    x = np.asarray(returns, dtype=float) @ w.T
    sr, g3, g4 = sample_moments(x, bench.rf_period)
    t = bench.observations
    d = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr**2
    z = (sr - bench.sr0) * math.sqrt(t - 1.0) / np.sqrt(np.maximum(d, 1e-12))
    p0 = psr(sr, 0.0, t, g3, g4)
    out = []
    for i in range(w.shape[0]):
        out.append(DSRStats(
            sharpe=float(sr[i]), skewness=float(g3[i]), kurtosis=float(g4[i]), psr0=float(p0[i]),
            dsr=float(_ndtr(z[i])), z=float(z[i]), needed=_needed(float(sr[i]), float(d[i]), bench),
            observations=t, periods_per_year=bench.periods_per_year,
        ))
    return out


class ZScore:
    """The DSR z-score of the weights and its gradient, for a smooth optimiser.

    With x = R w, centred d = x - mean(x), m_k = mean(d^k): d m_k / d w = (k / T) Rc' d^(k-1),
    where Rc holds the centred asset returns; the rest follows from the chain rule.
    """

    def __init__(self, returns: np.ndarray, bench: Benchmark):
        r = np.asarray(returns, dtype=float)
        self.t = r.shape[0]
        self.mu = r.mean(axis=0)
        self.rc = r - self.mu
        self.c = math.sqrt(self.t - 1.0)
        self.k = self.t / (self.t - 1.0)
        self.sr0 = bench.sr0
        self.rf = bench.rf_period

    def value_and_grad(self, w: np.ndarray) -> tuple[float, np.ndarray]:
        t, rc = self.t, self.rc
        d = rc @ w
        m2 = float(np.mean(d**2))
        if not m2 > 1e-300:
            return -1e6, np.zeros_like(w)
        m3, m4 = float(np.mean(d**3)), float(np.mean(d**4))
        s = math.sqrt(self.k * m2)
        sr = (float(self.mu @ w) - self.rf) / s
        g3, g4 = m3 / m2**1.5, m4 / m2**2
        dd = max(1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr * sr, 1e-12)
        z = (sr - self.sr0) * self.c / math.sqrt(dd)
        dm2 = (2.0 / t) * (rc.T @ d)
        dm3 = (3.0 / t) * (rc.T @ d**2)
        dm4 = (4.0 / t) * (rc.T @ d**3)
        ds = self.k * dm2 / (2.0 * s)
        dsr = self.mu / s - sr * ds / s
        dg3 = dm3 / m2**1.5 - 1.5 * m3 / m2**2.5 * dm2
        dg4 = dm4 / m2**2 - 2.0 * m4 / m2**3 * dm2
        d_dd = -g3 * dsr - sr * dg3 + sr * sr / 4.0 * dg4 + (g4 - 1.0) / 2.0 * sr * dsr
        dz = self.c * (dsr / math.sqrt(dd) - (sr - self.sr0) * d_dd / (2.0 * dd**1.5))
        return z, dz

    def __call__(self, w: np.ndarray) -> tuple[float, np.ndarray]:
        """Objective for a minimiser: minus the z-score and its gradient."""
        z, g = self.value_and_grad(np.asarray(w, dtype=float))
        return -z, -g


# --------------------------------------------------------------------------- search


def _slsqp_constraints(constraints: Constraints) -> tuple[list, list]:
    n = constraints.n
    cons: list[dict] = [{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0), "jac": lambda w: np.ones(n)}]
    for g in constraints.groups:
        a = np.zeros(n)
        a[constraints.group_index(g)] = 1.0
        if g.min is not None:
            cons.append({"type": "ineq", "fun": lambda w, a=a, m=float(g.min): float(a @ w - m), "jac": lambda w, a=a: a})
        if g.max is not None:
            cons.append({"type": "ineq", "fun": lambda w, a=a, m=float(g.max): float(m - a @ w), "jac": lambda w, a=a: -a})
    bounds = [(lo if np.isfinite(lo) else None, hi if np.isfinite(hi) else None)
              for lo, hi in zip(constraints.lower, constraints.upper)]
    return cons, bounds


def search(returns: np.ndarray, constraints: Constraints, bench: Benchmark,
           starts: Sequence[np.ndarray]) -> tuple[np.ndarray, float]:
    """Weights with the highest DSR under ``constraints``, from feasible ``starts``; returns (weights, z)."""
    from scipy.optimize import minimize

    from .optimize.qp import clean_weights

    objective = ZScore(returns, bench)
    cons, bounds = _slsqp_constraints(constraints)
    best_w: np.ndarray | None = None
    best_z = -np.inf
    for w0 in starts:
        w0 = np.asarray(w0, dtype=float)
        if not np.isfinite(w0).all() or constraints.max_violation(w0) > 1e-7:
            continue
        z0 = objective.value_and_grad(w0)[0]
        if z0 > best_z:
            best_w, best_z = w0, z0
        try:
            res = minimize(objective, w0, jac=True, method="SLSQP", bounds=bounds, constraints=cons,
                           options={"maxiter": 500, "ftol": 1e-12})
        except (ValueError, FloatingPointError):
            continue
        w = clean_weights(np.asarray(res.x, dtype=float), constraints)
        if not np.isfinite(w).all() or constraints.max_violation(w) > 1e-7:
            continue
        z = objective.value_and_grad(w)[0]
        if np.isfinite(z) and z > best_z + 1e-12:
            best_w, best_z = w, z
    if best_w is None:
        raise EfrontierError(msg("no starting portfolio for the deflated Sharpe ratio search"))
    return best_w, float(best_z)


def _sample_tangency(returns: np.ndarray, inputs: MarketInputs, constraints: Constraints,
                     rf_period: float) -> np.ndarray | None:
    """In-sample maximum-Sharpe weights from the realised mean and covariance, or None."""
    from .optimize.qp import _Model, clean_weights

    try:
        realised = MarketInputs(inputs.assets, returns.mean(axis=0), np.cov(returns, rowvar=False, ddof=1))
        w, _ = _Model(realised, constraints, None).tangency(rf_period)
    except EfrontierError:
        return None
    if w is None:
        return None
    w = clean_weights(w, constraints)
    return w if constraints.max_violation(w) <= 1e-7 else None


def _boxed(constraints: Constraints, frontier_weights: np.ndarray) -> tuple[Constraints, float]:
    """Constraints with unlimited positions capped at twice the frontier's largest position (at least 2).

    Returns the (possibly unchanged) constraints and the cap (0 when nothing was capped), so that a
    result resting on a cap can be recognised as a search that ran off towards leverage.
    """
    open_lo = ~np.isfinite(constraints.lower)
    open_hi = ~np.isfinite(constraints.upper)
    if not (open_lo.any() or open_hi.any()):
        return constraints, 0.0
    cap = max(2.0, 2.0 * float(np.max(np.abs(frontier_weights)))) if frontier_weights.size else 2.0
    lo = np.where(open_lo, -cap, constraints.lower)
    hi = np.where(open_hi, cap, constraints.upper)
    return Constraints(constraints.assets, lo, hi, constraints.groups), cap


def _on_cap(w: np.ndarray, constraints: Constraints, cap: float) -> bool:
    """True when a position that had no limit sits on the search cap."""
    tol = 1e-3 * cap
    open_lo = ~np.isfinite(constraints.lower)
    open_hi = ~np.isfinite(constraints.upper)
    return bool((open_lo & (w <= -cap + tol)).any() or (open_hi & (w >= cap - tol)).any())


# --------------------------------------------------------------------------- one run


@dataclass
class DSRResult:
    """The deflated Sharpe ratio of a run: benchmark, best portfolio and scores along the frontier."""

    benchmark: Benchmark
    best: Portfolio
    stats: DSRStats
    found_by: str  # "search" or "frontier"
    frontier: list[DSRStats]
    frontier_best: int  # index of the best efficient point
    settings: DSRSettings
    notes: list[str] = field(default_factory=list)
    returns: np.ndarray = field(default_factory=lambda: np.empty((0, 0)), repr=False)

    def evaluate(self, weights: np.ndarray) -> DSRStats:
        """Scores of any portfolio of the same assets, on the same returns and benchmark."""
        return score(weights, self.returns, self.benchmark)[0]

    @property
    def passes(self) -> bool:
        return self.stats.passes(self.benchmark.confidence)

    def verdict(self) -> Text:
        """One sentence on the best portfolio, for summaries (the benchmark is described separately)."""
        dsr, confidence = probability(self.stats.dsr), number(self.benchmark.confidence, ".0%")
        if self.passes:
            return msg("Max DSR {dsr}: passes at {confidence} confidence", dsr=dsr, confidence=confidence)
        years = self.stats.needed_years
        if years is None:
            return msg("Max DSR {dsr}: below {confidence} confidence, and more data would not lift it at this Sharpe "
                       "ratio", dsr=dsr, confidence=confidence)
        return msg("Max DSR {dsr}: below {confidence} confidence; at this Sharpe ratio it would take about {years} "
                   "years of data", dsr=dsr, confidence=confidence, years=number(years, ".1f"))

    def to_dict(self, assets: Sequence[str]) -> dict:
        return {
            "available": True,
            "settings": {"trials": self.settings.trials, "trials_variance": self.settings.trials_variance,
                         "confidence": self.settings.confidence, "search": self.settings.search},
            "benchmark": self.benchmark.to_dict(),
            "best": {**self.best.to_dict(assets), **self.stats.to_dict(), "found_by": self.found_by,
                     "passes": self.passes},
            "best_frontier_point": self.frontier_best,
            "frontier": [s.to_dict() for s in self.frontier],
            "notes": list(self.notes),
        }


def compute(
    returns: pd.DataFrame | np.ndarray,
    inputs: MarketInputs,
    frontier: FrontierResult,
    periods_per_year: float,
    risk_free_rate: float | None = None,
    settings: DSRSettings | None = None,
) -> DSRResult:
    """Score the frontier and find the portfolio with the highest deflated Sharpe ratio."""
    from .optimize.sampling import random_weights

    settings = settings or DSRSettings()
    if isinstance(returns, pd.DataFrame):
        missing = [a for a in inputs.assets if a not in returns.columns]
        if missing:
            raise InputError(msg("no returns for {missing}", missing=listing(missing)))
        returns = returns[list(inputs.assets)].to_numpy(dtype=float)
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r).all(axis=1)]
    constraints = frontier.constraints
    w_front = np.array([p.weights for p in frontier.efficient])
    box, cap = _boxed(constraints, w_front)
    # The no-skill simulation runs the search the real data gets: every mix within the limits
    # (unlimited positions capped as in the search below).
    bench = make_benchmark(r, periods_per_year, risk_free_rate, settings, box)
    front = score(w_front, r, bench)
    zs = np.array([s.z for s in front])
    if not np.isfinite(zs).any():
        raise EfrontierError(msg("no frontier portfolio has a measurable Sharpe ratio over the estimation window"))
    k = int(np.nanargmax(zs))
    notes: list[str] = []
    if settings.trials_variance is not None and bench.trials_from == "simulated":
        notes.append(msg("The variance of trial Sharpe ratios you set is used only when SR0 comes from a number of "
                         "trials; the simulated SR0 does not need it."))
    if settings.search == "frontier":
        w_best, found = w_front[k], "frontier"
    else:
        starts = [w_front[k]]
        tangency = _sample_tangency(r, inputs, constraints, bench.rf_period)
        if tangency is not None:
            starts.append(tangency)
        sample = random_weights(constraints, n=2000, seed=0)
        if len(sample):
            zr = np.array([s.z for s in score(sample, r, bench)])
            order = np.argsort(-np.nan_to_num(zr, nan=-np.inf))[:RANDOM_STARTS]
            starts += [sample[i] for i in order]
        equal = np.full(inputs.n, 1.0 / inputs.n)
        if constraints.max_violation(equal) <= 1e-9:
            starts.append(equal)
        w_best, z_best = search(r, box, bench, starts)
        found = "search"
        if cap and _on_cap(w_best, constraints, cap):
            # Unlimited positions: the search ran towards ever more leverage, so no best mix was found.
            w_best, z_best = w_front[k], zs[k]
            notes.append(msg("With short selling and no position limits, the search for the best mix kept moving to "
                             "larger positions (up to the search cap of {cap} times capital per asset), so the best "
                             "frontier point is shown instead. Set weight limits to search every mix.",
                             cap=number(cap, ".1f")))
        if z_best <= zs[k] + 1e-9:
            w_best, found = w_front[k], "frontier"
    best = Portfolio.from_weights(w_best, inputs, risk_free_rate, LABEL)
    stats = score(w_best, r, bench)[0]
    if found == "search" and stats.dsr - front[k].dsr > 0.005:
        notes.append(
            msg("The best mix lies off the frontier: DSR {dsr} against {dsr2} for the best frontier point. The "
                "frontier is built from your expected returns, while the DSR scores the realised returns.",
                dsr=probability(stats.dsr), dsr2=probability(front[k].dsr)))
    return DSRResult(bench, best, stats, found, front, k, settings, notes, r)
