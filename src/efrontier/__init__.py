"""efrontier: efficient frontier infrastructure.

Layers, from the bottom up:

* ``efrontier.model``: market inputs (expected returns, covariance), constraints and results.
* ``efrontier.optimize``: closed-form Markowitz frontier and a constrained QP engine.
* ``efrontier.estimation``: from price histories to annualised expected returns and covariance.
* ``efrontier.dsr``: the deflated Sharpe ratio and the portfolio that maximises it.
* ``efrontier.data``: market-data sources (Yahoo Finance, CoinGecko, Binance, CSV) and a price cache.
* ``efrontier.assets``: asset registry and reference parsing.
* ``efrontier.llm``: Claude and OpenRouter clients and the asset-resolution agent.
* ``efrontier.pipeline``: end-to-end runs driven by a ``RunConfig``.
* ``efrontier.cli``, ``efrontier.service`` (FastAPI) and ``efrontier.webapp`` (Streamlit): interfaces.
* ``efrontier.i18n`` and ``efrontier.typography``: English, Arabic, Chinese and Persian for the web app, charts and pages.
"""

__version__ = "0.15"

from .model import Constraints, FrontierResult, GroupConstraint, MarketInputs, Portfolio
from .optimize import compute_frontier

__all__ = [
    "__version__",
    "Constraints",
    "FrontierResult",
    "GroupConstraint",
    "MarketInputs",
    "Portfolio",
    "compute_frontier",
]
