"""Through time: the portfolio with the highest deflated Sharpe ratio in rolling windows.

The same assets are analysed again in windows ``years`` long (6 months, 1 year, 2 years...) and ``step``
years apart. The windows end on the run's end date and go back ``depth`` years. With the defaults, 2-year windows a year apart over
25 years, that makes 24 windows, from 2001-2003 to 2024-2026. Each window repeats the run's estimation,
frontier and deflated Sharpe ratio search on that window's prices alone. Its weights are therefore
the best mix in hindsight over that window, not a forecast.

* **History.** An asset joins a window only if its prices start by the window's start, with a
  month's grace (a twentieth of the window when shorter), and run into the window's second half. Otherwise it is *not listed* there, and the
  window is computed without it. A window needs at least two assets.
* **Risk-free rate.** It is either the run's fixed rate, or each window's own average 3-month
  Treasury bill rate (FRED ``DTB3``, secondary market). Over 25 years the bill rate ran from almost
  zero to more than 5%, and the maximum Sharpe and DSR portfolios depend on it.
* **Constraints.** The run's long-only setting, weight limits and groups apply to every window. A
  group that names an asset not listed in a window is left out of that window, with a note.
* **Change between windows** is half the sum of the absolute weight changes: the share of the
  portfolio that would have to be traded to move from one window's mix to the next.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable, Literal, Sequence

import numpy as np
import pandas as pd

from .config import RunConfig
from .data.fx import cash_rates
from .dsr import DSRSettings
from .dsr import compute as compute_dsr
from .errors import EfrontierError, InputError
from .estimation import EstimationSettings, estimate_inputs
from .i18n import Text, day, listing, msg, number, reason
from .model import Constraints, GroupConstraint
from .optimize import compute_frontier

GRACE_DAYS = 31
MAX_WINDOWS = 60
MAX_POINTS = 40  # frontier points per window: the DSR search does not need the full curve

Progress = Callable[[int, int, str], None]


def _finite(x: float | None) -> float | None:
    """``x`` as a float, or None when it is missing or not finite (JSON has no NaN)."""
    return float(x) if x is not None and math.isfinite(x) else None


def _back(d: date, years: float) -> date:
    """``d`` minus ``years``: calendar months when ``years`` is a whole number of months (6 months,
    1 year...), otherwise days (365.25 a year)."""
    months = years * 12
    if abs(months - round(months)) < 1e-9:
        return (pd.Timestamp(d) - pd.DateOffset(months=int(round(months)))).date()
    return d - timedelta(days=round(years * 365.25))


def window_bounds(end: date, years: float = 2.0, step: float = 1.0, depth: float = 25.0) -> list[tuple[date, date]]:
    """(start, end) of each window, oldest first; the oldest starts ``depth`` years before ``end``."""
    if years <= 0 or step <= 0:
        raise InputError(msg("the window length and the step must be positive"))
    if depth < years:
        raise InputError(msg("the span ({depth} years) must be at least one window ({years} years) long",
                             depth=number(depth, "g"), years=number(years, "g")))
    earliest = _back(end, depth)
    out: list[tuple[date, date]] = []
    k = 0
    while True:
        w_end = _back(end, k * step)
        w_start = _back(w_end, years)
        if w_start < earliest - timedelta(days=1):
            break
        out.append((w_start, w_end))
        k += 1
        if k > MAX_WINDOWS:
            raise InputError(msg("more than {n} windows; use a longer step or a shorter span", n=MAX_WINDOWS))
    return out[::-1]


def window_label(start: date, end: date, monthly: bool = False) -> Text:
    """"2024-2026", or "Jun 2026-Dec 2026" with ``monthly`` (and whenever both ends fall in one year)."""
    if monthly or start.year == end.year:
        return msg("{start}-{end}", start=day(start, "%b %Y"), end=day(end, "%b %Y"))
    return msg("{start}-{end}", start=number(start.year), end=number(end.year))


def whole_months(years: float) -> int | None:
    """The number of months in a length under a year, when it is a whole number."""
    months = years * 12
    return round(months) if years < 1 and abs(months - round(months)) < 1e-9 else None


def years_text(years: float) -> Text:
    """A window length or step in words: "6 months", "1 year", "2 years", "1.5 years"."""
    months = whole_months(years)
    if months is not None:
        return msg("{n} {n|month|months}", n=number(months))
    return msg("{n} {n|year|years}", n=number(years, "g"))


@dataclass
class RollingSettings:
    years: float = 2.0
    step: float = 1.0
    depth: float = 25.0
    rf: Literal["fixed", "tbill"] = "tbill"

    @property
    def monthly_labels(self) -> bool:
        """Label windows with months: windows under 2 years ("2025-2026" would read as two years), or
        lengths and steps that are not whole years (two windows could end in the same year)."""
        return self.years < 2 or not float(self.years).is_integer() or not float(self.step).is_integer()


@dataclass
class WindowResult:
    """One window: what it was computed with and its maximum-DSR portfolio (or why there is none)."""

    start: date
    end: date
    assets: tuple[str, ...]
    missing: dict[str, str]
    weights: dict[str, float]
    rf: float
    dsr: float | None = None
    psr0: float | None = None
    sharpe: float | None = None  # realised, annualised
    sr0: float | None = None  # the best Sharpe ratio expected without skill, annualised
    passes: bool | None = None
    expected_return: float | None = None
    volatility: float | None = None
    observations: int = 0
    frequency: str | None = None
    notes: list[str] = field(default_factory=list)
    error: str | None = None
    monthly: bool = False  # label with months ("Jun 2026-Dec 2026")

    @property
    def label(self) -> Text:
        return window_label(self.start, self.end, self.monthly)

    @property
    def ok(self) -> bool:
        return self.error is None

    def leader(self) -> str | None:
        if not self.ok or not self.weights:
            return None
        return max(self.weights, key=lambda a: self.weights[a])

    def to_dict(self) -> dict:
        return {
            "start": self.start.isoformat(), "end": self.end.isoformat(), "label": self.label,
            "assets": list(self.assets), "missing": dict(self.missing),
            "weights": {k: _finite(v) for k, v in self.weights.items()}, "risk_free_rate": _finite(self.rf),
            "dsr": _finite(self.dsr), "psr0": _finite(self.psr0), "sharpe": _finite(self.sharpe), "sr0": _finite(self.sr0),
            "passes": self.passes, "expected_return": _finite(self.expected_return), "volatility": _finite(self.volatility),
            "observations": self.observations, "frequency": self.frequency, "notes": list(self.notes),
            "error": self.error,
        }


@dataclass
class RollingResult:
    assets: tuple[str, ...]
    names: dict[str, str]
    settings: RollingSettings
    confidence: float
    windows: list[WindowResult]
    rf_source: str
    warnings: list[str] = field(default_factory=list)
    base_currency: str | None = "USD"

    @property
    def computed(self) -> list[WindowResult]:
        return [w for w in self.windows if w.ok]

    def turnover(self) -> list[float | None]:
        """Change from the previous computed window, aligned with ``windows`` (None for the first and failures)."""
        out: list[float | None] = []
        previous: WindowResult | None = None
        for w in self.windows:
            if not w.ok:
                out.append(None)
                continue
            if previous is None:
                out.append(None)
            else:
                out.append(0.5 * sum(abs(w.weights.get(a, 0.0) - previous.weights.get(a, 0.0)) for a in self.assets))
            previous = w
        return out

    def leads(self) -> dict[str, int]:
        counts = {a: 0 for a in self.assets}
        for w in self.computed:
            lead = w.leader()
            if lead is not None:
                counts[lead] += 1
        return counts

    def average_weights(self) -> dict[str, float]:
        done = self.computed
        if not done:
            return {a: 0.0 for a in self.assets}
        return {a: float(np.mean([w.weights.get(a, 0.0) for w in done])) for a in self.assets}

    def frame(self) -> pd.DataFrame:
        turnover = self.turnover()
        rows = []
        for w, t in zip(self.windows, turnover):
            row = {"window": w.label, "start": w.start, "end": w.end}
            row.update({a: (w.weights.get(a) if w.ok else None) for a in self.assets})
            row.update({
                "dsr": w.dsr, "passes": w.passes, "sharpe": w.sharpe, "sr0": w.sr0, "risk_free_rate": w.rf,
                "expected_return": w.expected_return, "volatility": w.volatility, "change": t,
                "observations": w.observations, "not_listed": ", ".join(w.missing), "error": w.error or "",
            })
            rows.append(row)
        return pd.DataFrame(rows)

    def summary(self) -> str:
        done = self.computed
        if not done:
            return msg("no window could be computed")
        turns = [t for t in self.turnover() if t is not None]
        parts = [msg("{done} of {n} windows computed", done=len(done), n=len(self.windows)),
                 msg("the maximum-DSR portfolio passes at {confidence} confidence in {passed}",
                     confidence=number(self.confidence, ".0%"), passed=sum(1 for w in done if w.passes))]
        if turns:
            parts.append(msg("on average {share} of the portfolio changes from one window to the next",
                             share=number(np.mean(turns), ".0%")))
        return listing(parts, "; ")

    def to_dict(self) -> dict:
        s = self.settings
        return {
            "assets": list(self.assets), "names": dict(self.names),
            "settings": {"years": s.years, "step": s.step, "depth": s.depth, "risk_free_rate": s.rf},
            "confidence": self.confidence, "risk_free_rate_source": self.rf_source,
            "base_currency": self.base_currency,
            "windows": [w.to_dict() for w in self.windows], "change": [_finite(t) for t in self.turnover()],
            "leads": self.leads(), "average_weights": {k: _finite(v) for k, v in self.average_weights().items()},
            "summary": self.summary(), "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "RollingResult":
        """The inverse of ``to_dict`` (derived fields such as ``change`` are recomputed, not read)."""
        s = d["settings"]
        windows = []
        for w in d["windows"]:
            windows.append(WindowResult(
                start=date.fromisoformat(w["start"]), end=date.fromisoformat(w["end"]), assets=tuple(w["assets"]),
                missing=dict(w["missing"]), weights={k: float(v) for k, v in w["weights"].items()},
                rf=float(w["risk_free_rate"]), dsr=w.get("dsr"), psr0=w.get("psr0"), sharpe=w.get("sharpe"),
                sr0=w.get("sr0"), passes=w.get("passes"), expected_return=w.get("expected_return"),
                volatility=w.get("volatility"), observations=int(w.get("observations") or 0),
                frequency=w.get("frequency"), notes=list(w.get("notes") or []), error=w.get("error")))
        settings = RollingSettings(years=float(s["years"]), step=float(s["step"]), depth=float(s["depth"]),
                                   rf=s["risk_free_rate"])
        for w in windows:
            w.monthly = settings.monthly_labels
        return cls(tuple(d["assets"]), dict(d["names"]), settings, float(d["confidence"]), windows,
                   d["risk_free_rate_source"], list(d.get("warnings") or []), d.get("base_currency", "USD"))


# --------------------------------------------------------------------------- computation


def _eligible(series: pd.Series, start: date, end: date) -> str | None:
    """None when the series covers the window, otherwise why it does not.

    The prices must start by the window's start, give or take a month (a twentieth of the window when
    that is shorter, so a 6-month window allows 9 days), and run into its second half.
    """
    s = series.dropna()
    if s.empty:
        return msg("no prices")
    first, last = s.index[0].date(), s.index[-1].date()
    grace = min(GRACE_DAYS, max(5, round((end - start).days / 20)))
    if first > start + timedelta(days=grace):
        return msg("its prices start on {date}", date=day(first))
    middle = start + (end - start) / 2
    if last < middle:
        return msg("its prices end on {date}", date=day(last))
    return None


def _constraints(config: RunConfig, keys: Sequence[str], key_of: Callable[[str], str]) -> tuple[Constraints, list[str]]:
    """The run's limits for the assets listed in one window; a group with an unlisted member is left out."""
    c = config.constraints
    notes: list[str] = []
    groups = []
    for g in c.groups:
        members = tuple(key_of(m) for m in g.assets)
        if all(m in keys for m in members):
            groups.append(GroupConstraint(g.name, members, g.min, g.max))
        else:
            notes.append(msg("group '{group}' left out: not all its assets are listed in this window", group=g.name))
    bounds = {k: v for k, v in ((key_of(name), b) for name, b in c.bounds.items()) if k in keys}
    return (Constraints.build(list(keys), short_selling=c.short_selling, default_bounds=c.default_bounds,
                              bounds=bounds, groups=groups), notes)


