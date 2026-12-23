"""Nonlinear shrinkage page: minimum variance on three covariance estimates."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.shrinkage import ShrinkageSettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import show_chart

KEY = "shrinkage"
CHART = {"displaylogo": False}


def settings_form() -> ShrinkageSettings:
    c1, c2 = st.columns(2, gap="large")
    with c1:
        years = ui.years_slider(KEY, 10, 3, 25)
        cost = ui.cost_input(KEY)
    with c2:
        lookback = st.select_slider(tr("Estimation window (days)"), [63, 126, 252, 504], 252, key="shr_lookback",
                                    help=tip("estimation_window", tr("Shorter windows are noisier, which is where "
                                                                     "shrinkage matters")))
    return ShrinkageSettings(lookback_days=int(lookback), cost_bp=cost, years=years)


def extra(result) -> None:
    show_chart(ui.bar_figure(result.tables["eigenvalues"], "factor", ["sample", "linear", "nonlinear"],
                             tr("Volatility of each principal factor under the three estimates"), percent=True),
               key="shr_eigen", config=CHART)
    ui.weights_view(result)


HOW = N_("""
- All three lines hold the **minimum-variance** mix and differ only in the covariance matrix. Compare their **volatility**
  first: that is what a better covariance lowers.
- The chart shows what shrinkage does: it lifts the smallest factors, which an optimiser would otherwise trust too much.
- The gain needs many assets or short windows. With a handful of assets and a year of days the three nearly agree, as the
  published table suggests (0.01 to 0.02 of Sharpe ratio at 30 to 100 stocks).
""")

ui.page(KEY, settings_form, extra, HOW)
