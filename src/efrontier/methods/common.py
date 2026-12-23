"""Pieces shared by the methods: daily prices, the risk-free rate, a backtest with trading costs,
metrics, the deflated Sharpe ratio of a method's gain over its benchmark, and a common result type.

* **Prices.** Daily closes of the chosen assets on the dates they all trade (a crypto asset's weekend
  moves fold into Monday's return), converted to the run's base currency.
* **Cash** earns the short-term rate of the base currency (for US dollars the 3-month Treasury bill,
  FRED ``DTB3``) over the calendar days between prices, or the run's fixed risk-free rate.
* **Trading.** A decision uses prices up to the close of its decision day and is traded at that close
  (one day later with a delay), so it earns returns from the next day on. Every trade pays a one-way cost
  on the weight that changes hands; weights drift with prices between trades.
* **Gain over a benchmark.** The deflated Sharpe ratio of the daily difference between a method and
  its benchmark: the probability that the gain is more than luck, given how many variants were tried.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable, Mapping, Sequence

import numpy as np
import pandas as pd

from ..data.fx import cash_rates
from ..dsr import _ndtr, expected_max, sample_moments
from ..errors import EfrontierError, InputError
from ..estimation import align_prices, ledoit_wolf_constant_correlation
from ..i18n import Name, Number, Text, msg, number, reason
from ..model import Constraints

DAYS = 252  # trading days a year on the common calendar

Progress = Callable[[str], None]


def _quiet(_: str) -> None:
    return None


def finite(x) -> float | None:
    """``x`` as a float, or None when it is missing or not finite (JSON has no NaN)."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


# --------------------------------------------------------------------------- data


@dataclass
class MarketData:
    """Daily prices of the assets on common dates, the daily cash return and the run's limits."""

    prices: pd.DataFrame
    rf: pd.Series  # daily simple return of cash, indexed like ``returns``
    names: dict[str, str]
    rf_source: str
    constraints: Constraints
    notes: list[str] = field(default_factory=list)

    @property
    def assets(self) -> tuple[str, ...]:
        return tuple(self.prices.columns)

    @property
    def returns(self) -> pd.DataFrame:
        return self.prices.pct_change().iloc[1:]

    @property
    def start(self) -> date:
        return self.prices.index[0].date()

    @property
    def end(self) -> date:
        return self.prices.index[-1].date()

    def since(self, years: float) -> "MarketData":
        """The last ``years`` of this data (all of it when shorter)."""
        cut = self.prices.index[-1] - pd.DateOffset(days=round(years * 365.25))
        prices = self.prices[self.prices.index >= cut]
        return MarketData(prices, self.rf[self.rf.index >= prices.index[1]] if len(prices) > 1 else self.rf,
                          self.names, self.rf_source, self.constraints, list(self.notes))


def per_year(index: pd.DatetimeIndex) -> float:
    """Trading days a year on these dates: about 252 on one exchange, fewer when several with different
    holidays (say Tokyo, Shanghai and New York) must all be open."""
    span = (index[-1] - index[0]).days / 365.25 if len(index) > 1 else 0.0
    return (len(index) - 1) / span if len(index) >= 60 and span > 0 else float(DAYS)


def accrue(rate: pd.Series | float, dates: pd.DatetimeIndex) -> pd.Series:
    """Interest at ``rate`` a year between consecutive ``dates``, by calendar days, dated at the later one."""
    days = pd.Series(dates[1:] - dates[:-1], dates[1:]).dt.days
    return days * (rate if np.isscalar(rate) else rate.reindex(dates[1:])) / 365.25


def daily_rf(workspace, dates: pd.DatetimeIndex, fixed: float,
             base: str | None = "USD") -> tuple[pd.Series, str, list[str]]:
    """Cash returns between ``dates`` from the short-term rate of the base currency (the 3-month T-bill for
    US dollars), or from ``fixed`` when there is none."""
    try:
        rates, label = cash_rates(workspace, base, dates[0].date() - timedelta(days=15), dates[-1].date())
        rate = rates.reindex(dates.union(rates.index)).sort_index().ffill().reindex(dates)
        return accrue(rate.bfill().fillna(fixed), dates), msg("{rate}, day by day", rate=label), []
    except EfrontierError as exc:
        rate = number(fixed, ".2%")
        note = (msg("the 3-month T-bill rate could not be fetched ({reason}); cash earns the fixed {rate} a year",
                    reason=reason(exc), rate=rate) if (base or "USD") == "USD" else
                msg("the short-term {currency} rate could not be fetched ({reason}); cash earns the fixed {rate} a "
                    "year", currency=base, reason=reason(exc), rate=rate))
        return accrue(fixed, dates), msg("fixed {rate}", rate=rate), [note]


