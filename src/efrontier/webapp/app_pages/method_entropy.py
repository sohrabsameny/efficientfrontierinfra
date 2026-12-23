"""Entropy pooling page: views reweight history, then mean against tail loss."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.entropy import EntropySettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import edit_table

KEY = "entropy"
CHART = {"displaylogo": False}


def settings_form() -> EntropySettings:
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = ui.years_slider(KEY, 10, 5, 25)
        cost = ui.cost_input(KEY)
    with c2:
        confidence = st.slider(tr("Confidence in the views (%)"), 0, 100, 50, step=5, key="ent_conf",
                               help=tip("view_confidence"))
        aversion = st.slider(tr("Weight of tail loss"), 0.0, 2.0, 0.2, step=0.05, key="ent_aversion",
                             help=tip("tail_weight"))
    with c3:
        level = st.slider(tr("CVaR level (%)"), 80, 99, 95, key="ent_level", help=tip("cvar_level", tr("95 averages "
                                                                                                       "the worst 5% "
                                                                                                       "of months")))
        lookback = st.select_slider(tr("Scenarios from the last (days)"), [504, 756, 1008, 1260], 756, key="ent_lookback",
                                    help=tip("scenarios"))
    st.markdown(tr("**Your views for today** (optional): expected return a year in %. They change the last weights "
                   "column, not the backtest, which uses momentum views known at the time."), help=tip("views_today"))
    assets = st.session_state.get("assets", [])
    table = edit_table(pd.DataFrame({"asset": assets, "view": [None] * len(assets)}).astype({"view": "float64"}),
                           hide_index=True, key=f"ent_views_{'|'.join(assets)}", alt=tr("Your expected returns"), column_config={
                               "asset": st.column_config.TextColumn(tr("Asset"), disabled=True, help=tip("asset")),
                               "view": st.column_config.NumberColumn(tr("Expected return % a year"), min_value=-90.0,
                                                                     max_value=1000.0, help=tip("expected_return"))})
    views = {r["asset"]: float(r["view"]) / 100 for r in table.to_dict("records") if pd.notna(r["view"])}
    return EntropySettings(lookback_days=int(lookback), view_confidence=confidence / 100, cvar_level=level / 100,
                           cvar_aversion=float(aversion), views=views or None, cost_bp=cost, years=years)


def extra(result) -> None:
    ui.weights_view(result)


HOW = N_("""
- History's scenarios stay as they are; the views only change how likely each one is, by the smallest change that makes
  them true. The backtest's view is a **momentum ranking**: the assets' expected returns order as their last 12 months did,
  without the latest one.
- **With views** and **without views** solve the same problem, mean minus tail loss (CVaR), so the difference is the views.
- The method adds what the views are worth and nothing more. The one outside test in the evidence review found no significant
  gain.
""")

ui.page(KEY, settings_form, extra, HOW)
