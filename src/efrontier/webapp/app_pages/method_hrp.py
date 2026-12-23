"""Hierarchical risk parity page: capital split down a tree, with the Schur dial."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.hrp import HRPSettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import show_chart

KEY = "hrp"
CHART = {"displaylogo": False}


def settings_form() -> HRPSettings:
    c1, c2 = st.columns(2, gap="large")
    with c1:
        years = ui.years_slider(KEY, 10, 3, 25)
        cost = ui.cost_input(KEY)
    with c2:
        dial = st.slider(tr("Schur dial"), 0.0, 1.0, 0.5, step=0.25, key="hrp_dial", help=tip("schur_dial"))
        lookback = st.select_slider(tr("Estimation window (days)"), [126, 252, 504], 252, key="hrp_lookback",
                                    help=tip("estimation_window"))
    return HRPSettings(dial=float(dial), lookback_days=int(lookback), cost_bp=cost, years=years)


def extra(result) -> None:
    c1, c2 = st.columns(2)
    sweep = result.tables["sweep"]
    show_chart(ui.line_figure(sweep, "dial", "sharpe", tr("Net Sharpe ratio by dial"), x_title=tr("Schur dial")),
               where=c1, key="hrp_sharpe", config=CHART)
    risk = ui.line_figure(sweep, "dial", "volatility", tr("Volatility by dial"), percent=True, x_title=tr("Schur dial"))
    show_chart(risk.update_yaxes(tickformat=".2%"), where=c2, key="hrp_vol", config=CHART)
    corr = result.extras.get("correlation")
    if corr is not None:
        show_chart(ui.heat_figure(corr, tr("Correlation, with similar assets side by side"), "", "",
                                  tr("%{y} and %{x}: %{z:.0%}"), height=160 + 34 * len(corr)), key="hrp_corr", config=CHART)
    ui.weights_view(result)


HOW = N_("""
- Assets are ordered so that similar ones are neighbours, the list is halved again and again, and each split shares capital
  by risk. **Dial 0** never looks at how the halves move together; **dial 1** does fully and is minimum variance.
- The dials tried all count in the DSR. Minimum variance as the benchmark hugs the calmest assets, so in rising markets a
  tree that holds a little more of the others can lead on growth without better skill: check the volatility too.
- Independent tests find no reliable gain over established risk-based portfolios.
""")

ui.page(KEY, settings_form, extra, HOW)
