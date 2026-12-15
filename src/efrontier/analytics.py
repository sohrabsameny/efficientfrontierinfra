"""Portfolio and asset analytics: risk decomposition, tail risk, and an in-sample backtest.

Forward-looking (from the estimated inputs, annualised):

* expected return, volatility, Sharpe ratio;
* risk contributions RC_i = w_i (S w)_i / (w'S w), the share of portfolio variance from each
  asset (they sum to 1; a negative value means the asset hedges the rest);
* diversification ratio DR = sum(|w_i| sigma_i) / sigma_p (1 for a single asset, higher is more
  diversified) and effective number of assets 1 / sum(w_i^2);
* parametric (normal) one-year 95% value at risk and expected shortfall, as positive losses:
  VaR = -(mu - 1.645 sigma), ES = -(mu - 2.063 sigma).

Historical (only when price history was used; in-sample, so flattering for optimised portfolios):

* portfolio returns with fixed weights rebalanced every period, growth of 1, compound annual
  growth, realised volatility, Sortino ratio (downside deviation below the risk-free rate),
  maximum drawdown, Calmar ratio, and 95% historical VaR and expected shortfall per period;
* the realised Sharpe ratio, skewness and kurtosis, and the probabilistic and deflated Sharpe
  ratios against the run's benchmark (see ``efrontier.dsr``);
* worst-case figures over the run's Wasserstein ball (see ``efrontier.dro``): expected return and
  volatility a year, and the CVaR and mean-CVaR cost per period, historical and worst case.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

import numpy as np
import pandas as pd

from .model import Constraints, MarketInputs, Portfolio

Z_95 = 1.6448536269514722  # standard normal 95% quantile
ES_95 = 2.0627128075074257  # phi(z_95) / 0.05


def risk_contributions(weights: np.ndarray, cov: np.ndarray) -> np.ndarray:
    w = np.asarray(weights, dtype=float)
    var = float(w @ cov @ w)
    if var <= 0:
        return np.zeros_like(w)
    return w * (cov @ w) / var


def diversification_ratio(weights: np.ndarray, inputs: MarketInputs) -> float:
    w = np.asarray(weights, dtype=float)
    vol = float(np.sqrt(max(w @ inputs.cov @ w, 0.0)))
    return float(np.abs(w) @ inputs.vol / vol) if vol > 0 else float("nan")


def effective_n(weights: np.ndarray) -> float:
    w = np.asarray(weights, dtype=float)
    s = float(np.sum(w**2))
    return 1.0 / s if s > 0 else float("nan")


def parametric_var(mu: float, vol: float) -> tuple[float, float]:
    """One-horizon normal 95% value at risk and expected shortfall, as positive losses."""
    return -(mu - Z_95 * vol), -(mu - ES_95 * vol)


def portfolio_returns(weights: Mapping[str, float] | np.ndarray, returns: pd.DataFrame) -> pd.Series:
    """Periodic returns of fixed weights, rebalanced every period."""
    if isinstance(weights, Mapping):
        w = np.array([weights.get(c, 0.0) for c in returns.columns], dtype=float)
    else:
        w = np.asarray(weights, dtype=float)
    return pd.Series(returns.to_numpy() @ w, index=returns.index)


def growth(port_returns: pd.Series) -> pd.Series:
    """Growth of 1 invested at the start (the start date is one period before the first return)."""
    g = (1.0 + port_returns).cumprod()
    if len(port_returns) > 1:
        step = port_returns.index[1] - port_returns.index[0]
        g = pd.concat([pd.Series([1.0], index=[port_returns.index[0] - step]), g])
    return g


def drawdowns(growth_series: pd.Series) -> pd.Series:
    return growth_series / growth_series.cummax() - 1.0


def history_metrics(port_returns: pd.Series, periods_per_year: float, rf: float | None = None) -> dict:
    r = port_returns.dropna()
    n = len(r)
    if n < 2:
        return {}
    g = growth(r)
    years = n / periods_per_year
    cagr = float(g.iloc[-1] ** (1.0 / years) - 1.0) if g.iloc[-1] > 0 else -1.0
    vol = float(r.std(ddof=1) * np.sqrt(periods_per_year))
    rf_p = (rf or 0.0) / periods_per_year
    downside = np.minimum(r.to_numpy() - rf_p, 0.0)
    dd_vol = float(np.sqrt(np.mean(downside**2)) * np.sqrt(periods_per_year))
    mean_excess = float((r.mean() - rf_p) * periods_per_year)
    mdd = float(drawdowns(g).min())
    q = float(np.quantile(r, 0.05))
    tail = r[r <= q]
    return {
        "realised_cagr": cagr,
        "realised_volatility": vol,
        "sortino": mean_excess / dd_vol if dd_vol > 0 else None,
        "max_drawdown": mdd,
        "calmar": cagr / abs(mdd) if mdd < 0 else None,
        "var_95_period": -q,
        "es_95_period": float(-tail.mean()) if len(tail) else None,
        "best_period": float(r.max()),
        "worst_period": float(r.min()),
        "periods": int(n),
    }


@dataclass
class PortfolioAnalytics:
    label: str
    weights: dict[str, float]
    expected_return: float
    volatility: float
    sharpe: float | None
    var_95: float
    es_95: float
    diversification_ratio: float
    effective_n: float
    risk_contributions: dict[str, float]
    within_constraints: bool | None = None
    history: dict = field(default_factory=dict)
    dsr: dict = field(default_factory=dict)  # DSRStats.to_dict() when the run has a DSR benchmark
    dro: dict = field(default_factory=dict)  # DROResult.evaluate() when the run has a Wasserstein DRO

    def row(self) -> dict:
        """One flat record for tables and CSV files."""
        out = {
            "portfolio": self.label,
            "expected_return": self.expected_return,
            "volatility": self.volatility,
            "sharpe": self.sharpe,
            "var_95_1y": self.var_95,
            "es_95_1y": self.es_95,
            "diversification_ratio": self.diversification_ratio,
            "effective_n": self.effective_n,
            "within_constraints": self.within_constraints,
        }
        for k in ("realised_cagr", "realised_volatility", "sortino", "max_drawdown", "calmar", "var_95_period", "es_95_period"):
            out[k] = self.history.get(k)
        out["realised_sharpe"] = self.dsr.get("realised_sharpe_annual")
        for k in ("skewness", "kurtosis", "psr_0", "dsr", "years_needed"):
            out[k] = self.dsr.get(k)
        for k in ("worst_case_return", "worst_case_volatility", "cvar_period", "worst_case_cvar_period",
                  "cost_period", "worst_case_cost_period"):
            out[k] = self.dro.get(k)
        out.update({f"w_{a}": w for a, w in self.weights.items()})
        out.update({f"rc_{a}": rc for a, rc in self.risk_contributions.items()})
        return out


def analyse(
    portfolio: Portfolio,
    inputs: MarketInputs,
    *,
    label: str | None = None,
    constraints: Constraints | None = None,
    returns: pd.DataFrame | None = None,
    periods_per_year: float | None = None,
    rf: float | None = None,
    dsr=None,
    dro=None,
) -> PortfolioAnalytics:
    """``dsr`` and ``dro`` are the run's ``DSRResult`` and ``DROResult`` (anything with ``evaluate(weights)``)."""
    w = portfolio.weights
    var95, es95 = parametric_var(portfolio.expected_return, portfolio.volatility)
    rc = risk_contributions(w, inputs.cov)
    hist = {}
    if returns is not None and periods_per_year:
        hist = history_metrics(portfolio_returns(w, returns[list(inputs.assets)]), periods_per_year, rf)
    return PortfolioAnalytics(
        label=label or portfolio.label or "Portfolio",
        weights=dict(zip(inputs.assets, map(float, w))),
        expected_return=portfolio.expected_return,
        volatility=portfolio.volatility,
        sharpe=portfolio.sharpe,
        var_95=var95,
        es_95=es95,
        diversification_ratio=diversification_ratio(w, inputs),
        effective_n=effective_n(w),
        risk_contributions=dict(zip(inputs.assets, map(float, rc))),
        within_constraints=None if constraints is None else constraints.max_violation(w) <= 1e-7,
        history=hist,
        dsr={} if dsr is None else dsr.evaluate(w).to_dict(),
        dro={} if dro is None else dro.evaluate(w),
    )


