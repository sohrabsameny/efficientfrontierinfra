"""Jump-model regimes page: each asset's bull and bear regimes and a portfolio that steps out of bear regimes."""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, listing, tr
from efrontier.methods.regimes import RegimeSettings
from efrontier.plotting import DIVERGING_DARK, DIVERGING_LIGHT
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.state import dark_mode
from efrontier.webapp.display import show_chart, show_table

KEY = "regimes"
GRID = RegimeSettings().penalties


def settings_form() -> RegimeSettings:
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = ui.years_slider(KEY, 20, 5, 25)
        cost = ui.cost_input(KEY)
    with c2:
        choose = st.toggle(tr("Choose the penalty at each refit"), True, key="reg_choose",
                           help=tip("choose_penalty", tr("From {f} by the Sharpe ratio of the in/out rule over the "
                                                         "last four years of training (the later half when training "
                                                         "is shorter), as the paper does; the {n} tries count in the "
                                                         "DSR", f=listing(f'{g:g}' for g in GRID), n=len(GRID))))
        penalty = st.slider(tr("Jump penalty (when not chosen)"), 5, 200, 50, step=5, key="reg_penalty",
                            help=tip("jump_penalty"))
    with c3:
        train = st.slider(tr("Training window (years)"), 3, 15, 8, key="reg_train", help=tip("training_window"))
        delay = st.slider(tr("Delay (days)"), 0, 5, 1, key="reg_delay", help=tip("delay"))
    return RegimeSettings(penalty=float(penalty), penalties=GRID if choose else (), train_years=float(train),
                          min_train_years=min(3.0, float(train)), delay=int(delay), cost_bp=cost, years=years)


def extra(result) -> None:
    states = result.extras.get("states")
    if states is not None and len(states):
        weekly = states.resample("W").last()
        z = weekly.T.to_numpy(dtype=float)
        bull, bear = (DIVERGING_DARK if dark_mode() else DIVERGING_LIGHT)[1][1], \
            (DIVERGING_DARK if dark_mode() else DIVERGING_LIGHT)[4][1]
        fig = go.Figure(go.Heatmap(
            z=z, x=weekly.index, y=list(weekly.columns), zmin=0, zmax=1, showscale=False, xgap=0, ygap=2,
            colorscale=[[0, bear], [0.5, bear], [0.5, bull], [1, bull]], text=np.where(z >= 0.5, tr("bull"), tr("bear")),
            hovertemplate=tr("%{y}, week to %{x|%d %b %Y}: %{text}") + "<extra></extra>"))
        fig.update_yaxes(autorange="reversed")
        show_chart(ui._layout(fig, tr("Each asset's regime week by week: blue bull, red bear (labelled walk-forward)"),
                                   height=110 + 34 * len(weekly.columns)),
                        key="reg_states", config={"displaylogo": False})
    table = result.tables["assets"]
    show_table(table, column_config={
        "asset": st.column_config.TextColumn(tr("Asset"), pinned=True, help=tip("asset")),
        "name": st.column_config.Column(tr("Name"), help=tip("name")),
        "regime": st.column_config.Column(tr("Now"), help=tip("regime_now")),
        "since": st.column_config.Column(tr("Since"), help=tip("regime_since")),
        "bull_share": st.column_config.NumberColumn(tr("Time bullish"), format="percent", help=tip("time_bullish")),
        "switches_per_year": st.column_config.NumberColumn(tr("Switches a year"), format="%.1f", help=tip("switches")),
        "rule_cagr": st.column_config.NumberColumn(tr("In/out growth"), format="percent", help=tip("in_out")),
        "hold_cagr": st.column_config.NumberColumn(tr("Hold growth"), format="percent", help=tip("hold")),
        "rule_sharpe": st.column_config.NumberColumn(tr("In/out Sharpe"), format="%.2f", help=tip("in_out")),
        "hold_sharpe": st.column_config.NumberColumn(tr("Hold Sharpe"), format="%.2f", help=tip("hold")),
        "rule_max_drawdown": st.column_config.NumberColumn(tr("In/out drawdown"), format="percent", help=tip("in_out")),
        "hold_max_drawdown": st.column_config.NumberColumn(tr("Hold drawdown"), format="percent", help=tip("hold")),
        "penalty": st.column_config.NumberColumn(tr("Penalty"), format="%.0f", help=tip("jump_penalty")),
    }, alt=tr("Each asset's regime now and its in/out rule against holding it"))


HOW = N_("""
- **Regime overlay**: each asset keeps its base weight in its bull regime and moves to cash in its bear regime, a day
  after the signal; it also rebalances monthly. **Base portfolio**: the same weights rebalanced monthly.
- **Regimes** are labelled walk-forward: the model is refitted once a year on earlier data and labels each day using only
  the days up to it, so the chart shows what the rule could have known at the time. At each refit the jump penalty is
  the one whose in/out rule did best over the last four training years, unless you fix it.
- **In/out** in the table is the rule on one asset alone (asset or cash) against holding it.
- The published evidence (Shu, Yu and Mulvey) is the authors' own, on single equity indices, and the gain came mostly from
  sitting out long bear markets; expect smaller drawdowns first and a return gain only in long bear markets.
""")

ui.page(KEY, settings_form, extra, HOW)
