"""Conformal robust optimisation page: a worst case sized by past forecast errors."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.conformal import ConformalSettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import show_chart, show_table

KEY = "conformal"
CHART = {"displaylogo": False}


def settings_form() -> ConformalSettings:
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = ui.years_slider(KEY, 12, 5, 25)
        cost = ui.cost_input(KEY)
    with c2:
        coverage = st.slider(tr("Target coverage (%)"), 50, 95, 80, step=5, key="con_cov", help=tip("target_coverage"))
        calibration = st.slider(tr("Calibration window (months)"), 24, 120, 60, step=12, key="con_cal",
                                help=tip("calibration_window"))
    with c3:
        lookback = st.select_slider(tr("Estimation window (days)"), [126, 252, 504], 252, key="con_lookback",
                                    help=tip("estimation_window"))
        gamma = st.slider(tr("Risk aversion of the unprotected mix"), 1.0, 20.0, 5.0, step=0.5, key="con_gamma",
                          help=tip("unprotected_aversion"))
    return ConformalSettings(coverage=coverage / 100, calibration_months=int(calibration), lookback_days=int(lookback),
                             risk_aversion=float(gamma), cost_bp=cost, years=years)


def extra(result) -> None:
    radii = result.extras.get("radii")
    if radii is not None and len(radii):
        cols = ui.colours()
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=radii.index, y=radii["next"], name=tr("What happened next month"), mode="markers",
                                 marker=dict(color=cols[4], size=7)))
        fig.add_trace(go.Scatter(x=radii.index, y=radii["radius"], name=tr("Conformal limit"), mode="lines",
                                 line=dict(color=cols[0], width=2)))
        fig.add_trace(go.Scatter(x=radii.index, y=radii["normal"], name=tr("Normal-theory limit"), mode="lines",
                                 line=dict(color=cols[1], width=2, dash="dash")))
        show_chart(ui._layout(fig, tr("Distance of each month from its forecast, against the two limits")), key="con_radii",
                   config=CHART)
    show_table(result.tables["coverage"], column_config={
        "set": st.column_config.Column(tr("Set"), help=tip("set_column")),
        "target": st.column_config.NumberColumn(tr("Target"), format="percent", help=tip("target_coverage")),
        "covered": st.column_config.NumberColumn(tr("Months inside"), format="percent", help=tip("months_inside")),
        "average_radius": st.column_config.NumberColumn(tr("Average limit"), format="%.2f", help=tip("average_limit")),
        "months": st.column_config.Column(tr("Months"), help=tip("months_tested"))},
        alt=tr("Coverage of each set"))
    ui.weights_view(result)


HOW = N_("""
- The portfolio is the best one for the **worst month inside a set** of plausible months. The set's size comes from how far
  past months fell from their forecasts (**conformal**) or from the normal distribution (**normal theory**).
- **Months inside** should be close to the target. When it is for one set and not the other, that one describes the risk
  better, whatever the growth lines say.
- Both protected portfolios sit near minimum variance. **No protection** is the ordinary mean-variance mix on the same
  forecasts. Published tests find better coverage, not better returns.
""")

ui.page(KEY, settings_form, extra, HOW)
