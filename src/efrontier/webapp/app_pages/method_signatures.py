"""Signature portfolios page: tilts linear in the signature of the recent price path."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.signatures import SignatureSettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import show_chart

KEY = "signatures"


def settings_form() -> SignatureSettings:
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = ui.years_slider(KEY, 12, 5, 25)
        cost = ui.cost_input(KEY)
    with c2:
        lookback = st.select_slider(tr("Path window (days)"), [21, 42, 63, 126], 63, key="sig_lookback",
                                    help=tip("path_window"))
        train = st.slider(tr("First training (months)"), 24, 72, 36, step=6, key="sig_train", help=tip("first_training"))
    with c3:
        gamma = st.slider(tr("Risk aversion"), 1.0, 20.0, 5.0, step=0.5, key="sig_gamma", help=tip("risk_aversion"))
        ridge = st.select_slider(tr("Ridge"), [0.1, 0.3, 1.0, 3.0, 10.0], 1.0, key="sig_ridge", help=tip("ridge"))
    return SignatureSettings(lookback=int(lookback), min_train_months=int(train), risk_aversion=float(gamma),
                             ridge=float(ridge), cost_bp=cost, years=years)


def extra(result) -> None:
    coef = result.tables["coefficients"]
    show_chart(ui.bar_figure(coef.fillna(0.0), "feature", [N_("levels 1 and 2"), N_("level 1 only")],
                             tr("Coefficients at the last refit")), key="sig_coef", config={"displaylogo": False})


HOW = N_("""
- Each month every asset gets four features from the signature of the last weeks' path: its **move** (level one), the
  **time area** (positive when the gain came late), its **convexity** (half the squared move) and its **lead-lag area**
  with the others. Standardised across the assets, they tilt the base mix; the coefficients are refitted once a year by a
  closed-form mean-variance fit with a ridge penalty.
- **Move only** is the same policy on the level-one feature alone, a momentum tilt: if the full signature does not beat
  it, the path order adds nothing here, as Noguer i Alonso (2026) found in simulation.
""")

ui.page(KEY, settings_form, extra, HOW)
