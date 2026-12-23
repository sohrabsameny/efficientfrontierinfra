"""Exchange rates page: every conversion between the five base currencies, daily over 25 years and more."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from efrontier import __version__
from efrontier.data import BASE_CURRENCIES, FxRates
from efrontier.data.fx import latest_cash_rate
from efrontier.errors import EfrontierError
from efrontier.glossary import tip
from efrontier.i18n import day, number, tr
from efrontier.webapp.methods_ui import _layout, colours, log_ticks
from efrontier.webapp.state import currency_picker, workspace
from efrontier.webapp.display import show_chart, show_table

st.title(tr("Exchange rates"), help=tip("exchange_rate"))
st.caption(tr("What the other currencies were worth in the base currency, day by day. Runs convert every asset's "
              "prices with these rates."))
c1, c2 = st.columns([1, 2], gap="large", vertical_alignment="bottom")
with c1:
    base = currency_picker()
with c2:
    years = st.slider(tr("History (years)"), 1, 40, 25, key="fx_years", persist_state="session",
                      help=tip("history_years", tr("The euro starts in January 1999; the others go back to 1986")))


def _show() -> None:
    ws = workspace()
    rates = FxRates(ws.sources.get("yahoo"), ws.cache)
    try:
        table = rates.table(base, years)
    except EfrontierError as exc:
        st.error(tr(exc), icon=":material/error:")
        return
    order = list(BASE_CURRENCIES)
    with st.container(horizontal=True):
        for c in table.columns:
            s = table[c].dropna()
            st.metric(tr("1 {currency} in {base}", currency=c, base=base),
                      tr(number(s.iloc[-1], ",.4g" if s.iloc[-1] >= 1000 else ".4f")),
                      tr("{change} since {month}", change=number(s.iloc[-1] / s.iloc[0] - 1, "+.1%"),
                         month=day(s.index[0], "%b %Y")), border=True, delta_color="off", delta_arrow="up" if s.iloc[-1] >= s.iloc[0] else "down",
                      help=tip("unit_in_base", tr("Close of {day}", day=day(s.index[-1], "%d %b %Y"))))
    indexed = table / table.bfill().iloc[0] * 100.0
    weekly, raw = indexed.resample("W-FRI").last(), table.resample("W-FRI").last()
    fig = go.Figure()
    for c in weekly.columns:
        fig.add_trace(go.Scatter(x=weekly.index, y=weekly[c], name=c, mode="lines", customdata=raw[c],
                                 line=dict(color=colours()[order.index(c)], width=2),
                                 hovertemplate="%{y:.1f} (1 " + c + " = %{customdata:.5g} " + base + ")"))
    _layout(fig, tr("Value of each currency in {base}, first day = 100", base=base), height=420, log=True)
    ticks = log_ticks(float(weekly.min().min()), float(weekly.max().max()))
    fig.update_yaxes(tickvals=ticks, ticktext=[f"{v:g}" for v in ticks])
    show_chart(fig, key="fx_chart", config={"displaylogo": False})
    st.caption(tr("Above 100 the currency has gained against {base}. Weekly closes; the downloads are daily.",
                  base=base))

    st.subheader(tr("Every conversion today"), help=tip("conversion_table"))
    last = {b: rates.table(b, 1).ffill().iloc[-1] for b in order}
    grid = pd.DataFrame({b: {c: (1.0 if b == c else float(last[b][c])) for c in order} for b in order})
    grid.insert(0, "of", [f"{tr(number(1))} {c}" for c in order])
    grid["cash"] = [latest_cash_rate(c) for c in order]
    show_table(grid, column_config={
        "of": st.column_config.TextColumn(tr("One unit"), pinned=True, width=90, help=tip("conversion_table")),
        **{c: st.column_config.NumberColumn(tr("in {currency}", currency=c), format="%.5g", help=tip(c.lower())) for c in order},
        "cash": st.column_config.NumberColumn(tr("Short-term rate"), format="%.2f%%", help=tip(
            "short_term_rate", tr("A year; what cash earns in that currency in Through time and on the Methods pages"))),
    }, alt=tr("Exchange rates between the five currencies and their short-term rates"))
    tag = f"efrontier_fx_{table.index[-1].date().isoformat()}"
    with st.container(horizontal=True):
        st.download_button(tr("All 20 conversions, daily (CSV)"), icon=":material/table:", key="fx_dl_all", type="primary",
                           data=lambda: rates.all_pairs(years).to_csv(date_format="%Y-%m-%d", float_format="%.8g"),
                           file_name=f"{tag}_all_v{__version__}.csv", mime="text/csv", on_click="ignore")
        st.download_button(tr("Into {base} only (CSV)", base=base), icon=":material/table:", key="fx_dl_base",
                           data=lambda: table.to_csv(date_format="%Y-%m-%d", float_format="%.8g"),
                           file_name=f"{tag}_{base}_v{__version__}.csv", mime="text/csv", on_click="ignore")
    with st.expander(tr("Where the rates come from"), icon=":material/help:"):
        st.markdown(
            tr("Federal Reserve H.10 noon buying rates in New York (through FRED), and Yahoo Finance for the days after "
            "the last shipped rate. Every conversion goes through the US dollar, so all 20 agree with each other. "
            "Before 2005 the yuan was close to fixed against the dollar.\n\n"
            "Short-term rates: 3-month Treasury bill (USD), 3-month interbank rate (CNY), overnight call rate (JPY), "
            "overnight interbank rate and from October 2019 €STR (EUR), SONIA (GBP), all through FRED."))


_show()
