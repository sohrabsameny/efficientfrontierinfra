"""From price histories to annualised expected returns and covariance.

Pipeline: clean and window each series, choose the return frequency, align the assets on common
dates (or common period ends), compute simple returns, estimate the periodic mean and
covariance, then annualise by the number of return periods per year.

Choices made here:

* Simple (not log) returns, because portfolio returns are linear in weights only for simple returns.
* Arithmetic means annualised as ``mean * P`` and covariances as ``cov * P``, the usual
  one-period mean-variance convention.
* Daily alignment keeps only dates on which every asset has a price (an inner join). No price is
  forward-filled, so a weekend move in a crypto asset is captured in its Friday-to-Monday return
  rather than hidden behind stale equity prices.
* Weekly, monthly and quarterly returns use each asset's last price in each period, aligned on
  the period ends. This is how monthly or quarterly data of your own (a fund's NAV, say) meets
  daily market data. If any asset is coarser than the requested frequency, every asset is
  measured at that coarser frequency, with a warning; ``frequency: auto`` does this silently.
* For daily data, ``P`` is inferred from the dates (close to 252 on an exchange calendar, close
  to 365 for assets that trade every day). Weekly uses 365.25 / 7, monthly 12 and quarterly 4.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Mapping

import numpy as np
import pandas as pd

from .errors import InputError
from .frequency import (
    PUBLICATION_LAG_DAYS, RANK, SLACK_DAYS, WORDS, coarsest, detect_frequency, periods_per_year, resample_rule,
)
from .i18n import day, listing, msg, number
from .model import RISKLESS_REL, MarketInputs

FREQUENCIES = ("auto", "daily", "weekly", "monthly", "quarterly")
MEAN_METHODS = ("historical", "ewma")
COV_METHODS = ("sample", "ledoit_wolf", "ewma")
DEFAULT_HALFLIFE = {"daily": 126.0, "weekly": 26.0, "monthly": 12.0, "quarterly": 8.0}
WEEKLY_PPY = 365.25 / 7.0
MONTHLY_PPY = 12.0
STALE_DAYS = 30
#: Lag-1 autocorrelation of returns above which a series looks smoothed (an index of averaged
#: sales, an appraised NAV): its measured volatility understates its risk.
SMOOTHED_AUTOCORR = 0.5


@dataclass(frozen=True)
class EstimationSettings:
    frequency: str = "daily"
    mean: str = "historical"
    covariance: str = "sample"
    halflife: float | None = None
    periods_per_year: float | None = None
    expected_returns: Mapping[str, float] = field(default_factory=dict)
    min_observations: int = 30

    def __post_init__(self) -> None:
        if self.frequency not in FREQUENCIES:
            raise InputError(msg("{name} must be one of {choices}", name="frequency", choices=listing(FREQUENCIES)))
        if self.mean not in MEAN_METHODS:
            raise InputError(msg("{name} must be one of {choices}", name="mean", choices=listing(MEAN_METHODS)))
        if self.covariance not in COV_METHODS:
            raise InputError(msg("{name} must be one of {choices}", name="covariance", choices=listing(COV_METHODS)))
        if self.halflife is not None and self.halflife <= 0:
            raise InputError(msg("{name} must be positive", name="halflife"))
        if self.periods_per_year is not None and self.periods_per_year <= 0:
            raise InputError(msg("{name} must be positive", name="periods_per_year"))

    def halflife_for(self, frequency: str) -> float:
        return float(self.halflife or DEFAULT_HALFLIFE.get(frequency, 26.0))


@dataclass
class EstimationResult:
    inputs: MarketInputs
    prices: pd.DataFrame
    returns: pd.DataFrame
    periods_per_year: float
    diagnostics: dict
    warnings: list[str]


# --------------------------------------------------------------------------- alignment


def _clean_series(s: pd.Series) -> pd.Series:
    s = pd.Series(s, dtype=float).dropna()
    idx = pd.DatetimeIndex(s.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    s.index = idx.normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s[s > 0]


def prepare_series(
    series: Mapping[str, pd.Series], start: date | None = None, end: date | None = None
) -> tuple[dict[str, pd.Series], dict[str, dict], list[str]]:
    """Clean and window each series; report coverage, native frequency and stale histories."""
    if not series:
        raise InputError(msg("no price series to align"))
    cleaned: dict[str, pd.Series] = {}
    coverage: dict[str, dict] = {}
    for key, s in series.items():
        s = _clean_series(s)
        if start is not None:
            s = s[s.index >= pd.Timestamp(start)]
        if end is not None:
            s = s[s.index <= pd.Timestamp(end)]
        if len(s) < 2:
            raise InputError(
                msg("'{asset}' has {n} {n|price|prices} inside the window; widen the window or check its history",
                    asset=key, n=len(s))
            )
        cleaned[key] = s
        coverage[key] = {
            "first_date": s.index[0].date().isoformat(),
            "last_date": s.index[-1].date().isoformat(),
            "observations": int(s.size),
            "weekend_share": round(float((s.index.day_of_week >= 5).mean()), 4),
            "native_frequency": detect_frequency(s.index),
        }
    warnings: list[str] = []
    latest = max(s.index[-1] for s in cleaned.values())
    for key, s in cleaned.items():
        lag = (latest - s.index[-1]).days
        native = coverage[key]["native_frequency"]
        if lag > STALE_DAYS and native in ("monthly", "quarterly") and lag <= PUBLICATION_LAG_DAYS[native]:
            warnings.append(
                msg("{asset}: {frequency} data published with a lag; its last value is for {date}, {n} days before "
                    "the other assets, so the common window ends there", asset=key, frequency=WORDS[native],
                    date=day(s.index[-1]), n=lag)
            )
        elif lag > STALE_DAYS:
            warnings.append(
                msg("{asset}: prices stop on {date}, {n} days before the other assets (delisted or no longer "
                    "updated?); the common window ends there", asset=key, date=day(s.index[-1]), n=lag)
            )
    return cleaned, coverage, warnings


def _no_overlap(cleaned: Mapping[str, pd.Series]) -> InputError:
    firsts = {k: s.index[0] for k, s in cleaned.items()}
    lasts = {k: s.index[-1] for k, s in cleaned.items()}
    late = max(firsts, key=firsts.get)
    early = min(lasts, key=lasts.get)
    if firsts[late] > lasts[early]:
        return InputError(
            msg("{early}'s prices end on {end} but {late}'s start on {start}: these assets never overlap; remove "
                "one, or check that the right symbol was chosen", early=early, end=day(lasts[early]), late=late,
                start=day(firsts[late]))
        )
    return InputError(
        msg("the assets have fewer than two common dates (different calendars or sparse data); try weekly or monthly "
            "frequency")
    )


def join_daily(cleaned: Mapping[str, pd.Series]) -> pd.DataFrame:
    frame = pd.concat(dict(cleaned), axis=1, join="inner").dropna(how="any")
    if frame.shape[0] < 2:
        raise _no_overlap(cleaned)
    return frame


def join_periods(cleaned: Mapping[str, pd.Series], frequency: str, native: Mapping[str, str]) -> pd.DataFrame:
    """Each asset's last price in each period, aligned on period ends.

    For an asset sampled more finely than ``frequency`` (daily prices into monthly returns), a final
    period that is not finished yet is dropped. An asset already at that frequency (monthly NAVs)
    has one observation per period, which counts as complete.
    """
    rule = resample_rule(frequency)
    slack = SLACK_DAYS[frequency]
    parts = {}
    for key, s in cleaned.items():
        r = s.resample(rule).last().dropna()
        if RANK[native[key]] < RANK[frequency] and len(r) and (r.index[-1] - s.index[-1]).days > slack:
            r = r.iloc[:-1]  # the last period is not complete yet
        parts[key] = r
    frame = pd.concat(parts, axis=1, join="inner").dropna(how="any")
    if frame.shape[0] < 2:
        raise _no_overlap(cleaned)
    return frame


def align_prices(
    series: Mapping[str, pd.Series],
    start: date | None = None,
    end: date | None = None,
) -> tuple[pd.DataFrame, dict, list[str]]:
    """Inner-join daily price series on common dates within [start, end]."""
    cleaned, coverage, warnings = prepare_series(series, start, end)
    frame = join_daily(cleaned)
    warnings = warnings + _window_warnings(frame, coverage, start, end)
    return frame, coverage, warnings


_TOLERANCE_DAYS = {"daily": 4, "weekly": 10, "monthly": 35, "quarterly": 100}


def _window_warnings(frame: pd.DataFrame, coverage: Mapping[str, dict], start, end, frequency: str = "daily") -> list[str]:
    out = []
    common_start = frame.index[0]
    tol = _TOLERANCE_DAYS.get(frequency, 4)
    if start is not None and (common_start - pd.Timestamp(start)).days > max(45, tol):
        limiting = [k for k, c in coverage.items() if pd.Timestamp(c["first_date"]) >= common_start - pd.Timedelta(int(tol), unit="D")]
        out.append(msg("common history starts on {date} rather than {start}; limited by {assets}",
                       date=day(common_start), start=day(start), assets=listing(limiting)))
    return out


def mixed_calendars(coverage: Mapping[str, dict]) -> list[str]:
    """Assets that trade at weekends, when others in the set do not (otherwise [])."""
    weekend = [k for k, c in coverage.items() if c["weekend_share"] > 0.05 and c.get("native_frequency", "daily") == "daily"]
    weekday = [k for k, c in coverage.items() if c["weekend_share"] < 0.01 and c.get("native_frequency", "daily") == "daily"]
    return weekend if (weekend and weekday) else []


def resample_prices(prices: pd.DataFrame, frequency: str) -> pd.DataFrame:
    """Aligned daily prices to period ends (last price of each period; incomplete final period dropped)."""
    if frequency == "daily":
        return prices
    cleaned = {c: prices[c].dropna() for c in prices.columns}
    return join_periods(cleaned, frequency, {c: "daily" for c in prices.columns})


def infer_periods_per_year(prices_index: pd.DatetimeIndex, frequency: str) -> float:
    return periods_per_year(frequency, prices_index)

# --------------------------------------------------------------------------- estimators


def _ewma_weights(t: int, halflife: float) -> np.ndarray:
    lam = 0.5 ** (1.0 / halflife)
    w = lam ** np.arange(t - 1, -1, -1, dtype=float)  # most recent observation has weight 1
    return w / w.sum()


def estimate_mean(returns: np.ndarray, method: str = "historical", halflife: float = 126.0) -> np.ndarray:
    x = np.asarray(returns, dtype=float)
    if method == "historical":
        return x.mean(axis=0)
    if method == "ewma":
        return _ewma_weights(x.shape[0], halflife) @ x
    raise InputError(msg("{name} must be one of {choices}", name="mean", choices=listing(MEAN_METHODS)))


def ewma_covariance(returns: np.ndarray, halflife: float) -> np.ndarray:
    x = np.asarray(returns, dtype=float)
    w = _ewma_weights(x.shape[0], halflife)
    m = w @ x
    d = x - m
    return (d * w[:, None]).T @ d


def ledoit_wolf_constant_correlation(returns: np.ndarray) -> tuple[np.ndarray, float]:
    """Ledoit-Wolf shrinkage towards the constant-correlation matrix.

    Ledoit and Wolf (2004), "Honey, I shrunk the sample covariance matrix", Journal of Portfolio
    Management 30(4). This follows the authors' reference code (covCor): the sample matrix uses
    1/T normalisation; the target keeps every variance and sets each correlation to the average
    sample correlation. Returns the shrunk covariance and the shrinkage intensity in [0, 1].
    """
    x = np.asarray(returns, dtype=float)
    t, n = x.shape
    x = x - x.mean(axis=0)
    sample = x.T @ x / t
    var = np.diag(sample).copy()
    if (var <= 0).any():
        raise InputError(msg("an asset has zero return variance in the window; Ledoit-Wolf shrinkage is undefined"))
    if n == 1:
        return sample, 0.0
    sd = np.sqrt(var)
    corr = sample / np.outer(sd, sd)
    r_bar = (corr.sum() - n) / (n * (n - 1))
    prior = r_bar * np.outer(sd, sd)
    np.fill_diagonal(prior, var)
    y = x**2
    phi_mat = y.T @ y / t - sample**2
    phi = phi_mat.sum()
    theta = (x**3).T @ x / t - var[:, None] * sample
    np.fill_diagonal(theta, 0.0)
    rho = np.trace(phi_mat) + r_bar * np.sum(np.outer(1.0 / sd, sd) * theta)
    gamma = float(np.linalg.norm(sample - prior, "fro") ** 2)
    shrinkage = 0.0 if gamma <= 0 else float(min(1.0, max(0.0, (phi - rho) / gamma / t)))
    return shrinkage * prior + (1 - shrinkage) * sample, shrinkage


def riskless_columns(returns: np.ndarray, rel: float = RISKLESS_REL) -> np.ndarray:
    """Columns whose returns (numerically) never vary, such as a fixed-growth unit measured weekly."""
    x = np.asarray(returns, dtype=float)
    sd = x.std(axis=0) if len(x) else np.zeros(x.shape[1])
    top = float(sd.max()) if sd.size else 0.0
    return sd <= rel * top if top > 0 else np.ones(x.shape[1], dtype=bool)


def estimate_covariance(
    returns: np.ndarray, method: str = "sample", halflife: float = 126.0
) -> tuple[np.ndarray, float | None]:
    """Covariance of the returns. Riskless columns get exactly zero variance and covariance (no
    rounding noise), and shrinkage applies to the other assets only."""
    x = np.asarray(returns, dtype=float)
    if x.ndim == 2 and x.shape[1] > 1:
        still = riskless_columns(x)
        if still.any():
            n = x.shape[1]
            cov = np.zeros((n, n))
            if still.all():
                return cov, None
            risky = ~still
            block, shrinkage = estimate_covariance(x[:, risky], method, halflife)
            cov[np.ix_(risky, risky)] = block
            return cov, shrinkage
    if method == "sample":
        return np.atleast_2d(np.cov(x, rowvar=False, ddof=1)), None
    if method == "ledoit_wolf":
        return ledoit_wolf_constant_correlation(x)
    if method == "ewma":
        return ewma_covariance(x, halflife), None
    raise InputError(msg("{name} must be one of {choices}", name="covariance", choices=listing(COV_METHODS)))


# --------------------------------------------------------------------------- driver


def choose_frequency(requested: str, native: Mapping[str, str]) -> tuple[str, str | None]:
    """The frequency returns are measured at, and a warning when it differs from the request."""
    slowest = coarsest(native.values())
    if slowest == "annual":
        annual = [k for k, f in native.items() if f == "annual"]
        raise InputError(msg("{assets} {n|has|have} only annual data; at least quarterly is needed",
                             assets=listing(annual), n=len(annual)))
    if requested == "auto":
        return slowest, None
    if RANK[requested] < RANK[slowest]:
        coarse = [k for k, f in native.items() if f == slowest]
        return slowest, msg("{assets} {n|has|have} {frequency} data, so returns are measured {frequency} for every "
                            "asset (requested {requested})", assets=listing(coarse), n=len(coarse),
                            frequency=WORDS[slowest], requested=WORDS[requested])
    return requested, None


def estimate_inputs(
    prices: Mapping[str, pd.Series] | pd.DataFrame,
    settings: EstimationSettings | None = None,
    *,
    start: date | None = None,
    end: date | None = None,
) -> EstimationResult:
    """Annualised expected returns and covariance from price histories (one series per asset)."""
    settings = settings or EstimationSettings()
    series = {str(c): prices[c] for c in prices.columns} if isinstance(prices, pd.DataFrame) else dict(prices)
    cleaned, coverage, warnings = prepare_series(series, start, end)
    native = {k: c["native_frequency"] for k, c in coverage.items()}
    frequency, note = choose_frequency(settings.frequency, native)
    if note:
        warnings.append(note)
    if frequency == "daily":
        sampled = join_daily(cleaned)
        weekend_traders = mixed_calendars(coverage)
        if weekend_traders:
            warnings.append(
                msg("mixed trading calendars ({assets} trade at weekends): daily returns are measured between common "
                    "dates and closing times differ; weekly frequency reduces this bias",
                    assets=listing(weekend_traders))
            )
    else:
        sampled = join_periods(cleaned, frequency, native)
    warnings += _window_warnings(sampled, coverage, start, end, frequency)
    returns = sampled.pct_change().iloc[1:].dropna(how="any")
    assets = tuple(series.keys())
    n_obs, n = returns.shape
    needed = max(settings.min_observations, n + 1)
    if n_obs < needed:
        raise InputError(
            msg("only {n} {frequency} returns are available on common dates; at least {needed} are needed (widen the "
                "window, use a finer frequency, lower min_observations, or drop the asset with the shortest history)",
                n=n_obs, frequency=WORDS[frequency], needed=needed)
        )
    ppy = float(settings.periods_per_year or periods_per_year(frequency, sampled.index))
    x = returns.to_numpy()
    hl = settings.halflife_for(frequency)
    mu_p = estimate_mean(x, settings.mean, hl)
    cov_p, shrinkage = estimate_covariance(x, settings.covariance, hl)
    mu = mu_p * ppy
    cov = cov_p * ppy
    estimated_mu = dict(zip(assets, mu.tolist()))
    overridden = []
    for key, value in settings.expected_returns.items():
        if key not in assets:
            raise InputError(msg("expected_returns override for unknown asset '{key}'; known: {assets}", key=key,
                                 assets=listing(assets)))
        mu[assets.index(key)] = float(value)
        overridden.append(key)

    inputs = MarketInputs(assets, mu, cov)
    still = [a for a, r in zip(assets, riskless_columns(x)) if r]
    if still and len(still) < n:
        warnings.append(
            msg("{assets} {n|does|do} not vary from one {frequency} return to the next: riskless here, so the "
                "frontier starts from it, the maximum Sharpe ratio has no limit while it earns more than the "
                "risk-free rate, and reference portfolios that divide by risk are skipped", assets=listing(still),
                n=len(still), frequency=WORDS[frequency])
        )
    if n_obs < 10 * n:
        warnings.append(
            msg("{n} observations for {assets} assets: estimates are noisy; consider a longer window or the "
                "ledoit_wolf covariance estimator", n=n_obs, assets=n)
        )
    zero_share = (returns == 0).mean()
    for key in assets:
        if zero_share[key] > 0.25:
            warnings.append(msg("{asset}: {share} of returns are exactly zero (stale or illiquid prices?)", asset=key,
                                share=number(zero_share[key], ".0%")))
    moving = [a for a, r in zip(assets, riskless_columns(x)) if not r]
    for key in moving:
        ac = float(returns[key].autocorr(lag=1)) if n_obs > 3 else float("nan")
        if np.isfinite(ac) and ac > SMOOTHED_AUTOCORR:
            warnings.append(
                msg("{asset}: returns are strongly autocorrelated (lag-1 correlation {correlation}), as in smoothed "
                    "or appraisal-based series; its volatility, and so its risk, is understated", asset=key,
                    correlation=number(ac, ".2f"))
            )
    corr = inputs.corr
    for i in range(n):
        for j in range(i + 1, n):
            if corr[i, j] > 0.995:
                warnings.append(msg("{first} and {second} are almost perfectly correlated ({correlation})",
                                    first=assets[i], second=assets[j], correlation=number(corr[i, j], ".4f")))
    eig = np.linalg.eigvalsh(cov)
    cond = float(eig[-1] / eig[0]) if eig[0] > 0 else float("inf")
    diagnostics = {
        "window": {"start": sampled.index[0].date().isoformat(), "end": sampled.index[-1].date().isoformat()},
        "frequency": frequency,
        "requested_frequency": settings.frequency,
        "native_frequency": native,
        "observations": int(n_obs),
        "periods_per_year": ppy,
        "periods_per_year_source": "override" if settings.periods_per_year else ("inferred" if frequency == "daily" else "fixed"),
        "mean_method": settings.mean,
        "covariance_method": settings.covariance,
        "halflife": hl if "ewma" in (settings.mean, settings.covariance) else None,
        "shrinkage": shrinkage,
        "condition_number": cond,
        "coverage": coverage,
        "estimated_expected_returns": estimated_mu,
        "overridden_expected_returns": overridden,
        "zero_return_share": {k: float(zero_share[k]) for k in assets},
    }
    return EstimationResult(inputs, sampled, returns, ppy, diagnostics, warnings)
