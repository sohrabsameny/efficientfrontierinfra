"""Jump-model regimes: each asset's bull and bear regimes, and a portfolio that steps out of an asset
while its regime is bearish.

A statistical jump model (Nystrup et al., 2020; Shu, Yu and Mulvey, 2024) groups days into two
clusters of return features and pays a fixed ``penalty`` every time the sequence switches cluster, so
regimes persist instead of flickering. It is fitted by alternating two steps until the days stop moving:
the centre of each cluster, then the cheapest regime sequence by dynamic programming.

* **Features**, from each asset's daily return over cash, as in Shu, Yu and Mulvey: the exponentially
  weighted downside deviation (half-life 10 days) and Sortino ratio (half-lives 20 and 60 days).
* **Walk-forward.** The model is refitted every ``refit_months`` on the previous ``train_years`` (at
  least ``min_train_years``) and then labels each later day online, using only data up to that day.
  The cluster with the higher average return in training is the bull regime.
* **Penalty.** Chosen at each refit from a grid by the Sharpe ratio of the in/out rule over the last
  ``validation_years`` of the training data (half of it when it is shorter), as the paper chooses it by
  time-series cross-validation
  (it validates over 8 years with 12-year training windows; these defaults are shorter, to fit the
  history most asset sets share), or fixed when the grid is empty. Every grid value counts as a trial
  in the DSR.
* **Portfolio.** Each asset keeps its base weight while bullish and moves to cash while bearish, a
  ``delay`` of days after the signal; the base portfolio rebalances monthly, both pay trading costs.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from ..errors import InputError
from ..i18n import N_, listing, msg, number
from .common import (
    DAYS, MarketData, MethodResult, costs_vector, gain_test, growth_frame, metrics, month_ends, per_year, points,
    schedule, simulate,
)

KEY = "regimes"
TITLE = N_("Jump-model regimes")


@dataclass
class RegimeSettings:
    penalty: float = 50.0  # used when the grid is empty
    penalties: tuple[float, ...] = (5.0, 15.0, 35.0, 70.0, 150.0)  # chosen from at each refit
    train_years: float = 8.0
    min_train_years: float = 3.0
    validation_years: float = 4.0  # at most half the training window
    refit_months: int = 12
    delay: int = 1
    downside_halflife: int = 10
    sortino_halflives: tuple[int, ...] = (20, 60)
    cost_bp: float = 10.0
    years: float = 20.0  # history to load

    @property
    def trials(self) -> int:
        return max(1, len(self.penalties))


@dataclass
class JumpFit:
    centres: np.ndarray  # 2 x features, in standardised units
    states: np.ndarray  # 0/1 per training day
    objective: float


# --------------------------------------------------------------------------- model


def features(excess: pd.Series, downside_halflife: int = 10, sortino_halflives=(20, 60)) -> pd.DataFrame:
    """Return features of one asset: the exponentially weighted downside deviation and Sortino ratios."""
    x = excess.astype(float)
    down = np.minimum(x, 0.0) ** 2

    def dd(h: int) -> pd.Series:
        return np.sqrt(down.ewm(halflife=h, adjust=False).mean())

    cols = {f"downside_{downside_halflife}": dd(downside_halflife)}
    for h in sortino_halflives:
        cols[f"sortino_{h}"] = x.ewm(halflife=h, adjust=False).mean() / (dd(h) + 1e-8)
    return pd.DataFrame(cols).iloc[max(downside_halflife, *sortino_halflives):]


def _viterbi(l0: list[float], l1: list[float], penalty: float) -> tuple[np.ndarray, float]:
    """The cheapest 0/1 sequence for per-day costs ``l0``, ``l1`` and a cost ``penalty`` per switch."""
    t_count = len(l0)
    back0 = bytearray(t_count)
    back1 = bytearray(t_count)
    v0, v1 = l0[0], l1[0]
    for t in range(1, t_count):
        stay0, jump0 = v0, v1 + penalty
        stay1, jump1 = v1, v0 + penalty
        if stay0 <= jump0:
            n0 = stay0
        else:
            n0, back0[t] = jump0, 1
        if stay1 <= jump1:
            n1, back1[t] = stay1, 1
        else:
            n1 = jump1
        v0, v1 = n0 + l0[t], n1 + l1[t]
    states = np.zeros(t_count, dtype=np.int8)
    s = 0 if v0 <= v1 else 1
    best = min(v0, v1)
    for t in range(t_count - 1, -1, -1):
        states[t] = s
        s = back0[t] if s == 0 else back1[t]
    return states, float(best)


def _costs(z: np.ndarray, centres: np.ndarray) -> np.ndarray:
    return ((z[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)


def fit_jump_model(z: np.ndarray, penalty: float, n_init: int = 4, max_iter: int = 20, seed: int = 0) -> JumpFit:
    """Fit a two-state jump model to standardised features ``z`` (days x features)."""
    z = np.asarray(z, dtype=float)
    t_count = len(z)
    if t_count < 20:
        raise InputError(msg("a jump model needs at least 20 days of features"))
    rng = np.random.default_rng(seed)
    starts = [(z[:, 0] < np.median(z[:, 0])).astype(np.int8)]
    for _ in range(max(0, n_init - 1)):
        i, j = rng.choice(t_count, 2, replace=False)
        starts.append(np.argmin(_costs(z, np.stack([z[i], z[j]])), axis=1).astype(np.int8))
    best: JumpFit | None = None
    for s in starts:
        obj = math.inf
        centres = None
        for _ in range(max_iter):
            centres = np.stack([z[s == k].mean(axis=0) if (s == k).any() else z[rng.integers(t_count)]
                                for k in (0, 1)])
            costs = _costs(z, centres)
            new, obj = _viterbi(costs[:, 0].tolist(), costs[:, 1].tolist(), penalty)
            if np.array_equal(new, s):
                break
            s = new
        if best is None or obj < best.objective:
            best = JumpFit(centres, s.copy(), obj)
    return best


def online_states(z: np.ndarray, centres: np.ndarray, penalty: float) -> np.ndarray:
    """The regime of each day given only the days up to it (the end of the cheapest path so far)."""
    costs = _costs(np.asarray(z, dtype=float), centres)
    l0, l1 = costs[:, 0].tolist(), costs[:, 1].tolist()
    out = np.zeros(len(l0), dtype=np.int8)
    v0, v1 = l0[0], l1[0]
    out[0] = 0 if v0 <= v1 else 1
    for t in range(1, len(l0)):
        n0 = min(v0, v1 + penalty) + l0[t]
        n1 = min(v1, v0 + penalty) + l1[t]
        m = min(n0, n1)
        v0, v1 = n0 - m, n1 - m
        out[t] = 0 if v0 <= v1 else 1
    return out


def _bull(states: np.ndarray, excess: np.ndarray) -> int:
    means = [excess[states == k].mean() if (states == k).any() else -np.inf for k in (0, 1)]
    return int(np.argmax(means))


def _fit_label(feats: pd.DataFrame, excess: pd.Series, penalty: float):
    mu, sd = feats.mean(), feats.std(ddof=0).replace(0.0, 1.0)
    z = ((feats - mu) / sd).clip(-5, 5).to_numpy()
    fit = fit_jump_model(z, penalty)
    bull = _bull(fit.states, excess.reindex(feats.index).to_numpy())
    return fit, mu, sd, bull


def _rule_sharpe(mask: np.ndarray, excess: np.ndarray, delay: int) -> float:
    pos = np.concatenate([np.zeros(delay + 1), mask[:-(delay + 1)]]) if len(mask) > delay + 1 else np.zeros(len(mask))
    r = pos * excess
    sd = r.std(ddof=1)
    return float(r.mean() / sd) if sd > 0 else -np.inf


def asset_regimes(excess: pd.Series, settings: RegimeSettings, oos_start: pd.Timestamp) -> tuple[pd.Series, list[float]]:
    """1 on bullish days and 0 on bearish days from ``oos_start`` on, labelled walk-forward; the penalties used."""
    feats = features(excess, settings.downside_halflife, settings.sortino_halflives)
    idx = feats.index
    refits = [d for d in pd.date_range(oos_start, idx[-1], freq=pd.DateOffset(months=settings.refit_months))]
    out = pd.Series(np.nan, index=idx[idx >= oos_start])
    used: list[float] = []
    for k, start in enumerate(refits):
        stop = refits[k + 1] if k + 1 < len(refits) else idx[-1] + pd.DateOffset(days=1)
        train = feats[(idx >= start - pd.DateOffset(days=round(settings.train_years * 365.25))) & (idx < start)]
        if len(train) < DAYS:
            continue
        penalty = settings.penalty
        if settings.penalties:
            # validate on the last validation_years, or on the later half of a shorter training window
            span = (train.index[-1] - train.index[0]).days / 365.25
            cut = train.index[-1] - pd.DateOffset(days=round(min(settings.validation_years, span / 2) * 365.25))
            fit_part, check = train[train.index <= cut], train[train.index > cut]
            scores = []
            for lam in settings.penalties:
                if len(fit_part) < DAYS // 2 or len(check) < 20:
                    scores.append(-np.inf)
                    continue
                fit, mu, sd, bull = _fit_label(fit_part, excess, lam)
                z = ((pd.concat([fit_part, check]) - mu) / sd).clip(-5, 5).to_numpy()
                states = online_states(z, fit.centres, lam)[len(fit_part):]
                scores.append(_rule_sharpe((states == bull).astype(float), excess.reindex(check.index).to_numpy(),
                                           settings.delay))
            if np.isfinite(np.max(scores)):  # otherwise nothing could be validated: keep the fixed penalty
                penalty = float(settings.penalties[int(np.argmax(scores))])
        used.append(penalty)
        fit, mu, sd, bull = _fit_label(train, excess, penalty)
        span = feats[(idx >= train.index[0]) & (idx < stop)]
        z = ((span - mu) / sd).clip(-5, 5).to_numpy()
        states = online_states(z, fit.centres, penalty)
        labels = pd.Series((states == bull).astype(float), index=span.index)
        segment = labels[labels.index >= start]
        out.loc[segment.index] = segment.to_numpy()
    return out.dropna(), used


# --------------------------------------------------------------------------- portfolio


def run(market: MarketData, settings: RegimeSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    settings = settings or RegimeSettings()
    rets = market.returns
    assets = list(rets.columns)
    excess = rets.sub(market.rf.reindex(rets.index).fillna(0.0), axis=0)
    first = rets.index[0] + pd.DateOffset(days=round(settings.min_train_years * 365.25 + 40))
    if first >= rets.index[-1] - pd.DateOffset(months=6):
        raise InputError(msg("regimes need at least {years} years of shared prices; these assets share {shared}",
                             years=number(settings.min_train_years + 0.5, "g"), shared=number(len(rets) / DAYS, ".1f")))
    masks, penalties = {}, {}
    for i, a in enumerate(assets):
        if progress:
            progress(msg("regimes of {asset} ({i} of {n})", asset=a, i=i + 1, n=len(assets)))
        masks[a], penalties[a] = asset_regimes(excess[a], settings, first)
    states = pd.DataFrame(masks).dropna()
    if len(states) < 60:
        raise InputError(msg("too few days after the training period to test the regimes"))
    w = np.array([float((weights or {}).get(a, 1.0 / len(assets) if weights is None else 0.0)) for a in assets])
    if w.sum() <= 0:
        raise InputError(msg("the base portfolio has no weight"))
    w = w / w.sum()
    test = rets.loc[states.index[0]:]
    rf = market.rf.reindex(test.index).fillna(0.0)
    costs = costs_vector(assets, settings.cost_bp)
    ends = set(month_ends(test.index))
    mask = states.reindex(test.index).ffill().fillna(1.0)
    changed = mask.ne(mask.shift()).any(axis=1)
    overlay_dec = {d: w * mask.loc[d].to_numpy() for d in test.index if d in ends or changed.loc[d]}
    base_dec = {d: w for d in test.index if d in ends}
    first_day = test.index[0]
    overlay_dec.setdefault(first_day, w * mask.iloc[0].to_numpy())
    base_dec.setdefault(first_day, w)
    overlay = simulate(test, rf, schedule(test.index, overlay_dec, settings.delay), costs)
    base = simulate(test, rf, schedule(test.index, base_dec, settings.delay), costs)
    start = max(overlay.targets.index[0], base.targets.index[0])
    o_net, b_net = overlay.net.loc[start:], base.net.loc[start:]
    strategies = {k: metrics(n, rf, bt) for k, n, bt in
                  ((N_("Regime overlay"), o_net, overlay), (N_("Base portfolio"), b_net, base))}
    gain = gain_test(o_net, b_net, settings.trials)
    rows = []
    for i, a in enumerate(assets):
        m = mask[a]
        moved = m.ne(m.shift())
        unit = np.eye(len(assets))[i]
        dec = {d: unit * v for d, v, c in zip(m.index, m.to_numpy(), moved.to_numpy()) if c or d == first_day}
        rule = simulate(test, rf, schedule(test.index, dec, settings.delay), costs)
        hold = simulate(test, rf, schedule(test.index, {first_day: np.eye(len(assets))[i]}, 0), costs)
        rm, hm = metrics(rule.net.loc[start:], rf), metrics(hold.net.loc[start:], rf)
        switches = int(m.diff().abs().sum())
        last = m.index[m.ne(m.shift())][-1] if switches else m.index[0]
        rows.append({
            "asset": a, "name": market.names.get(a, a), "regime": "bull" if m.iloc[-1] >= 0.5 else "bear",
            "since": last.date(), "bull_share": float(m.mean()), "switches_per_year": switches / (len(m) / per_year(m.index)),
            "rule_cagr": rm.get("cagr"), "hold_cagr": hm.get("cagr"), "rule_sharpe": rm.get("sharpe"),
            "hold_sharpe": hm.get("sharpe"), "rule_max_drawdown": rm.get("max_drawdown"),
            "hold_max_drawdown": hm.get("max_drawdown"),
            "penalty": float(np.median(penalties[a])) if penalties[a] else settings.penalty,
        })
    table = pd.DataFrame(rows)
    so, sb = strategies["Regime overlay"], strategies["Base portfolio"]
    diff = (so.get("cagr") or 0.0) - (sb.get("cagr") or 0.0)
    bear_now = [r["asset"] for r in rows if r["regime"] == "bear"]
    headline = {
        "value": diff, "unit": "points a year", "label": msg("Growth over the base portfolio"),
        "text": msg("{points} points a year; worst drawdown {drawdown} against {base}", points=points(diff),
                    drawdown=number(so.get("max_drawdown", 0) or 0, ".0%"),
                    base=number(sb.get("max_drawdown", 0) or 0, ".0%")),
        "detail": msg("bearish now: {assets}", assets=listing(bear_now)) if bear_now else
        msg("every asset is in its bull regime"),
    }
    return MethodResult(
        KEY, TITLE, tuple(assets), dict(market.names), start.date(), test.index[-1].date(),
        {**asdict(settings), "base_weights": {a: float(x) for a, x in zip(assets, w)}},
        strategies, growth_frame({"Regime overlay": o_net, "Base portfolio": b_net}), headline, gain,
        tables={"assets": table}, extras={"states": mask.loc[start:], "penalties": penalties},
        notes=[*market.notes, msg("The base weights are held throughout; when they come from a frontier fitted on "
                                  "the same history they use hindsight, so compare the two columns rather than the "
                                  "absolute numbers.")],
        rf_source=market.rf_source)