def _tbill_rates(workspace, windows: Sequence[tuple[date, date]], fixed: float,
                 monthly: bool = False, base: str | None = "USD") -> tuple[list[float], str, list[str]]:
    """Each window's average short-term rate in the base currency (the 3-month T-bill for US dollars), or
    the fixed rate everywhere when there is none."""
    dollars = (base or "USD") == "USD"
    fixed_rate = number(fixed, ".2%")
    first, last = windows[0][0], windows[-1][1]
    try:
        bills, label = cash_rates(workspace, base, first - timedelta(days=10), last)
    except EfrontierError as exc:
        note = (msg("the 3-month T-bill rate could not be fetched ({reason}); every window uses the fixed risk-free "
                    "rate of {rate}", reason=reason(exc), rate=fixed_rate) if dollars else
                msg("the short-term {currency} rate could not be fetched ({reason}); every window uses the fixed "
                    "risk-free rate of {rate}", currency=base, reason=reason(exc), rate=fixed_rate))
        return [fixed] * len(windows), msg("fixed {rate}", rate=fixed_rate), [note]
    rates, notes = [], []
    for start, end in windows:
        inside = bills[(bills.index >= pd.Timestamp(start)) & (bills.index <= pd.Timestamp(end))]
        if inside.empty:
            rates.append(fixed)
            window = window_label(start, end, monthly)
            notes.append(msg("no 3-month T-bill rate for {window}; the fixed {rate} is used there", window=window,
                             rate=fixed_rate) if dollars else
                         msg("no short-term {currency} rate for {window}; the fixed {rate} is used there",
                             currency=base, window=window, rate=fixed_rate))
        else:
            rates.append(float(inside.mean()))
    return rates, msg("{rate}, averaged over each window", rate=label), notes