def load_market(config, workspace, years: float, end: date | None = None, progress: Progress = _quiet,
                cash: str = "tbill") -> MarketData:
    """Daily prices of ``config``'s assets for the last ``years`` up to ``end``, cash returns and limits.

    Cash earns the short-term rate of the base currency (``cash="tbill"``: the 3-month T-bill for US dollars,
    see ``efrontier.data.fx``; the config's risk-free rate where there is none) or the config's risk-free rate throughout (``cash="fixed"``)."""
    if cash not in ("tbill", "fixed"):
        raise InputError(msg("cash must be 'tbill' or 'fixed', not '{cash}'", cash=cash))
    if not 0 < years <= 60:
        raise InputError(msg("the history must be longer than zero and at most 60 years"))
    from ..pipeline import _name_map, fetch_prices, resolve_assets
    from ..rolling import _constraints

    if config.moments is not None:
        raise InputError(msg("these methods need price history; direct inputs have none"))
    end = end or config.period.window()[1]
    start = end - timedelta(days=round(years * 365.25))
    assets = resolve_assets(config.assets, workspace)
    if len(assets) < 2:
        raise InputError(msg("choose at least two assets"))
    keys = tuple(a.spec.key for a in assets)
    key_of = _name_map(assets, keys)
    progress(msg("fetching prices"))
    raw, _, _, names = fetch_prices(assets, workspace, start - timedelta(days=10), end,
                                    base_currency=config.data.base_currency, refresh=config.data.refresh)
    frame, _, warnings = align_prices(raw, start, end)
    frame = frame[list(keys)]
    if len(frame) < DAYS:
        raise InputError(msg("the assets share only {n} days of prices; these methods need at least a year",
                             n=len(frame)))
    constraints, notes = _constraints(config, keys, key_of)
    fixed = float(config.risk_free_rate or 0.0)
    if cash == "fixed":
        rf, rf_source, rf_notes = accrue(fixed, frame.index), msg("fixed {rate}", rate=number(fixed, ".2%")), []
    else:
        rf, rf_source, rf_notes = daily_rf(workspace, frame.index, fixed, config.data.base_currency)
    return MarketData(frame, rf, {k: names.get(k, k) for k in keys}, rf_source, constraints,
                      [*warnings, *notes, *rf_notes])


def month_ends(index: pd.DatetimeIndex) -> list[pd.Timestamp]:
    """The last date of each calendar month in ``index``."""
    s = pd.Series(index, index=index)
    return list(s.groupby(index.to_period("M")).max())


def shrunk_covariance(returns: np.ndarray) -> np.ndarray:
    """Ledoit-Wolf shrinkage towards constant correlation (per period)."""
    cov, _ = ledoit_wolf_constant_correlation(np.asarray(returns, dtype=float))
    return cov


def costs_vector(assets: Sequence[str], cost_bp: float, per_asset: Mapping[str, float] | None = None) -> np.ndarray:
    """One-way trading cost of each asset as a fraction of the amount traded."""
    per_asset = per_asset or {}
    return np.array([float(per_asset.get(a, cost_bp)) / 1e4 for a in assets])


def clip_to_bounds(w: np.ndarray, constraints: Constraints, iterations: int = 50) -> np.ndarray:
    """``w`` moved inside the per-asset bounds with the total kept at one (group limits are not applied)."""
    lo = np.where(np.isfinite(constraints.lower), constraints.lower, -np.inf)
    hi = np.where(np.isfinite(constraints.upper), constraints.upper, np.inf)
    x = np.asarray(w, dtype=float).copy()
    for _ in range(iterations):
        x = np.clip(x, lo, hi)
        gap = 1.0 - x.sum()
        if abs(gap) < 1e-12:
            break
        free = (x < hi - 1e-12) if gap > 0 else (x > lo + 1e-12)
        if not free.any():
            break
        x[free] += gap / free.sum()
    return x


# --------------------------------------------------------------------------- backtest


