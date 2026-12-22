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
from efrontier.dsr import probability
from efrontier.errors import EfrontierError
from efrontier.glossary import tip
from efrontier.rolling import RollingResult, RollingSettings, rolling_dsr, window_bounds, window_label, years_text
from efrontier.webapp.components import dark_mode
from efrontier.webapp.learn import explain_asset
from efrontier.webapp.state import DEFAULT_ASSETS, currency_picker, follow_currency, page_path, workspace

FREQUENCIES = {"daily": "Daily", "weekly": "Weekly", "monthly": "Monthly"}
RF_MODES = {"tbill": "Each window's short-term rate", "fixed": "One fixed rate"}
COVARIANCES = {"ledoit_wolf": "Ledoit-Wolf shrinkage", "sample": "Sample", "ewma": "Exponentially weighted (EWMA)"}
SR0_FROM = {
    "simulated": "Your search on no-skill resamples",
    "assets": "N = number of assets",
    "effective_assets": "N = effective number of assets",
}
WINDOWS = [0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 7.0, 10.0]
STEPS = [0.25, 0.5, 1.0, 2.0, 3.0, 5.0]
PER_YEAR = {"daily": 252, "weekly": 52, "monthly": 12}
MIN_RETURNS = 30  # what the estimator needs (estimation.min_observations)

ws = workspace()
st.title("Through time", help=tip("through_time"))
st.caption("The portfolio with the highest deflated Sharpe ratio in each rolling window: how the best mix moved "
           "over the years, and in which windows it was more than luck.")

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
        "Assets", options, key="assets", persist_state="session", placeholder="Choose two or more assets",
        format_func=lambda k: f"{k} · {by_key[k].name}",
        help=tip("asset", "Shared with the Frontier page. An asset joins a window only when its prices cover that "
                          "window, so younger assets appear in the later windows."))
    st.page_link(page_path("add_assets"), label="Add an asset", icon=":material/add:")

base_ccy = currency_picker()
follow_currency("roll_rf")

with st.form("rolling_settings"):
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = st.select_slider("Window", WINDOWS, value=2.0, key="roll_years", persist_state="session",
                                 format_func=years_text,
                                 help=tip("window", "Each window's length: 6 months, 1 year or more. The optimisation"
                                                    " sees only that window's prices."))
        step = st.select_slider("Step between windows", STEPS, value=1.0, key="roll_step", persist_state="session",
                                format_func=years_text,
                                help=tip("window_step", "Each window ends this much earlier than the next one. With "
                                                        "6-month windows, a 6-month step covers every day without "
                                                        "overlap."))
        depth = st.slider("Go back (years)", 1, 40, 25, key="roll_depth", persist_state="session", help=tip("go_back"))
    with c2:
        frequency = st.selectbox("Return frequency", list(FREQUENCIES), format_func=FREQUENCIES.get, key="roll_freq",
                                 persist_state="session",
                                 help=tip("return_frequency", "Daily gives about 500 returns per 2-year window and "
                                                              "126 per 6-month window; monthly only 24 and 6"))
        rf_mode = st.radio("Risk-free rate", list(RF_MODES), format_func=RF_MODES.get, key="roll_rf_mode",
                           persist_state="session",
                           help=tip("risk_free_rate", "Rates ran from almost zero to above 5% over 25 years, and the "
                                                      "maximum-DSR mix depends on them. The base currency's short-"
                                                      "term rate (for US dollars the 3-month T-bill) is averaged over"
                                                      " each window."))
        rf_pct = st.number_input("Fixed rate (% a year)", value=4.0, step=0.25, format="%.2f", key="roll_rf",
                                 persist_state="session",
                                 help=tip("rf_fixed", "With a fixed rate, and in any window without a short-term rate"))
    with c3:
        long_only = st.toggle("Long-only (no short selling)", True, key="roll_long", persist_state="session",
                              help=tip("long_only"))
        max_w = st.slider("Maximum weight per asset (%)", 5, 100, 100, step=5, key="roll_maxw", persist_state="session",
                          help=tip("max_weight"))
        conf = st.slider("Confidence (%)", 80, 99, 95, key="roll_conf", persist_state="session", help=tip("confidence"))
    with st.expander("More settings", icon=":material/tune:"):
        m1, m2, m3 = st.columns(3, gap="large")
        with m1:
            covariance = st.selectbox("Covariance", list(COVARIANCES), format_func=COVARIANCES.get, key="roll_cov",
                                      persist_state="session", help=tip("covariance"))
            end = st.date_input("End date (optional)", value=None, key="roll_end", persist_state="session",
                                help=tip("end_date", "The newest window ends here. Default: today"))
        with m2:
            sr0_from = st.radio("SR₀ (the best Sharpe ratio expected without skill) from", list(SR0_FROM),
                                format_func=SR0_FROM.get, key="roll_sr0", persist_state="session", help=tip("sr0"))
        with m3:
            simulations = st.slider("No-skill resamples per window", 50, 400, 200, step=50, key="roll_sims",
                                    persist_state="session",
                                    help=tip("sr0_simulated", "Used when SR₀ comes from resamples. Fewer is faster "
                                                              "and noisier."))
    submitted = st.form_submit_button("Compute through time", type="primary", icon=":material/play_arrow:")

