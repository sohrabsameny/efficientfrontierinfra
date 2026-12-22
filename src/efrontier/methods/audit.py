"""Overfitting audit: how much of the best result here is the luck of having tried many?

It takes every backtested strategy of the other pages on the same assets and asks what the best one is
worth once the search is counted.

* **Probability of backtest overfitting** (Bailey, Borwein, López de Prado and Zhu). The shared history is
  cut into ``blocks``; for every way to split them in two halves, the strategy with the best Sharpe ratio
  in one half is ranked in the other. The probability is the share of splits in which it lands in the
  bottom half: 50% means that picking the best tells nothing.
* **Gate.** Each strategy's Sharpe ratio over cash, deflated for the number of strategies tried. It passes
  at 95%.
* **Would picking have paid?** From ``min_train_years`` on, once a year, the strategy with the best Sharpe
  ratio so far is followed for the next year, against holding all strategies equally. No later
  information is used. Strategies are after their own costs; moving between them is not charged.

Strategies that are the same in all but name (the equal-weight benchmarks) count once.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from itertools import combinations

import numpy as np
import pandas as pd

from ..errors import EfrontierError, InputError
from . import causal, conformal, costs, dfl, diversity, entropy, hrp, reference, regimes, shrinkage, signatures
from .common import MarketData, MethodResult, gain_test, growth_frame, metrics, per_year

KEY = "audit"
TITLE = "Overfitting audit"
#: Methods whose backtests are audited (the tax and goal pages do not produce strategy returns).
AUDITED = (regimes, costs, dfl, diversity, signatures, entropy, conformal, shrinkage, hrp, causal, reference)


@dataclass
class AuditSettings:
    blocks: int = 10
    min_train_years: float = 3.0
    cost_bp: float = 10.0
    years: float = 20.0


def overfitting_probability(x: np.ndarray, blocks: int = 10) -> tuple[float, np.ndarray]:
    """Combinatorially symmetric cross-validation on returns ``x`` (days by strategies): the probability of
    backtest overfitting, and the out-of-sample rank (0 worst, 1 best) of each split's winner."""
    blocks = max(4, blocks - blocks % 2)
    parts = np.array_split(np.asarray(x, dtype=float), blocks)
    count = np.array([len(p) for p in parts], dtype=float)
    total, squares = np.array([p.sum(axis=0) for p in parts]), np.array([(p**2).sum(axis=0) for p in parts])

    def sharpe(pick):
        n = count[pick].sum()
        mean = total[pick].sum(axis=0) / n
        return mean / np.sqrt(np.clip(squares[pick].sum(axis=0) / n - mean**2, 1e-18, None))

    ranks = []
    for pick in combinations(range(blocks), blocks // 2):
        inside = list(pick)
        outside = [b for b in range(blocks) if b not in pick]
        best = int(np.argmax(sharpe(inside)))
        out = sharpe(outside)
        ranks.append(((out < out[best]).sum() + 0.5 * ((out == out[best]).sum() - 1)) / (len(out) - 1))
    ranks = np.array(ranks)
    return float((ranks <= 0.5).mean()), ranks


def collect(market: MarketData, weights: dict | None, cost_bp: float, results: dict | None = None,
            progress=None) -> tuple[pd.DataFrame, list[str]]:
    """Daily net returns of every distinct strategy on their common dates, and which methods could not run."""
    series, failed = {}, []
    for k, module in enumerate(AUDITED):
        r = (results or {}).get(module.KEY)
        if r is None:
            if results is not None:
                failed.append(module.TITLE)
                continue
            if progress:
                progress(f"{module.TITLE} ({k + 1} of {len(AUDITED)})")
            try:
                s = next(v for v in vars(module).values() if isinstance(v, type) and v.__name__.endswith("Settings"))(
                    cost_bp=cost_bp)
                r = module.run(market.since(s.years), s, weights)
            except EfrontierError:
                failed.append(module.TITLE)
                continue
        for name in r.growth.columns:
            series[f"{name} ({r.title})"] = r.growth[name].pct_change().dropna()
    if len(series) < 3:
        raise InputError("the audit needs at least three strategies; too few methods could run on these assets")
    frame = pd.concat(series, axis=1, join="inner").dropna()
    corr = np.corrcoef(frame.to_numpy().T)
    keep = [i for i in range(frame.shape[1]) if not any(corr[i, j] > 0.99999 for j in range(i))]
    return frame.iloc[:, keep], failed


def run(market: MarketData, settings: AuditSettings | None = None, weights: dict | None = None,
        progress=None, results: dict | None = None) -> MethodResult:
    s = settings or AuditSettings()
    frame, failed = collect(market, weights, s.cost_bp, results, progress)
    rf = market.rf.reindex(frame.index).fillna(0.0)
    ppy = per_year(frame.index)
    train = min(int(s.min_train_years * ppy), len(frame) // 2)
    if len(frame) < 252 or train < 60:
        raise InputError(f"the strategies share only {len(frame)} days; the audit needs at least a year")
    excess = frame.sub(rf, axis=0)
    n = frame.shape[1]
    pbo, ranks = overfitting_probability(excess.to_numpy(), s.blocks)
    tests = {c: gain_test(frame[c], rf, n) for c in frame}
    rows = [{"strategy": c, "sharpe": t.get("information_ratio"), "growth": metrics(frame[c], rf).get("cagr"),
             "dsr_one_try": gain_test(frame[c], rf, 1).get("dsr"), "dsr": t.get("dsr"), "passes": t.get("passes")}
            for c, t in tests.items()]
    table = pd.DataFrame(rows).sort_values("sharpe", ascending=False, na_position="last").reset_index(drop=True)
    x = excess.to_numpy()
    picked = np.zeros(len(frame))
    choices = []
    step = max(int(round(ppy)), 1)
    for i in range(train, len(frame), step):
        past = x[:i]
        best = int(np.argmax(past.mean(axis=0) / np.maximum(past.std(axis=0), 1e-12)))
        picked[i:i + step] = frame.iloc[i:i + step, best]
        choices.append({"from": frame.index[i].date(), "followed": frame.columns[best]})
    idx = frame.index[train:]
    main, bench = "Best so far, followed for a year", "All strategies equally"
    nets = {main: pd.Series(picked[train:], idx), bench: frame.iloc[train:].mean(axis=1)}
    strategies = {k: metrics(v, rf) for k, v in nets.items()}
    diff = (strategies[main].get("cagr") or 0.0) - (strategies[bench].get("cagr") or 0.0)
    passing = int(table["passes"].fillna(False).astype(bool).sum())
    gain = gain_test(nets[main], nets[bench], 1)
    best = table.iloc[0]
    word = "more likely than not to disappoint" if pbo > 0.5 else "a coin toss" if pbo > 0.4 else \
        "some evidence of real differences" if pbo > 0.1 else "strong evidence of real differences"
    return MethodResult(
        KEY, TITLE, tuple(market.assets), dict(market.names), idx[0].date(), idx[-1].date(),
        {**asdict(s), "strategies_tried": n}, strategies, growth_frame(nets),
        {"value": diff, "unit": "points a year", "label": "Growth from following the best so far",
         "text": f"{diff * 100:+.2f} points a year over holding all {n} strategies equally",
         "detail": f"probability of overfitting {pbo:.0%}; {passing} of {n} strategies pass the gate over cash; the best, "
                   f"{best['strategy']}, has a Sharpe ratio of {best['sharpe'] or 0:.2f}"},
        gain, tables={"strategies": table, "choices": pd.DataFrame(choices)},
        extras={"ranks": ranks, "cards": [
            ("Probability of overfitting", f"{pbo:.0%}", "How often the best strategy of one half of the history lands in "
             "the bottom half in the other. 50% means picking the best tells nothing"),
            ("Strategies past the gate", f"{passing} of {n}", f"Deflated Sharpe ratio over cash of at least 95%, counting "
             f"all {n} strategies as tries")]},
        notes=[*market.notes, *([f"Not audited, because they could not run: {', '.join(failed)}."] if failed else [])],
        rf_source=market.rf_source,
        verdict_text=f"picking the best of these is {word}" if pbo > 0.4 else f"{word} between the strategies"
        if math.isfinite(pbo) else None)