def rolling_dsr(
    config: RunConfig,
    *,
    workspace,
    settings: RollingSettings | None = None,
    end: date | None = None,
    progress: Progress | None = None,
) -> RollingResult:
    """The maximum-DSR portfolio of ``config``'s assets in each rolling window.

    ``config`` supplies the assets (registry keys or references the registry knows), the estimation
    settings, the constraints, the deflated Sharpe ratio settings, the base currency and, with
    ``settings.rf == "fixed"``, the risk-free rate. LLM resolution is not used here.
    """
    from .pipeline import _name_map, fetch_prices, resolve_assets

    settings = settings or RollingSettings()
    if config.moments is not None:
        raise InputError(msg("through-time windows need price history; direct inputs have none"))
    end = end or config.period.window()[1]
    bounds = window_bounds(end, settings.years, settings.step, settings.depth)
    assets = resolve_assets(config.assets, workspace)
    if len(assets) < 2:
        raise InputError(msg("choose at least two assets"))
    keys = tuple(a.spec.key for a in assets)
    key_of = _name_map(assets, keys)
    for name in [m for g in config.constraints.groups for m in g.assets] + list(config.constraints.bounds):
        key_of(name)  # an unknown name fails now, not in every window
    prices, _, _, names = fetch_prices(assets, workspace, bounds[0][0] - timedelta(days=10), end,
                                       base_currency=config.data.base_currency, refresh=config.data.refresh)
    fixed = float(config.risk_free_rate or 0.0)
    if settings.rf == "tbill":
        rates, rf_source, warnings = _tbill_rates(workspace, bounds, fixed, settings.monthly_labels,
                                                  config.data.base_currency)
    else:
        rates, rf_source, warnings = [fixed] * len(bounds), msg("fixed {rate}", rate=number(fixed, ".2%")), []
    e = config.estimation
    est = EstimationSettings(frequency=e.frequency, mean=e.mean, covariance=e.covariance, halflife=e.halflife,
                             periods_per_year=e.periods_per_year, min_observations=e.min_observations)
    d = config.analysis.dsr
    dsr_settings = DSRSettings(sr0_from=d.sr0_from, trials=d.trials, trials_variance=d.trials_variance,
                               confidence=d.confidence, search=d.search, simulations=d.simulations)
    windows: list[WindowResult] = []
    for i, ((start, stop), rf) in enumerate(zip(bounds, rates)):
        if progress is not None:
            progress(i, len(bounds), window_label(start, stop, settings.monthly_labels))
        missing = {k: why for k in keys if (why := _eligible(prices[k], start, stop)) is not None}
        listed = tuple(k for k in keys if k not in missing)
        w = WindowResult(start, stop, listed, missing, {k: 0.0 for k in keys}, rf, monthly=settings.monthly_labels)
        windows.append(w)
        if len(listed) < 2:
            w.error = msg("fewer than two of the assets have prices over this window")
            continue
        try:
            estimation = estimate_inputs({k: prices[k] for k in listed}, est, start=start, end=stop)
            constraints, notes = _constraints(config, listed, key_of)
            frontier = compute_frontier(estimation.inputs, constraints, risk_free_rate=rf,
                                        n_points=min(config.frontier.points, MAX_POINTS), engine=config.frontier.engine,
                                        include_inefficient=False, solver=config.frontier.solver)
            result = compute_dsr(estimation.returns, estimation.inputs, frontier, estimation.periods_per_year, rf,
                                 dsr_settings)
        except EfrontierError as exc:
            w.error = reason(exc)
            continue
        best, stats = result.best, result.stats
        w.weights.update({k: float(x) for k, x in zip(estimation.inputs.assets, best.weights)})
        w.dsr, w.psr0 = float(stats.dsr), float(stats.psr0)
        w.sharpe = float(stats.sharpe_annual) if math.isfinite(stats.sharpe_annual) else None
        w.sr0 = float(result.benchmark.sr0_annual)
        w.passes = bool(result.passes)
        w.expected_return, w.volatility = float(best.expected_return), float(best.volatility)
        w.observations = int(len(estimation.returns))
        w.frequency = estimation.diagnostics.get("frequency")
        w.notes = [*notes, *estimation.warnings, *result.notes]
    if progress is not None:
        progress(len(bounds), len(bounds), msg("done"))
    return RollingResult(keys, {k: names.get(k, k) for k in keys}, settings, dsr_settings.confidence, windows,
                         rf_source, warnings, config.data.base_currency)
