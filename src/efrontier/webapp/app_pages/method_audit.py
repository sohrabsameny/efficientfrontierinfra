"""Overfitting audit page: is the best of all these strategies more than luck?"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.audit import AuditSettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import show_chart, show_table

KEY = "audit"
CHART = {"displaylogo": False}


def settings_form() -> AuditSettings:
    c1, c2 = st.columns(2, gap="large")
    with c1:
        cost = ui.cost_input(KEY)
        years = ui.years_slider(KEY, 20, 6, 25)
    with c2:
        blocks = st.select_slider(tr("Blocks of history"), [6, 8, 10, 12, 14], 10, key="aud_blocks",
                                  help=tip("audit_blocks"))
        train = st.slider(tr("Years before the first pick"), 1, 8, 3, key="aud_train", help=tip("first_pick"))
    return AuditSettings(blocks=int(blocks), min_train_years=float(train), cost_bp=cost, years=years)


def extra(result) -> None:
    ranks = result.extras.get("ranks")
    if ranks is not None and len(ranks):
        fig = go.Figure(go.Histogram(x=ranks, xbins=dict(start=0, end=1.0001, size=0.1), marker_color=ui.colours()[0],
                                     hovertemplate=tr("%{x}: %{y} splits") + "<extra></extra>"))
        fig.add_vline(x=0.5, line=dict(color="gray", dash="dot", width=1))
        fig.update_xaxes(title=tr("Rank in the other half of the history (0 worst, 100% best)"), tickformat=".0%", range=[0, 1])
        fig.update_yaxes(title=tr("Splits"))
        show_chart(ui._layout(fig, tr("Where the best strategy of one half ended up in the other"), height=320),
                   key="aud_ranks", config=CHART)
    show_table(result.tables["strategies"], column_config={
        "strategy": st.column_config.TextColumn(tr("Strategy"), pinned=True, width="large", help=tip("strategy")),
        "sharpe": st.column_config.NumberColumn(tr("Sharpe"), format="%.2f", help=tip("sharpe_ratio")),
        "growth": st.column_config.NumberColumn(tr("Growth a year"), format="percent", help=tip("growth_a_year")),
        "dsr_one_try": st.column_config.NumberColumn(tr("DSR as if tried once"), format="percent", help=tip("dsr_one_try")),
        "dsr": st.column_config.NumberColumn(tr("DSR for every try"), format="percent", help=tip("dsr_every_try")),
        "passes": st.column_config.CheckboxColumn(tr("Passes"),
                                                  help=tip("passes"))}, alt=tr("Every strategy and its deflated "
                                                                               "Sharpe ratio"))
    with st.expander(tr("What following the best so far would have held")):
        show_table(result.tables["choices"], column_config={"from": st.column_config.Column(tr("From@@date"), help=tip("from_date")),
        "followed": st.column_config.Column(tr("Strategy"), help=tip("strategy"))},
                     alt=tr("Yearly choices"))


HOW = N_("""
- This page backtests the other pages' methods on your assets with their standard settings, or takes the results of **Run
  all** on the Frontier page, and counts every distinct strategy as a try.
- **Probability of overfitting**: split the history in two in every way; how often does the best of one half fall in the
  bottom half of the other? Near 50% or above, the ranking of these strategies tells you nothing.
- **Passing the gate** means a Sharpe ratio over cash too high for the luckiest of that many tries. **As if tried once**
  shows how good the same numbers look when the search is hidden.
- The two growth lines ask what a person who always followed the best strategy so far would have earned.
""")

ui.page(KEY, settings_form, extra, HOW)
