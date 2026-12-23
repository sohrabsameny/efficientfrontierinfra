"""Diversity weighting page: stochastic portfolio theory's mu^p portfolios against a drifting benchmark."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.diversity import DiversitySettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import edit_table, show_chart

KEY = "diversity"


def settings_form() -> DiversitySettings:
    c1, c2 = st.columns(2, gap="large")
    with c1:
        years = ui.years_slider(KEY, 10, 2, 25)
        cost = ui.cost_input(KEY)
        p = st.slider(tr("Parameter p"), -1.0, 1.0, 0.5, step=0.25, key="div_p", help=tip("parameter_p"))
    with c2:
        st.markdown(tr("**Market capitalisations** (optional, any one unit, at the end date). Without them the "
                       "benchmark is the base mix bought once and left to drift."), help=tip("market_cap"))
        assets = st.session_state.get("assets", [])
        caps = edit_table(pd.DataFrame({"asset": assets, "cap": [None] * len(assets)}).astype({"cap": "float64"}),
                              hide_index=True, key=f"div_caps_{'|'.join(assets)}", column_config={
                                  "asset": st.column_config.TextColumn(tr("Asset"), disabled=True, help=tip("asset")),
                                  "cap": st.column_config.NumberColumn(tr("Capitalisation"), min_value=0.0,
                                                                       help=tip("market_cap"))},
                              alt=tr("Market capitalisations"))
    given = {r["asset"]: float(r["cap"]) for r in caps.to_dict("records") if pd.notna(r["cap"]) and r["cap"] > 0}
    if 0 < len(given) < len(assets):
        st.caption(tr("Fill every asset's capitalisation, or none: until then the benchmark is the drifting base mix."))
    return DiversitySettings(p=float(p), grid=tuple(sorted({0.5, 0.0, -0.5, float(p)}, reverse=True)),
                             caps=given if len(given) == len(assets) and given else None, cost_bp=cost, years=years)


def extra(result) -> None:
    d = result.tables["decomposition"]
    show_chart(ui.bar_figure(d, "strategy", ["drift_per_year", "generating_function_per_year"],
                             tr("Log return over the benchmark a year: drift and generating function"), percent=True),
               key="div_decomp", config={"displaylogo": False})
    mu = result.extras.get("market_weights")
    if mu is not None and len(mu):
        monthly = mu.resample("ME").last()
        fig = go.Figure()
        for i, a in enumerate(monthly.columns):
            fig.add_trace(go.Scatter(x=monthly.index, y=monthly[a], name=a, stackgroup="one", mode="lines",
                                     line=dict(width=0.5, color=ui.colours()[i % 8])))
        show_chart(ui._layout(fig, tr("Benchmark weights as they drift"), height=320, percent=True), key="div_mu",
                   config={"displaylogo": False})
    st.caption(tr("Benchmark: {benchmark}.", benchmark=result.settings.get('benchmark', '')))


HOW = N_("""
- The benchmark lets its weights drift with prices. The diversity-weighted portfolio holds mu^p of those weights and
  rebalances monthly, so it sells what has grown and buys what has shrunk.
- **Drift** is the part of its log return over the benchmark that comes from rebalancing between assets that move apart,
  after costs; the **generating function** term is the change in how concentrated the benchmark became, which can go
  either way. Theory expects the drift to persist.
- The theory assumes a broad equity market of many names; with a few assets of different kinds, read it as a study of
  rebalancing against letting the mix drift.
""")

ui.page(KEY, settings_form, extra, HOW)
