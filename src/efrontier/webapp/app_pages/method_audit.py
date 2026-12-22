"""Overfitting audit page: is the best of all these strategies more than luck?"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from efrontier.methods.audit import AuditSettings
from efrontier.webapp import methods_ui as ui

KEY = "audit"
CHART = {"displaylogo": False}


def settings_form() -> AuditSettings:
    c1, c2 = st.columns(2, gap="large")
    with c1:
        cost = ui.cost_input(KEY)
        years = ui.years_slider(KEY, 20, 6, 25)
    with c2:
        blocks = st.select_slider("Blocks of history", [6, 8, 10, 12, 14], 10, key="aud_blocks",
                                  help="The history is cut into this many blocks and split in halves in every possible way")
        train = st.slider("Years before the first pick", 1, 8, 3, key="aud_train")
    return AuditSettings(blocks=int(blocks), min_train_years=float(train), cost_bp=cost, years=years)


def extra(result) -> None:
    ranks = result.extras.get("ranks")
    if ranks is not None and len(ranks):
        fig = go.Figure(go.Histogram(x=ranks, xbins=dict(start=0, end=1.0001, size=0.1), marker_color=ui.colours()[0],
                                     hovertemplate="%{x}: %{y} splits<extra></extra>"))
        fig.add_vline(x=0.5, line=dict(color="gray", dash="dot", width=1))
        fig.update_xaxes(title="Rank in the other half of the history (0 worst, 100% best)", tickformat=".0%", range=[0, 1])
        fig.update_yaxes(title="Splits")
        st.plotly_chart(ui._layout(fig, "Where the best strategy of one half ended up in the other", height=320),
                        key="aud_ranks", config=CHART)
    st.dataframe(result.tables["strategies"], hide_index=True, column_config={
        "strategy": st.column_config.TextColumn("Strategy", pinned=True, width="large"),
        "sharpe": st.column_config.NumberColumn("Sharpe", format="%.2f"),
        "growth": st.column_config.NumberColumn("Growth a year", format="percent"),
        "dsr_one_try": st.column_config.NumberColumn("DSR as if tried once", format="percent"),
        "dsr": st.column_config.NumberColumn("DSR for every try", format="percent"),
        "passes": st.column_config.CheckboxColumn("Passes")}, alt="Every strategy and its deflated Sharpe ratio")
    with st.expander("What following the best so far would have held"):
        st.dataframe(result.tables["choices"], hide_index=True, column_config={"from": "From", "followed": "Strategy"},
                     alt="Yearly choices")


HOW = """
- This page backtests the other pages' methods on your assets with their standard settings, or takes the results of **Run
  all** on the Frontier page, and counts every distinct strategy as a try.
- **Probability of overfitting**: split the history in two in every way; how often does the best of one half fall in the
  bottom half of the other? Near 50% or above, the ranking of these strategies tells you nothing.
- **Passing the gate** means a Sharpe ratio over cash too high for the luckiest of that many tries. **As if tried once**
  shows how good the same numbers look when the search is hidden.
- The two growth lines ask what a person who always followed the best strategy so far would have earned.
"""

ui.page(KEY, settings_form, extra, HOW)