def asset_statistics(
    inputs: MarketInputs,
    returns: pd.DataFrame | None = None,
    periods_per_year: float | None = None,
    rf: float | None = None,
) -> pd.DataFrame:
    """Per-asset table: inputs, Sharpe ratio and, with history, realised and tail statistics."""
    rows = []
    for i, a in enumerate(inputs.assets):
        mu, vol = float(inputs.mu[i]), float(inputs.vol[i])
        row = {
            "asset": a,
            "expected_return": mu,
            "volatility": vol,
            "sharpe": (mu - rf) / vol if (rf is not None and vol > 0) else None,
        }
        if returns is not None and periods_per_year and a in returns:
            r = returns[a].dropna()
            h = history_metrics(r, periods_per_year, rf)
            row.update(
                realised_cagr=h.get("realised_cagr"),
                sortino=h.get("sortino"),
                max_drawdown=h.get("max_drawdown"),
                var_95_period=h.get("var_95_period"),
                skewness=float(r.skew()),
                excess_kurtosis=float(r.kurt()),
                worst_period=h.get("worst_period"),
                best_period=h.get("best_period"),
            )
        rows.append(row)
    return pd.DataFrame(rows).set_index("asset")


def growth_table(weights: Mapping[str, np.ndarray], returns: pd.DataFrame) -> pd.DataFrame:
    """Growth of 1 for several portfolios (columns), from fixed weights rebalanced every period."""
    return pd.DataFrame({name: growth(portfolio_returns(w, returns)) for name, w in weights.items()})
