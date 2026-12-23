"""Decision-focused forecasts page: forecasts fitted by the cost of the decisions they drive."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, number, tr
from efrontier.methods.dfl import DFLSettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import show_table

KEY = "dfl"
LOOKBACKS = [21, 63, 126, 252]


def settings_form() -> DFLSettings:
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = ui.years_slider(KEY, 15, 5, 25)
        cost = ui.cost_input(KEY)
    with c2:
        lookbacks = st.multiselect(tr("Trend features (days)"), LOOKBACKS, [252, 63], key="dfl_lookbacks",
                                   format_func=lambda days: tr(number(days)), help=tip("trend_features"))
        train = st.slider(tr("First training (months)"), 24, 72, 36, step=6, key="dfl_train", help=tip("first_training"))
    with c3:
        gamma = st.slider(tr("Risk aversion"), 1.0, 20.0, 5.0, step=0.5, key="dfl_gamma", help=tip("risk_aversion"))
        ridge = st.select_slider(tr("Ridge"), [0.0, 0.001, 0.01, 0.1, 1.0], 0.01, key="dfl_ridge", help=tip("ridge"))
    return DFLSettings(lookbacks=tuple(sorted(lookbacks or [252], reverse=True)), min_train_months=int(train),
                       risk_aversion=float(gamma), ridge=float(ridge), cost_bp=cost, years=years)


def extra(result) -> None:
    show_table(result.tables["coefficients"], column_config={
        "coefficient": st.column_config.Column(tr("Coefficient"), help=tip("coefficient")),
        "decision_focused": st.column_config.NumberColumn(tr("Decision-focused"), format="%.4f",
                                                          help=tip("decision_focused_series")),
        "least_squares": st.column_config.NumberColumn(tr("Least squares"), format="%.4f", help=tip("least_squares")),
    }, alt=tr("The forecast coefficients at the last refit"))


HOW = N_("""
- **Decision-focused**: the coefficients minimise the realised cost of the mean-variance decision (Butler and Kwon's
  closed form, a regression weighted by the inverse covariance). **Least squares**: the usual forecast. Both feed the same
  constrained optimiser each month; **trailing mean** and **equal weight** are the plain benchmarks.
- **Decision cost** is that realised cost on the test months, before constraints (lower is better).
- The features are price trends, so any gain is a learned momentum tilt; the published gains came without trading costs
  and shrank under constraints.
""")

ui.page(KEY, settings_form, extra, HOW)
