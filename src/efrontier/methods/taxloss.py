"""Tax-loss harvesting: selling holdings that stand at a loss to bank a tax credit, then buying back.

The simulation follows Chaudhuri, Burnham and Lo (2020) in a simplified form, month by month on the
assets' month-end prices:

* An initial investment and monthly contributions buy the base weights; every purchase is a tax lot.
* **Harvesting.** Each month, every lot priced below its cost by more than ``threshold`` is sold. The
  realised loss earns a credit at the short-term rate if the lot was held under ``long_after_days``,
  otherwise at the long-term rate, and the credit is reinvested (it assumes gains elsewhere to offset;
  Khang, Paradise and Dickson, 2021, show the benefit depends on each investor's position).
* **Wash sales.** With ``wash_sale`` on, the proceeds wait a month in cash before buying the asset back,
  contributions to that asset pause for that month, and lots bought in the last 31 days are not
  harvested. Off, the asset is bought back at once.
* **Comparison.** The same contributions without harvesting. Both are sold at the end and taxed on
  their gains (the liquidation view), and also compared before that final tax (the deferral view);
  ``tax alpha`` is the difference in after-tax money-weighted returns a year.

Rates are inputs, not advice: defaults are the US-style 35% short-term and 15% long-term rates used by
Chaudhuri et al. Where capital gains are not taxed, harvesting is worth nothing.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from ..errors import InputError
from ..i18n import N_, msg, number
from .common import MarketData, MethodResult, costs_vector, points

KEY = "taxloss"
TITLE = N_("Tax-loss harvesting")


@dataclass
class TaxSettings:
    initial: float = 100_000.0
    monthly: float = 1_000.0
    short_rate: float = 0.35
    long_rate: float = 0.15
    long_after_days: int = 365
    wash_sale: bool = True
    threshold: float = 0.0
    cost_bp: float = 10.0
    years: float = 10.0


class _Book:
    """Tax lots per asset: [shares, cost per share, purchase date]."""

    def __init__(self, n: int):
        self.lots: list[list[list]] = [[] for _ in range(n)]
        self.waiting = np.zeros(n)  # proceeds waiting out the wash-sale month

    def buy(self, i: int, amount: float, price: float, cost: float, when: pd.Timestamp) -> None:
        if amount > 0:
            self.lots[i].append([amount * (1.0 - cost) / price, price, when])

    def value(self, prices: np.ndarray) -> float:
        return float(sum(lot[0] * prices[i] for i, lots in enumerate(self.lots) for lot in lots) + self.waiting.sum())

    def liquidate(self, prices: np.ndarray, costs: np.ndarray, when: pd.Timestamp, s: TaxSettings) -> float:
        total = float(self.waiting.sum())
        for i, lots in enumerate(self.lots):
            for shares, basis, bought in lots:
                proceeds = shares * prices[i] * (1.0 - costs[i])
                gain = proceeds - shares * basis
                rate = s.short_rate if (when - bought).days < s.long_after_days else s.long_rate
                total += proceeds - gain * rate
        return total


def _irr(flows: list[float]) -> float | None:
    """Money-weighted return a year of monthly cash flows (negative in, positive out)."""
    f = np.asarray(flows, dtype=float)
    k = np.arange(len(f))

    def npv(rate: float) -> float:
        return float(np.sum(f / (1.0 + rate) ** k))

    try:
        monthly = brentq(npv, -0.9, 1.0, maxiter=200)
    except ValueError:
        return None
    return (1.0 + monthly) ** 12 - 1.0


def run(market: MarketData, settings: TaxSettings | None = None, weights: dict | None = None,
        progress=None) -> MethodResult:
    s = settings or TaxSettings()
    assets = list(market.prices.columns)
    month = market.prices.groupby(market.prices.index.to_period("M")).tail(1)
    if len(month) < 13:
        raise InputError(msg("tax-loss harvesting needs at least a year of monthly prices"))
    w = np.array([float((weights or {}).get(a, 1.0 / len(assets) if weights is None else 0.0)) for a in assets])
    if w.sum() <= 0:
        raise InputError(msg("the base portfolio has no weight"))
    w = w / w.sum()
    costs = costs_vector(assets, s.cost_bp)
    prices = month.to_numpy(dtype=float)
    dates = list(month.index)
    harvest, plain = _Book(len(assets)), _Book(len(assets))
    flows = [-s.initial]
    paused = np.zeros(len(assets), dtype=bool)
    yearly: dict[int, dict] = {}
    value_h, value_p, invested = [], [], []
    total_in = s.initial
    for i, a in enumerate(assets):
        harvest.buy(i, s.initial * w[i], prices[0, i], costs[i], dates[0])
        plain.buy(i, s.initial * w[i], prices[0, i], costs[i], dates[0])
    value_h.append(harvest.value(prices[0]))
    value_p.append(plain.value(prices[0]))
    invested.append(total_in)
    for m in range(1, len(dates)):
        p, when = prices[m], dates[m]
        last = m == len(dates) - 1
        # proceeds that waited out the wash-sale month go back into their asset
        for i in np.flatnonzero(harvest.waiting > 0):
            harvest.buy(i, harvest.waiting[i], p[i], costs[i], when)
            harvest.waiting[i] = 0.0
        if not last:
            for i in range(len(assets)):
                amount = s.monthly * w[i]
                if paused[i]:
                    harvest.waiting[i] += amount
                else:
                    harvest.buy(i, amount, p[i], costs[i], when)
                plain.buy(i, amount, p[i], costs[i], when)
            flows.append(-s.monthly)
            total_in += s.monthly
        paused[:] = False
        if not last:
            for i, lots in enumerate(harvest.lots):
                keep, proceeds, credit, loss = [], 0.0, 0.0, 0.0
                for lot in lots:
                    shares, basis, bought = lot
                    young = s.wash_sale and (when - bought).days < 31
                    if young or p[i] >= basis * (1.0 - s.threshold):
                        keep.append(lot)
                        continue
                    cash_in = shares * p[i] * (1.0 - costs[i])
                    realised = shares * basis - cash_in
                    rate = s.short_rate if (when - bought).days < s.long_after_days else s.long_rate
                    if realised * rate <= (shares * p[i] + cash_in) * costs[i]:
                        keep.append(lot)  # the credit would not pay for selling the lot and buying it back
                        continue
                    proceeds += cash_in
                    credit += realised * rate
                    loss += realised
                if loss > 0:
                    harvest.lots[i] = keep
                    y = yearly.setdefault(when.year, {"year": when.year, "losses_harvested": 0.0, "tax_credit": 0.0,
                                                      "harvests": 0})
                    y["losses_harvested"] += loss
                    y["tax_credit"] += credit
                    y["harvests"] += 1
                    if s.wash_sale:
                        harvest.waiting[i] += proceeds + credit
                        paused[i] = True
                    else:
                        harvest.buy(i, proceeds + credit, p[i], costs[i], when)
        value_h.append(harvest.value(p))
        value_p.append(plain.value(p))
        invested.append(total_in)
    end_date = dates[-1]
    after_h = harvest.liquidate(prices[-1], costs, end_date, s)
    after_p = plain.liquidate(prices[-1], costs, end_date, s)
    irr_h, irr_p = _irr([*flows, after_h]), _irr([*flows, after_p])
    pre_h, pre_p = _irr([*flows, value_h[-1]]), _irr([*flows, value_p[-1]])
    alpha = None if irr_h is None or irr_p is None else irr_h - irr_p
    deferral = None if pre_h is None or pre_p is None else pre_h - pre_p
    years_table = pd.DataFrame(sorted(yearly.values(), key=lambda r: r["year"]),
                               columns=["year", "losses_harvested", "tax_credit", "harvests"])
    if len(years_table):
        avg_value = pd.Series(value_h, index=dates).groupby(lambda d: d.year).mean()
        years_table["credit_share_of_value"] = years_table["tax_credit"] / years_table["year"].map(avg_value)
    harvested = float(years_table["losses_harvested"].sum()) if len(years_table) else 0.0
    credits = float(years_table["tax_credit"].sum()) if len(years_table) else 0.0
    idx = pd.DatetimeIndex(dates)
    growth = pd.DataFrame({N_("With harvesting"): np.array(value_h) / np.array(invested),
                           N_("Without harvesting"): np.array(value_p) / np.array(invested)}, index=idx)
    strategies = {
        "With harvesting": {"after_tax_irr": irr_h, "before_final_tax_irr": pre_h, "final_after_tax": after_h,
                            "final_value": value_h[-1], "losses_harvested": harvested, "tax_credits": credits},
        "Without harvesting": {"after_tax_irr": irr_p, "before_final_tax_irr": pre_p, "final_after_tax": after_p,
                               "final_value": value_p[-1], "losses_harvested": 0.0, "tax_credits": 0.0},
    }
    first_years = years_table.head(3)["tax_credit"].sum() if len(years_table) else 0.0
    headline = {
        "value": alpha, "unit": "points a year", "label": msg("Tax alpha after the final sale"),
        "text": msg("n/a") if alpha is None else
        msg("{points} points a year after tax; {deferral} before the final sale", points=points(alpha),
            deferral=points(deferral)),
        "detail": msg("losses harvested {losses} on {invested} invested; {share} of the credits came in the first "
                      "three years", losses=number(harvested, ",.0f"), invested=number(total_in, ",.0f"),
                      share=number(first_years / credits if credits else 0, ".0%")),
    }
    verdict_text = (msg("harvesting found no losses to bank on this history") if credits == 0 else
                    msg("a deterministic tax effect on this path; its size depends on your rates and other gains"))
    return MethodResult(
        KEY, TITLE, tuple(assets), dict(market.names), dates[0].date(), end_date.date(),
        {**asdict(s), "base_weights": {a: float(x) for a, x in zip(assets, w)}}, strategies, growth, headline,
        {"active_return": alpha, "trials": 1}, tables={"years": years_table},
        extras={"invested": pd.Series(invested, index=idx)},
        notes=[*market.notes, msg("Rates and rules are simplified and are not tax advice; wash-sale rules differ by "
                                  "asset and country.")],
        rf_source=market.rf_source, verdict_text=verdict_text)