@dataclass
class Backtest:
    """Daily returns of a strategy after costs, and what it traded."""

    net: pd.Series
    gross: pd.Series
    cost: pd.Series  # fraction of the portfolio paid in costs each day
    turnover: pd.Series  # one-way: half the sum of absolute weight changes, cash included; the first purchase is not turnover
    targets: pd.DataFrame  # the weights traded to, one row per trade (index: first day they earn)

    def cost_per_year(self) -> float:
        return float(self.cost.sum() / max(len(self.cost) / per_year(self.cost.index), 1e-9))

    def turnover_per_year(self) -> float:
        return float(self.turnover.sum() / max(len(self.turnover) / per_year(self.turnover.index), 1e-9))


def simulate(returns: pd.DataFrame, rf: pd.Series, targets: Mapping[int, np.ndarray], costs: np.ndarray,
             start: int = 0) -> Backtest:
    """Run the trades in ``targets`` (row position in ``returns`` from which the new weights earn -> weights).

    The weights not invested sit in cash. Before the first target the portfolio is all cash.
    """
    r = returns.to_numpy(dtype=float)
    cash_r = rf.reindex(returns.index).fillna(0.0).to_numpy(dtype=float)
    t_count, n = r.shape
    w = np.zeros(n)
    cash = 1.0
    net = np.zeros(t_count)
    gross = np.zeros(t_count)
    paid = np.zeros(t_count)
    turn = np.zeros(t_count)
    rows, when = [], []
    for t in range(start, t_count):
        target = targets.get(t)
        if target is not None:
            target = np.asarray(target, dtype=float)
            dw = np.abs(target - w)
            paid[t] = float(dw @ costs)
            turn[t] = 0.5 * (dw.sum() + abs((1.0 - target.sum()) - cash)) if rows else 0.0
            w, cash = target.copy(), 1.0 - target.sum()
            rows.append(target)
            when.append(returns.index[t])
        g = float(w @ (1.0 + r[t]) + cash * (1.0 + cash_r[t]))
        gross[t] = g - 1.0
        net[t] = (1.0 - paid[t]) * g - 1.0
        if g > 0:
            w = w * (1.0 + r[t]) / g
            cash = cash * (1.0 + cash_r[t]) / g
    idx = returns.index[start:]
    return Backtest(pd.Series(net[start:], idx), pd.Series(gross[start:], idx), pd.Series(paid[start:], idx),
                    pd.Series(turn[start:], idx),
                    pd.DataFrame(rows, index=pd.DatetimeIndex(when), columns=returns.columns))


def schedule(index: pd.DatetimeIndex, decisions: Mapping[pd.Timestamp, np.ndarray], delay: int = 0) -> dict[int, np.ndarray]:
    """Map decisions dated at a close to the row from which they earn: the next day, plus ``delay`` days."""
    out: dict[int, np.ndarray] = {}
    pos = {d: i for i, d in enumerate(index)}
    for d, w in decisions.items():
        i = pos.get(pd.Timestamp(d))
        if i is None:
            i = int(index.searchsorted(pd.Timestamp(d), side="right")) - 1
        k = i + 1 + delay
        if 0 <= k < len(index):
            out[k] = np.asarray(w, dtype=float)
    return out


# --------------------------------------------------------------------------- metrics


def metrics(r: pd.Series, rf: pd.Series, bt: Backtest | None = None) -> dict:
    """Compound growth, volatility, Sharpe ratio (over cash), maximum drawdown, turnover and costs a year."""
    r = r.dropna()
    if len(r) < 2:
        return {}
    growth = (1.0 + r).cumprod()
    ppy = per_year(r.index)
    years = len(r) / ppy
    final = float(growth.iloc[-1])
    excess = r - rf.reindex(r.index).fillna(0.0)
    sd = float(excess.std(ddof=1))
    out = {
        "cagr": final ** (1.0 / years) - 1.0 if final > 0 else -1.0,
        "volatility": float(r.std(ddof=1) * math.sqrt(ppy)),
        "sharpe": float(excess.mean() / sd * math.sqrt(ppy)) if sd > 0 else None,
        "max_drawdown": float((growth / growth.cummax() - 1.0).min()),
        "years": years,
        "final_growth": final,
    }
    if bt is not None:
        out["turnover_per_year"] = bt.turnover_per_year()
        out["cost_per_year"] = bt.cost_per_year()
    return {k: finite(v) for k, v in out.items()}


