"""Reference portfolio page: one budget of active risk around a simple mix."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.reference import ReferenceSettings
from efrontier.webapp import methods_ui as ui

KEY = "reference"
CHART = {"displaylogo": False}


def settings_form() -> ReferenceSettings:
    c1, c2 = st.columns(2, gap="large")
    with c1:
        years = ui.years_slider(KEY, 10, 3, 25)
        cost = ui.cost_input(KEY)
    with c2:
        active = st.slider(tr("Active risk budget (% a year)"), 0.5, 15.0, 3.0, step=0.5, key="ref_active",
                           help=tip("active_budget"))
        lookback = st.select_slider(tr("Estimation window (days)"), [126, 252, 504], 252, key="ref_lookback",
                                    help=tip("estimation_window"))
    return ReferenceSettings(active_risk=active / 100, lookback_days=int(lookback), cost_bp=cost, years=years)


def extra(result) -> None:
    ui.weights_view(result, "attribution", N_("Where the active risk went, and what it added"))


HOW = N_("""
- The **reference** is the base mix, the portfolio you would hold with no view. The **total portfolio** may move away from
  it, but only within one budget of active risk for everything together, and never with more total risk.
- **Active risk used** is each asset's average share of the budget; **return added** is what its over- or underweight earned
  a year, before costs.
- The signal is only the last year's average return. The approach is a way of governing risk: it cannot make a weak signal
  strong, and the published lead of funds that work this way owes much to things a page cannot copy.
""")

ui.page(KEY, settings_form, extra, HOW)
