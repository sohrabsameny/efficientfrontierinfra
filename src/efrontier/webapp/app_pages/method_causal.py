"""Causal links page: the graph learned from weekly returns and its portfolio."""

from __future__ import annotations

import math

import plotly.graph_objects as go
import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.causal import CausalSettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import show_chart, show_table

KEY = "causal"
CHART = {"displaylogo": False}


def settings_form() -> CausalSettings:
    c1, c2 = st.columns(2, gap="large")
    with c1:
        years = ui.years_slider(KEY, 12, 6, 25)
        cost = ui.cost_input(KEY)
    with c2:
        weeks = st.select_slider(tr("Learn from the last (weeks)"), [104, 156, 208, 260], 208, key="cau_weeks",
                                 help=tip("learn_weeks"))
        min_t = st.slider(tr("Keep links with |t| above"), 1.0, 5.0, 2.0, step=0.5, key="cau_t", help=tip("min_t"))
    return CausalSettings(lookback_weeks=int(weeks), min_t=float(min_t), cost_bp=cost, years=years)


def link_figure(links, order) -> go.Figure:
    """Assets on a circle in causal order; arrows from cause to effect, solid for the same week, dotted for the next."""
    cols = ui.colours()
    at = {a: (math.sin(2 * math.pi * i / len(order)), math.cos(2 * math.pi * i / len(order))) for i, a in enumerate(order)}
    fig = go.Figure()
    for row in links.to_dict("records"):
        if row["cause"] == row["effect"]:
            continue
        (x0, y0), (x1, y1) = at[row["cause"]], at[row["effect"]]
        same = row["when"] == "same week"
        length = max(math.hypot(x1 - x0, y1 - y0), 1e-9)
        gap = 0.16 / length
        side = 0.035 if same else -0.035  # two links between the same assets run side by side
        dx, dy = side * (y0 - y1) / length, side * (x1 - x0) / length
        if (row["cause"], row["effect"]) != tuple(sorted((row["cause"], row["effect"]))):
            dx, dy = -dx, -dy
        x0, x1, y0, y1 = x0 + dx, x1 + dx, y0 + dy, y1 + dy
        fig.add_annotation(x=x1 - (x1 - x0) * gap, y=y1 - (y1 - y0) * gap, ax=x0 + (x1 - x0) * gap, ay=y0 + (y1 - y0) * gap,
                           xref="x", yref="y", axref="x", ayref="y", showarrow=True, arrowhead=2, text="",
                           arrowwidth=1 + 3 * min(abs(row["strength"]), 1), arrowcolor=cols[0] if same else cols[1],
                           opacity=0.9 if same else 0.6)
    for name, colour in ((tr("Moves it the same week"), cols[0]), (tr("Leads it by a week"), cols[1])):
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name=name, line=dict(color=colour, width=3)))
    fig.add_trace(go.Scatter(x=[at[a][0] for a in order], y=[at[a][1] for a in order], mode="markers+text", text=order,
                             textposition="top center", marker=dict(size=16, color=cols[4]), showlegend=False,
                             hoverinfo="text"))
    fig = ui._layout(fig, tr("Links the data supports now, from cause to effect"), height=480)
    fig.update_xaxes(visible=False, range=[-1.5, 1.5])
    fig.update_yaxes(visible=False, range=[-1.3, 1.4], scaleanchor="x")
    return fig.update_layout(hovermode="closest")


def extra(result) -> None:
    links = result.tables["links"]
    if len(links):
        show_chart(link_figure(links, result.extras["order"]), key="cau_graph", config=CHART)
        show_table(links, column_config={
            "cause": st.column_config.Column(tr("From@@cause"), help=tip("link_from")),
            "effect": st.column_config.Column(tr("To@@effect"), help=tip("link_to")),
            "when": st.column_config.Column(tr("When"), help=tip("link_when")),
            "strength": st.column_config.NumberColumn(tr("Effect of a 1% move (%)"), format="%.2f",
                                                      help=tip("link_strength")),
            "t": st.column_config.NumberColumn(tr("t-statistic"), format="%.1f",
                                               help=tip("t_statistic"))}, alt=tr("Links between the assets"))
    else:
        st.info(tr("No link is strong enough at this threshold: the graph treats the assets as unrelated."),
                icon=":material/info:")
    ui.weights_view(result)


HOW = N_("""
- The graph is learned from **weekly** returns: first which assets lead others by a week, then which way the same-week moves
  run. Weak links are dropped, and the portfolio is minimum variance on the covariance that the rest implies.
- **Causal covariance** against **correlation covariance** is the same portfolio problem on the same weeks.
- The arrows assume that nothing outside the graph moves two assets at once. Markets do exactly that, so take them as a
  description, not as proof. The careful published test found no significant gain.
""")

ui.page(KEY, settings_form, extra, HOW)