def gain_test(r: pd.Series, bench: pd.Series, trials: int = 1, confidence: float = 0.95) -> dict:
    """The gain of ``r`` over ``bench``: return a year, tracking error, information ratio and its DSR."""
    diff = (r - bench.reindex(r.index)).dropna()
    a, ppy = diff.to_numpy(dtype=float), per_year(diff.index)
    t = len(a)
    if t < 30:
        return {"trials": int(trials)}
    sr, g3, g4 = (float(v[0]) for v in sample_moments(a[:, None]))
    out = {"active_return": float(a.mean() * ppy), "tracking_error": float(a.std(ddof=1) * math.sqrt(ppy)),
           "information_ratio": sr * math.sqrt(ppy) if math.isfinite(sr) else None, "trials": int(trials),
           "observations": t, "confidence": confidence}
    if math.isfinite(sr):
        sr0 = math.sqrt(1.0 / (t - 1.0)) * expected_max(max(1.0, float(trials)))
        d = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr**2
        z = (sr - sr0) * math.sqrt(t - 1.0) / math.sqrt(max(d, 1e-12))
        out["dsr"] = float(_ndtr(z))
        out["passes"] = bool(out["dsr"] >= confidence)
    return {k: (finite(v) if isinstance(v, float) else v) for k, v in out.items()}


def verdict(test: dict, gain: float | None = None) -> str:
    """The gain test in words; ``gain`` (the headline's growth difference) decides its sign when given, since an
    arithmetic daily gain and a difference in compound growth can differ in sign when the volatilities differ."""
    dsr = test.get("dsr")
    if dsr is None:
        return msg("too little data to test the gain")
    confidence = test.get("confidence", 0.95)
    text = dsr_text(dsr, confidence)
    if (gain if gain is not None else test.get("active_return") or 0.0) < 0:
        return msg("it trails its benchmark (DSR {dsr})", dsr=text)
    if test.get("passes"):
        return msg("the gain is more than luck (DSR {dsr})", dsr=text)
    return msg("the gain could be luck (DSR {dsr}, needs {confidence})", dsr=text, confidence=number(confidence, ".0%"))


def dsr_text(dsr: float, confidence: float = 0.95) -> Number:
    """A DSR as a percentage, with a decimal when whole percents would hide which side of the line it is on."""
    whole = number(dsr, ".0%")
    return number(dsr, ".1%") if whole == number(confidence, ".0%") and dsr < confidence else whole


def points(fraction: float | None, digits: int = 2) -> Number:
    """A difference of two rates in percentage points, with its sign."""
    return number((fraction or 0.0) * 100, f"+.{digits}f")


def sharpe_text(a: dict, b: dict) -> Text:
    """The usual headline: growth and Sharpe ratio of a strategy against its benchmark."""
    return msg("{points} points a year; Sharpe {sharpe} against {base}",
               points=points((a.get("cagr") or 0.0) - (b.get("cagr") or 0.0)),
               sharpe=number(a.get("sharpe") or 0, ".2f"), base=number(b.get("sharpe") or 0, ".2f"))


# --------------------------------------------------------------------------- result


@dataclass
class MethodResult:
    """What every method returns: strategies and their metrics, growth paths, a headline for its card."""

    method: str
    title: str
    assets: tuple[str, ...]
    names: dict[str, str]
    start: date
    end: date
    settings: dict
    strategies: dict[str, dict]  # label -> metrics
    growth: pd.DataFrame  # one column per strategy, starting at 1
    headline: dict  # value, unit, label, detail, verdict
    gain: dict  # gain_test of the method against its benchmark
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    extras: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    rf_source: str = ""
    verdict_text: str | None = None  # replaces the DSR verdict where a luck test does not apply

    def summary(self) -> str:
        h = self.headline
        return msg("{method}: {label} {text}; {verdict}", method=Name(self.title), label=h.get("label", ""),
                   text=h.get("text", ""), verdict=self.gain_verdict)

    @property
    def gain_verdict(self) -> str:
        return self.verdict_text or verdict(self.gain, self.headline.get("value"))

    def to_dict(self) -> dict:
        def frame(df: pd.DataFrame) -> list[dict]:
            out = df.reset_index().to_dict("records") if df.index.name or not isinstance(df.index, pd.RangeIndex) \
                else df.to_dict("records")
            return [{str(k): _jsonable(v) for k, v in row.items()} for row in out]

        g = self.growth
        monthly = g.groupby(g.index.to_period("M")).last() if len(g) else g
        return {
            "method": self.method, "title": self.title, "assets": list(self.assets), "names": dict(self.names),
            "start": self.start.isoformat(), "end": self.end.isoformat(), "settings": _jsonable(self.settings),
            "strategies": {k: {m: _jsonable(v) for m, v in d.items()} for k, d in self.strategies.items()},
            "headline": _jsonable(self.headline), "gain": _jsonable(self.gain), "verdict": self.gain_verdict,
            "growth_monthly": [{"month": str(p), **{c: finite(row[c]) for c in monthly.columns}}
                               for p, row in monthly.iterrows()],
            "tables": {k: frame(v) for k, v in self.tables.items()},
            "notes": list(self.notes), "risk_free_rate_source": self.rf_source,
            "summary": self.summary(),
        }


