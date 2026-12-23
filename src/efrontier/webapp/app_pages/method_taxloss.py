"""Tax-loss harvesting page: a month-by-month simulation of harvesting losses on the base portfolio."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.taxloss import TaxSettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.display import show_chart, show_table

KEY = "taxloss"


def settings_form() -> TaxSettings:
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = ui.years_slider(KEY, 10, 2, 25)
        initial = st.number_input(tr("Initial investment"), 1_000.0, 1e9, 100_000.0, step=10_000.0, key="tax_initial",
                                  help=tip("initial_investment"))
        monthly = st.number_input(tr("Monthly contribution"), 0.0, 1e8, 1_000.0, step=500.0, key="tax_monthly",
                                  help=tip("monthly_contribution"))
    with c2:
        short = st.slider(tr("Short-term tax rate (%)"), 0, 60, 35, key="tax_short", help=tip("short_tax"))
        long_ = st.slider(tr("Long-term tax rate (%)"), 0, 60, 15, key="tax_long", help=tip("long_tax"))
        days = st.number_input(tr("Long-term after (days)"), 0, 3650, 365, step=30, key="tax_days", help=tip("long_after"))
    with c3:
        wash = st.toggle(tr("Wash-sale rule"), True, key="tax_wash", help=tip("wash_sale"))
        threshold = st.slider(tr("Harvest losses larger than (%)"), 0, 30, 0, key="tax_threshold",
                              help=tip("harvest_threshold"))
        cost = ui.cost_input(KEY)
    return TaxSettings(initial=float(initial), monthly=float(monthly), short_rate=short / 100, long_rate=long_ / 100,
                       long_after_days=int(days), wash_sale=bool(wash), threshold=threshold / 100, cost_bp=cost,
                       years=years)


def extra(result) -> None:
    years = result.tables["years"].copy()
    if len(years):
        years[["losses_harvested", "tax_credit"]] = years[["losses_harvested", "tax_credit"]].round(0)
        show_chart(ui.bar_figure(years, "year", ["tax_credit"], tr("Tax credits banked each year")), key="tax_years",
                   config={"displaylogo": False})
        show_table(years, column_config={
            "year": st.column_config.NumberColumn(tr("Year"), format="%d", help=tip("plan_year")),
            "losses_harvested": st.column_config.NumberColumn(tr("Losses harvested"), format="localized",
                                                              help=tip("losses_harvested")),
            "tax_credit": st.column_config.NumberColumn(tr("Tax credit"), format="localized", help=tip("tax_credits")),
            "harvests": st.column_config.Column(tr("Harvests"), help=tip("harvests")),
            "credit_share_of_value": st.column_config.NumberColumn(tr("Credit / portfolio"), format="percent",
                                                                   help=tip("credit_share")),
        }, alt=tr("Losses harvested and tax credits by year"))
    else:
        st.info(tr("No lot stood below its cost on a month end, so there was nothing to harvest."), icon=":material/info:")


HOW = N_("""
- **Tax alpha** is the difference in money-weighted after-tax returns a year, after selling everything at the end and
  paying tax on the gains (both portfolios). **Before the final sale** leaves that last tax out: harvesting mostly
  defers tax, so this number is larger.
- A lot is harvested when it stands below its cost by more than the threshold and its credit pays for selling it and
  buying it back. Credits assume gains elsewhere to offset them and are reinvested at once. The benefit is largest in the first years
  and when new money keeps arriving, because new lots have new losses to harvest.
- Rates and rules are simplified and are not tax advice. Where capital gains are not taxed, harvesting is worth nothing.
""")

ui.page(KEY, settings_form, extra, HOW)