end_date = end or utc_today()
monthly = RollingSettings(years=float(years), step=float(step)).monthly_labels
try:
    bounds = window_bounds(end_date, float(years), float(step), float(depth))
    st.caption(f"{len(bounds)} windows of {years_text(years)}, {years_text(step)} apart, from "
               f"{window_label(*bounds[0], monthly)} to {window_label(*bounds[-1], monthly)}. Each takes about a second.")
except EfrontierError as exc:
    bounds = []
    st.warning(str(exc), icon=":material/warning:")
returns_each = round(PER_YEAR[frequency] * float(years))
if bounds and returns_each < MIN_RETURNS:
    st.warning(f"{years_text(years).capitalize()} windows hold about {returns_each} {frequency} returns each, and an "
               f"estimate needs {MIN_RETURNS}: choose daily returns (or a longer window).", icon=":material/warning:")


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
        st.warning("Choose at least two assets.", icon=":material/warning:")
    else:
        bar = st.progress(0.0, text="Fetching prices...")

        def _progress(i: int, n: int, label: str) -> None:
            bar.progress(min(i / max(n, 1), 1.0), text=f"Window {i + 1} of {n}: {label}" if i < n else "Drawing...")

        try:
            st.session_state["rolling_result"] = rolling_dsr(
                parse_config(_config()), workspace=ws, end=end_date, progress=_progress,
                settings=RollingSettings(years=float(years), step=float(step), depth=float(depth), rf=rf_mode))
            st.session_state.pop("rolling_pick", None)
        except EfrontierError as exc:
            st.error(str(exc), icon=":material/error:")
        finally:
            bar.empty()