def _jsonable(v):
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, (pd.Timestamp, date)):
        return v.isoformat()[:10]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (float, np.floating)):
        return finite(v)
    return v


def growth_frame(series: Mapping[str, pd.Series]) -> pd.DataFrame:
    """Growth of 1 for each return series, on their common dates."""
    frame = pd.concat(dict(series), axis=1, join="inner").dropna()
    return (1.0 + frame).cumprod()


def compare(names: Sequence[str], backtests: Sequence[Backtest], rf: pd.Series) -> dict[str, dict]:
    return {n: metrics(bt.net, rf, bt) for n, bt in zip(names, backtests)}


# --------------------------------------------------------------------------- monthly policies


def base_vector(market: MarketData, weights: Mapping[str, float] | None) -> np.ndarray:
    """The base portfolio as a vector inside the run's bounds: ``weights`` rescaled to one, or equal weight."""
    n = len(market.assets)
    w = np.full(n, 1.0 / n) if weights is None else np.array([float(weights.get(a, 0.0)) for a in market.assets])
    return clip_to_bounds(w / w.sum() if w.sum() > 0 else np.full(n, 1.0 / n), market.constraints)


def decision_dates(market: MarketData, warmup: int, title: str, need: int = 12) -> list[pd.Timestamp]:
    """Month ends with at least ``warmup`` daily returns behind them; an error when fewer than ``need`` remain."""
    pos = {d: i for i, d in enumerate(market.returns.index)}
    dates = [d for d in month_ends(market.returns.index) if pos[d] + 1 >= warmup]
    if len(dates) < need:
        raise InputError(msg("{method} needs {days} shared days of prices and {months} months after them; these "
                             "assets share {n} days", method=Name(title), days=warmup, months=need, n=len(pos)))
    return dates


def policy_result(key: str, title: str, market: MarketData, settings: dict, decisions: Mapping[str, dict],
                  main: str, bench: str, trials: int, label: str, detail, cost_bp: float,
                  tables: dict | None = None, extras: dict | None = None, notes: Sequence[str] = ()) -> MethodResult:
    """Backtest each policy's monthly decisions, compare ``main`` with ``bench`` and pack the result.
    ``detail`` is a function of the strategies' metrics, or text."""
    costs = costs_vector(market.assets, cost_bp)
    rets, rf = market.returns, market.rf
    runs = {k: simulate(rets, rf, schedule(rets.index, dec), costs) for k, dec in decisions.items()}
    start = max(bt.targets.index[0] for bt in runs.values())
    nets = {k: bt.net.loc[start:] for k, bt in runs.items()}
    strategies = {k: metrics(nets[k], rf, runs[k]) for k in runs}
    a, b = strategies[main], strategies[bench]
    diff = (a.get("cagr") or 0.0) - (b.get("cagr") or 0.0)
    headline = {
        "value": diff, "unit": "points a year", "label": label,
        "text": sharpe_text(a, b),
        "detail": detail(strategies) if callable(detail) else detail,
    }
    return MethodResult(key, title, tuple(market.assets), dict(market.names), start.date(), rets.index[-1].date(),
                        settings, strategies, growth_frame(nets), headline, gain_test(nets[main], nets[bench], trials),
                        tables=tables or {}, extras=extras or {}, notes=[*market.notes, *notes], rf_source=market.rf_source)


def tidy(w) -> np.ndarray:
    """Weights without the solver's dust: rounded to a millionth, and never minus zero."""
    return np.round(np.asarray(w, dtype=float), 6) + 0.0


def weights_table(assets: Sequence[str], names: Mapping[str, str], columns: Mapping[str, np.ndarray]) -> pd.DataFrame:
    """Latest target weights, one row per asset and one column per policy."""
    return pd.DataFrame({"asset": list(assets), "name": [names.get(a, a) for a in assets],
                         **{k: tidy(v) for k, v in columns.items()}})
