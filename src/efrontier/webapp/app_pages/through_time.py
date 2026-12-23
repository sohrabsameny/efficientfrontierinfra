"""Through time page: the maximum-DSR portfolio in rolling windows, how it moved and when it beat luck."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import streamlit as st

from efrontier import __version__
from efrontier.assets import CATEGORIES
from efrontier.atlas import CONFIG as ATLAS_CONFIG
from efrontier.atlas import atlas_html, atlas_plotly
from efrontier.config import parse_config
from efrontier.data.base import utc_today
from efrontier.errors import EfrontierError
from efrontier.glossary import tip
from efrontier.i18n import day, listing, msg, number, same_language, shown, tr
from efrontier.rolling import RollingResult, RollingSettings, rolling_dsr, window_bounds, window_label, years_text
from efrontier.webapp.state import dark_mode
from efrontier.webapp.learn import explain_asset
from efrontier.webapp.state import (
    DEFAULT_ASSETS,
    currency_picker,
    follow_currency,
    num,
    page_path,
    pct,
    probability,
    workspace,
)
from efrontier.webapp.display import show_chart, show_table

FREQUENCIES = {"daily": tr("Daily"), "weekly": tr("Weekly"), "monthly": tr("Monthly")}
RETURNS = {"daily": msg("daily returns"), "weekly": msg("weekly returns"), "monthly": msg("monthly returns")}
RF_MODES = {"tbill": tr("Each window's short-term rate"), "fixed": tr("One fixed rate")}
COVARIANCES = {"ledoit_wolf": tr("Ledoit-Wolf shrinkage"), "sample": tr("Sample"),
               "ewma": tr("Exponentially weighted (EWMA)")}
SR0_FROM = {
    "simulated": tr("Your search on no-skill resamples"),
    "assets": tr("N = number of assets"),
    "effective_assets": tr("N = effective number of assets"),
}
WINDOWS = [0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 7.0, 10.0]
STEPS = [0.25, 0.5, 1.0, 2.0, 3.0, 5.0]
PER_YEAR = {"daily": 252, "weekly": 52, "monthly": 12}
MIN_RETURNS = 30  # what the estimator needs (estimation.min_observations)


def span(years: float) -> str:
    return tr(years_text(years))



ws = workspace()
st.title(tr("Through time"), help=tip("through_time"))
st.caption(tr("The portfolio with the highest deflated Sharpe ratio in each rolling window: how the best mix moved "
              "over the years, and in which windows it was more than luck."))

# ---- assets: the same choice as on the Frontier page
entries = ws.registry.entries()
mine = {e.key for e in entries if not e.shared}
by_key = {e.key: e for e in entries if e.shared and e.key not in mine}
by_key.update({e.key: e for e in entries if not e.shared})
rank = {c: i for i, c in enumerate(CATEGORIES)}
options = [e.key for e in sorted(by_key.values(), key=lambda e: (rank.get(e.category or "other", len(rank)),
                                                                  e.key not in mine, e.key.lower()))]
if "assets" not in st.session_state:
    st.session_state["assets"] = [k for k in DEFAULT_ASSETS if k in options]
st.session_state["assets"] = [k for k in st.session_state["assets"] if k in options]
with st.container(horizontal=True, vertical_alignment="bottom"):
    selected = st.multiselect(
        tr("Assets"), options, key="assets", persist_state="session", placeholder=tr("Choose two or more assets"),
        format_func=lambda k: f"{k} · {shown(by_key[k].name)}",
        help=tip("asset", tr("Shared with the Frontier page. An asset joins a window only when its prices cover that "
                             "window, so younger assets appear in the later windows.")))
    st.page_link(page_path("add_assets"), label=tr("Add an asset"), icon=":material/add:")

base_ccy = currency_picker()
follow_currency("roll_rf")

with st.form("rolling_settings"):
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = st.select_slider(tr("Window"), WINDOWS, value=2.0, key="roll_years", persist_state="session",
                                 format_func=span,
                                 help=tip("window", tr("Each window's length: 6 months, 1 year or more. The "
                                                       "optimisation sees only that window's prices.")))
        step = st.select_slider(tr("Step between windows"), STEPS, value=1.0, key="roll_step", persist_state="session",
                                format_func=span,
                                help=tip("window_step", tr("Each window ends this much earlier than the next one. "
                                                           "With 6-month windows, a 6-month step covers every day "
                                                           "without overlap.")))
        depth = st.slider(tr("Go back (years)"), 1, 40, 25, key="roll_depth", persist_state="session", help=tip("go_back"))
    with c2:
        frequency = st.selectbox(tr("Return frequency"), list(FREQUENCIES), format_func=FREQUENCIES.get, key="roll_freq",
                                 persist_state="session",
                                 help=tip("return_frequency", tr("Daily gives about 500 returns per 2-year window "
                                                                 "and 126 per 6-month window; monthly only 24 and 6")))
        rf_mode = st.radio(tr("Risk-free rate"), list(RF_MODES), format_func=RF_MODES.get, key="roll_rf_mode",
                           persist_state="session",
                           help=tip("risk_free_rate", tr("Rates ran from almost zero to above 5% over 25 years, and "
                                                         "the maximum-DSR mix depends on them. The base currency's "
                                                         "short-term rate (for US dollars the 3-month T-bill) is "
                                                         "averaged over each window.")))
        rf_pct = st.number_input(tr("Fixed rate (% a year)"), value=4.0, step=0.25, format="%.2f", key="roll_rf",
                                 persist_state="session",
                                 help=tip("rf_fixed", tr("With a fixed rate, and in any window without a short-term "
                                                         "rate")))
    with c3:
        long_only = st.toggle(tr("Long-only (no short selling)"), True, key="roll_long", persist_state="session",
                              help=tip("long_only"))
        max_w = st.slider(tr("Maximum weight per asset (%)"), 5, 100, 100, step=5, key="roll_maxw", persist_state="session",
                          help=tip("max_weight"))
        conf = st.slider(tr("Confidence (%)"), 80, 99, 95, key="roll_conf", persist_state="session", help=tip("confidence"))
    with st.expander(tr("More settings"), icon=":material/tune:"):
        m1, m2, m3 = st.columns(3, gap="large")
        with m1:
            covariance = st.selectbox(tr("Covariance"), list(COVARIANCES), format_func=COVARIANCES.get, key="roll_cov",
                                      persist_state="session", help=tip("covariance"))
            end = st.date_input(tr("End date (optional)"), value=None, key="roll_end", persist_state="session",
                                help=tip("end_date", tr("The newest window ends here. Default: today")))
        with m2:
            sr0_from = st.radio(tr("SR₀ (the best Sharpe ratio expected without skill) from"), list(SR0_FROM),
                                format_func=SR0_FROM.get, key="roll_sr0", persist_state="session", help=tip("sr0"))
        with m3:
            simulations = st.slider(tr("No-skill resamples per window"), 50, 400, 200, step=50, key="roll_sims",
                                    persist_state="session",
                                    help=tip("sr0_simulated", tr("Used when SR₀ comes from resamples. Fewer is "
                                                                 "faster and noisier.")))
    submitted = st.form_submit_button(tr("Compute through time"), type="primary", icon=":material/play_arrow:")

end_date = end or utc_today()
monthly = RollingSettings(years=float(years), step=float(step)).monthly_labels
try:
    bounds = window_bounds(end_date, float(years), float(step), float(depth))
    st.caption(tr("{n} windows of {length}, {step} apart, from {first} to {last}. Each takes about a second.",
                  n=len(bounds), length=years_text(years), step=years_text(step),
                  first=window_label(*bounds[0], monthly), last=window_label(*bounds[-1], monthly)))
except EfrontierError as exc:
    bounds = []
    st.warning(tr(exc), icon=":material/warning:")
returns_each = round(PER_YEAR[frequency] * float(years))
if bounds and returns_each < MIN_RETURNS:
    st.warning(tr("Windows of {length} hold about {n} {returns} each, and an estimate needs {need}: choose daily "
                  "returns (or a longer window).", length=years_text(years), n=returns_each, returns=RETURNS[frequency],
                  need=MIN_RETURNS), icon=":material/warning:")


def _config() -> dict:
    raw: dict = {
        "name": "through-time",
        "assets": list(selected),
        "risk_free_rate": rf_pct / 100,
        "period": {"lookback_years": float(depth), "end": end_date.isoformat()},
        "estimation": {"frequency": frequency, "covariance": covariance},
        "constraints": {"short_selling": not long_only},
        "analysis": {"dsr": {"enabled": True, "sr0_from": sr0_from, "confidence": conf / 100, "search": "all",
                             "simulations": simulations},
                     "dro": {"enabled": False}},
        "data": {"base_currency": base_ccy},
    }
    if max_w < 100:
        raw["constraints"]["default_bounds"] = [0.0 if long_only else -max_w / 100, max_w / 100]
    return raw


if submitted and bounds:
    if len(selected) < 2:
        st.warning(tr("Choose at least two assets."), icon=":material/warning:")
    else:
        bar = st.progress(0.0, text=tr("Fetching prices..."))

        def _progress(i: int, n: int, label: str) -> None:
            bar.progress(min(i / max(n, 1), 1.0), text=tr("Window {i} of {n}: {label}", i=i + 1, n=n, label=label)
                         if i < n else tr("Drawing..."))

        try:
            st.session_state["rolling_result"] = rolling_dsr(
                parse_config(_config()), workspace=ws, end=end_date, progress=_progress,
                settings=RollingSettings(years=float(years), step=float(step), depth=float(depth), rf=rf_mode))
            st.session_state.pop("rolling_pick", None)
        except EfrontierError as exc:
            st.error(tr(exc), icon=":material/error:")
        finally:
            bar.empty()

def _show(result: RollingResult) -> None:
    """Metrics, the atlas, the chosen window's details, every window as a table, downloads and a reading guide.

    A function, so that an early return leaves the rest of the app (its footer) to run: st.stop() would not.
    """
    if set(result.assets) != set(selected) or result.base_currency != base_ccy:
        st.info(tr("These results are for the assets and base currency computed last ({currency}). Compute again to "
                   "include your changes.", currency=result.base_currency), icon=":material/history:")
    for note in result.warnings:
        st.warning(tr(note), icon=":material/warning:")

    done = result.computed
    labels = [str(w.label) for w in result.windows]
    shown_label = {str(w.label): tr(w.label) for w in result.windows}
    leads = result.leads()
    top = max(leads, key=leads.get)
    turns = [t for t in result.turnover() if t is not None]
    passed = sum(1 for w in done if w.passes)
    with st.container(horizontal=True):
        st.metric(tr("Windows computed"), tr("{part} of {whole}", part=len(done),
                                             whole=len(result.windows)), border=True,
                  help=tip("windows_computed"))
        st.metric(tr("Mix passes at {confidence} confidence", confidence=number(result.confidence, ".0%")), tr("{part} of {whole}", part=passed,
                                                                      whole=len(done)), border=True,
                  help=tip("mix_passes"))
        st.metric(tr("Change between windows"), pct(np.mean(turns) if turns else None, 0), border=True,
                  help=tip("change_between"))
        st.metric(tr("Largest holding most often"), tr("{asset} · {n} windows", asset=top, n=leads[top]) if done else
                  tr("n/a"), border=True,
                  help=tip("largest_holding"))

    if not done:
        st.error(tr("No window could be computed. {reasons}",
                    reasons=listing(sorted({w.error for w in result.windows if w.error}), "; ")), icon=":material/error:")
        return

    chart = st.container()
    if st.session_state.get("rolling_pick") not in labels:
        st.session_state["rolling_pick"] = done[-1].label
    pick = st.select_slider(tr("Window to inspect"), labels, key="rolling_pick", format_func=shown_label.get,
                            help=tip("window_to_inspect", tr("Highlights the window on the chart and shows its "
                                                             "details below. Play on the chart walks through every "
                                                             "window.")))
    idx = labels.index(pick)
    with chart:
        show_chart(atlas_plotly(result, dark=dark_mode(), highlight=idx), theme=None, config=ATLAS_CONFIG,
                   alt=tr("Rolling maximum-DSR weights, DSR, changes, risk-free rate, coverage and path of the mix"))

    w = result.windows[idx]
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader(tr("Window {label}", label=w.label), help=tip("window"))
        st.caption(tr("{start} to {end}", start=day(w.start), end=day(w.end)))
        if w.ok:
            rows = [{"asset": k, "name": result.names.get(k, k), "weight": w.weights.get(k, 0.0)}
                    for k in result.assets if k in w.assets]
            rows.sort(key=lambda r: -abs(r["weight"]))
            show_table(pd.DataFrame(rows), column_config={
                "asset": st.column_config.Column(tr("Asset"), help=tip("asset")),
                "name": st.column_config.Column(tr("Name"), help=tip("name")),
                "weight": st.column_config.ProgressColumn(tr("Weight"), format="percent", min_value=0.0,
                                                          max_value=max(1.0, max(r["weight"] for r in rows)),
                                                          help=tip("weight")),
            }, alt=tr("Maximum-DSR weights in {label}", label=w.label))
        else:
            st.warning(tr("Not computed: {error}", error=w.error), icon=":material/warning:")
        for k, why in w.missing.items():
            st.caption(tr("{k} is not listed in this window: {why}.", k=k, why=why))
    with right:
        if w.ok:
            verdict = msg("passes at {confidence}" if w.passes else "does not pass at {confidence}",
                          confidence=number(result.confidence, ".0%"))
            st.metric(tr("Deflated Sharpe ratio"), probability(w.dsr), tr(verdict),
                      delta_color="normal" if w.passes else "off", delta_arrow="off", border=True, help=tip("dsr"))
            a, b = st.columns(2)
            a.metric(tr("Realised Sharpe"), num(w.sharpe),
                     help=tip("realised_sharpe", tr("Annualised, of the maximum-DSR mix over this window")))
            b.metric(tr("Luck alone (SR₀)"), num(w.sr0), help=tip("sr0"))
            a.metric(tr("Return"), pct(w.expected_return, 1), help=tip("expected_return"))
            b.metric(tr("Volatility"), pct(w.volatility, 1), help=tip("volatility"))
            a.metric(tr("Risk-free rate"), pct(w.rf), help=tip("risk_free_rate"))
            b.metric(tr("Returns used"), tr(number(w.observations, ",")), help=tip("returns_used"))
            for note in w.notes:
                st.caption(tr(note))

    with st.expander(tr("Every window as a table"), icon=":material/table:"):
        frame = result.frame()
        pct_cols = {k: st.column_config.NumberColumn(k, format="percent", help=explain_asset(k)) for k in result.assets}
        show_table(frame, column_config={
            "window": st.column_config.TextColumn(tr("Window"), pinned=True, help=tip("window")),
            "start": None, "end": None, **pct_cols,
            "dsr": st.column_config.NumberColumn(tr("DSR"), format="percent", help=tip("dsr")),
            "passes": st.column_config.Column(tr("Passes"), help=tip("passes")),
            "sharpe": st.column_config.NumberColumn(tr("Sharpe"), format="%.2f", help=tip("sharpe_ratio")),
            "sr0": st.column_config.NumberColumn(tr("Luck alone"), format="%.2f", help=tip("sr0")),
            "risk_free_rate": st.column_config.NumberColumn(tr("Risk-free"), format="percent", help=tip("risk_free_rate")),
            "expected_return": st.column_config.NumberColumn(tr("Return"), format="percent", help=tip("expected_return")),
            "volatility": st.column_config.NumberColumn(tr("Volatility"), format="percent", help=tip("volatility")),
            "change": st.column_config.NumberColumn(tr("Change"), format="percent", help=tip("change_between")),
            "observations": st.column_config.Column(tr("Returns"), help=tip("returns_used")),
            "not_listed": st.column_config.Column(tr("Not listed"), help=tip("not_listed")),
            "error": st.column_config.Column(tr("Not computed"), help=tip("not_computed")),
        }, alt=tr("Every window's maximum-DSR weights and statistics"))

    tag = f"v{__version__}"
    base = f"efrontier_{utc_today().isoformat()}_dsr_through_time"
    with st.container(horizontal=True):
        st.download_button(tr("Interactive page (HTML)"), data=same_language(lambda: atlas_html(result)), file_name=f"{base}_{tag}.html",
                           mime="text/html", on_click="ignore", icon=":material/description:", key="roll_dl_html",
                           type="primary")
        st.download_button(tr("Table (CSV)"), data=lambda: result.frame().to_csv(index=False), file_name=f"{base}_{tag}.csv",
                           mime="text/csv", on_click="ignore", icon=":material/table:", key="roll_dl_csv")
        st.download_button(tr("Everything (JSON)"), data=lambda: json.dumps(result.to_dict(), indent=2),
                           file_name=f"{base}_{tag}.json", mime="application/json", on_click="ignore",
                           icon=":material/data_object:", key="roll_dl_json")

    with st.expander(tr("How to read the chart"), icon=":material/help:"):
        st.markdown(tr("""
    - **River**: each column is one window's maximum-DSR mix. A ribbon joins an asset's block in one window to its block
      in the next, so a widening ribbon is an asset the search wanted more of. Hatched columns could not be computed.
    - **Curves**: each asset's weight in every window, one line per asset from zero, so you can follow one asset on its
      own. A gap means the asset had no prices in that window.
    - **Deflated Sharpe ratio**: a filled head passes the {confidence} line and a hollow one does not. The head
      wears the colour of that window's largest holding.
    - **Change**: what was bought (above zero) and sold (below) to move from the previous window's mix.
    - **Risk-free rate** (when it varies) and **price history**: hollow dots mark assets not listed yet.
    - **Right**: with three long-only assets, the mix's path through the weight triangle, thicker and darker for recent
      windows and larger for a higher DSR; otherwise each mix's return and volatility. Below, each asset's weight in every
      window (ticks), its middle half (band) and its average (dot).
    - **Play** walks through the windows; hover over any mark for its numbers.

    Each window's mix is the best in hindsight over that window, not a forecast. The DSR deflates for the search inside a
    window, not for looking at {n} windows: with that many looks, a few windows can pass by chance.
    """, confidence=number(result.confidence, ".0%"), n=len(result.windows)))


result: RollingResult | None = st.session_state.get("rolling_result")
if result is not None:
    _show(result)
elif not submitted:
    st.info(tr("Choose assets and press Compute through time. The first run fetches up to 25 years of prices."),
            icon=":material/info:")