def _show(result: RollingResult) -> None:
    """Metrics, the atlas, the chosen window's details, every window as a table, downloads and a reading guide.

    A function, so that an early return leaves the rest of the app (its footer) to run: st.stop() would not.
    """
    if set(result.assets) != set(selected) or result.base_currency != base_ccy:
        st.info(f"These results are for the assets and base currency computed last ({result.base_currency}). "
                "Compute again to include your changes.",
                icon=":material/history:")
    for note in result.warnings:
        st.warning(note, icon=":material/warning:")

    done = result.computed
    labels = [w.label for w in result.windows]
    leads = result.leads()
    top = max(leads, key=leads.get)
    turns = [t for t in result.turnover() if t is not None]
    passed = sum(1 for w in done if w.passes)
    with st.container(horizontal=True):
        st.metric("Windows computed", f"{len(done)} of {len(result.windows)}", border=True, help=tip("windows_computed"))
        st.metric(f"Mix passes at {result.confidence:.0%} confidence", f"{passed} of {len(done)}", border=True,
                  help=tip("mix_passes"))
        st.metric("Change between windows", f"{np.mean(turns):.0%}" if turns else "n/a", border=True,
                  help=tip("change_between"))
        st.metric("Largest holding most often", f"{top} · {leads[top]} windows" if done else "n/a", border=True,
                  help=tip("largest_holding"))

    if not done:
        st.error("No window could be computed. " + "; ".join(sorted({w.error or "" for w in result.windows} - {""})),
                 icon=":material/error:")
        return

    chart = st.container()
    if st.session_state.get("rolling_pick") not in labels:
        st.session_state["rolling_pick"] = done[-1].label
    pick = st.select_slider("Window to inspect", labels, key="rolling_pick",
                            help=tip("window_to_inspect", "Highlights the window on the chart and shows its details "
                                                          "below. Play on the chart walks through every window."))
    idx = labels.index(pick)
    with chart:
        st.plotly_chart(atlas_plotly(result, dark=dark_mode(), highlight=idx), theme=None, config=ATLAS_CONFIG,
                        alt="Rolling maximum-DSR weights, DSR, changes, risk-free rate, coverage and path of the mix")

    w = result.windows[idx]
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader(f"Window {w.label}", help=tip("window"))
        st.caption(f"{w.start.isoformat()} to {w.end.isoformat()}")
        if w.ok:
            rows = [{"asset": k, "name": result.names.get(k, k), "weight": w.weights.get(k, 0.0)}
                    for k in result.assets if k in w.assets]
            rows.sort(key=lambda r: -abs(r["weight"]))
            st.dataframe(pd.DataFrame(rows), hide_index=True, column_config={
                "asset": st.column_config.Column("Asset", help=tip("asset")),
                "name": st.column_config.Column("Name", help=tip("name")),
                "weight": st.column_config.ProgressColumn("Weight", format="percent", min_value=0.0,
                                                          max_value=max(1.0, max(r["weight"] for r in rows)),
                                                          help=tip("weight")),
            }, alt=f"Maximum-DSR weights in {w.label}")
        else:
            st.warning(f"Not computed: {w.error}", icon=":material/warning:")
        for k, why in w.missing.items():
            st.caption(f"{k} is not listed in this window: {why}.")
    with right:
        if w.ok:
            verdict = "passes" if w.passes else "does not pass"
            st.metric("Deflated Sharpe ratio", probability(w.dsr), f"{verdict} at {result.confidence:.0%}",
                      delta_color="normal" if w.passes else "off", delta_arrow="off", border=True, help=tip("dsr"))
            a, b = st.columns(2)
            a.metric("Realised Sharpe", "n/a" if w.sharpe is None else f"{w.sharpe:.2f}",
                     help=tip("realised_sharpe", "Annualised, of the maximum-DSR mix over this window"))
            b.metric("Luck alone (SR₀)", "n/a" if w.sr0 is None else f"{w.sr0:.2f}", help=tip("sr0"))
            a.metric("Return", f"{w.expected_return:.1%}", help=tip("expected_return"))
            b.metric("Volatility", f"{w.volatility:.1%}", help=tip("volatility"))
            a.metric("Risk-free rate", f"{w.rf:.2%}", help=tip("risk_free_rate"))
            b.metric("Returns used", f"{w.observations:,}", help=tip("returns_used"))
            for note in w.notes:
                st.caption(note)

    with st.expander("Every window as a table", icon=":material/table:"):
        frame = result.frame()
        pct_cols = {k: st.column_config.NumberColumn(k, format="percent", help=explain_asset(k)) for k in result.assets}
        st.dataframe(frame, hide_index=True, column_config={
            "window": st.column_config.TextColumn("Window", pinned=True, help=tip("window")),
            "start": None, "end": None, **pct_cols,
            "dsr": st.column_config.NumberColumn("DSR", format="percent", help=tip("dsr")),
            "passes": st.column_config.Column("Passes", help=tip("passes")),
            "sharpe": st.column_config.NumberColumn("Sharpe", format="%.2f", help=tip("sharpe_ratio")),
            "sr0": st.column_config.NumberColumn("Luck alone", format="%.2f", help=tip("sr0")),
            "risk_free_rate": st.column_config.NumberColumn("Risk-free", format="percent", help=tip("risk_free_rate")),
            "expected_return": st.column_config.NumberColumn("Return", format="percent", help=tip("expected_return")),
            "volatility": st.column_config.NumberColumn("Volatility", format="percent", help=tip("volatility")),
            "change": st.column_config.NumberColumn("Change", format="percent", help=tip("change_between")),
            "observations": st.column_config.Column("Returns", help=tip("returns_used")),
            "not_listed": st.column_config.Column("Not listed", help=tip("not_listed")),
            "error": st.column_config.Column("Not computed", help=tip("not_computed")),
        }, alt="Every window's maximum-DSR weights and statistics")

    tag = f"v{__version__}"
    base = f"efrontier_{utc_today().isoformat()}_dsr_through_time"
    with st.container(horizontal=True):
        st.download_button("Interactive page (HTML)", data=lambda: atlas_html(result), file_name=f"{base}_{tag}.html",
                           mime="text/html", on_click="ignore", icon=":material/description:", key="roll_dl_html",
                           type="primary")
        st.download_button("Table (CSV)", data=lambda: result.frame().to_csv(index=False), file_name=f"{base}_{tag}.csv",
                           mime="text/csv", on_click="ignore", icon=":material/table:", key="roll_dl_csv")
        st.download_button("Everything (JSON)", data=lambda: json.dumps(result.to_dict(), indent=2),
                           file_name=f"{base}_{tag}.json", mime="application/json", on_click="ignore",
                           icon=":material/data_object:", key="roll_dl_json")

    with st.expander("How to read the chart", icon=":material/help:"):
        st.markdown(f"""
    - **River**: each column is one window's maximum-DSR mix. A ribbon joins an asset's block in one window to its block
      in the next, so a widening ribbon is an asset the search wanted more of. Hatched columns could not be computed.
    - **Curves**: each asset's weight in every window, one line per asset from zero, so you can follow one asset on its
      own. A gap means the asset had no prices in that window.
    - **Deflated Sharpe ratio**: a filled head passes the {result.confidence:.0%} line and a hollow one does not. The head
      wears the colour of that window's largest holding.
    - **Change**: what was bought (above zero) and sold (below) to move from the previous window's mix.
    - **Risk-free rate** (when it varies) and **price history**: hollow dots mark assets not listed yet.
    - **Right**: with three long-only assets, the mix's path through the weight triangle, thicker and darker for recent
      windows and larger for a higher DSR; otherwise each mix's return and volatility. Below, each asset's weight in every
      window (ticks), its middle half (band) and its average (dot).
    - **Play** walks through the windows; hover over any mark for its numbers.

    Each window's mix is the best in hindsight over that window, not a forecast. The DSR deflates for the search inside a
    window, not for looking at {len(result.windows)} windows: with that many looks, a few windows can pass by chance.
    """)


result: RollingResult | None = st.session_state.get("rolling_result")
if result is not None:
    _show(result)
elif not submitted:
    st.info("Choose assets and press Compute through time. The first run fetches up to 25 years of prices.",
            icon=":material/info:")
