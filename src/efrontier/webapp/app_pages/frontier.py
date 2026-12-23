"""Frontier page: choose assets and settings, compute the frontier and explore the results."""

from __future__ import annotations

import math

import pandas as pd
import streamlit as st

from efrontier.assets import CATEGORIES, CATEGORY_LABELS
from efrontier.errors import EfrontierError
from efrontier.glossary import tip
from efrontier.i18n import shown, tr
from efrontier.optimize.portfolios import LABELS as REFERENCE_LABELS
from efrontier.optimize.portfolios import REFERENCE
from efrontier.plotting import assets_title
from efrontier.webapp import components
from efrontier.webapp.learn import explain_asset
from efrontier.webapp.methods_ui import glance
from efrontier.webapp.state import DEFAULT_ASSETS, compute, currency_picker, follow_currency, page_path, take_queued_assets, workspace
from efrontier.webapp.display import edit_table, show_table

FREQUENCIES = {
    "weekly": tr("Weekly"),
    "daily": tr("Daily"),
    "monthly": tr("Monthly"),
    "quarterly": tr("Quarterly"),
    "auto": tr("Auto (coarsest among the assets)"),
}
MEANS = {"historical": tr("Historical mean"), "ewma": tr("Exponentially weighted (EWMA)")}
COVARIANCES = {"ledoit_wolf": tr("Ledoit-Wolf shrinkage"), "sample": tr("Sample"),
               "ewma": tr("Exponentially weighted (EWMA)")}
DSR_SEARCH = {"all": tr("Every mix within your limits"), "frontier": tr("Frontier points only")}
SR0_FROM = {
    "simulated": tr("Your search on no-skill resamples"),
    "assets": tr("N = number of assets"),
    "effective_assets": tr("N = effective number of assets"),
}

ws = workspace()
st.title(tr("Efficient frontier"), help=tip("efficient_frontier"))
st.caption(tr("The best expected return for each level of risk, from the assets you choose. Prices come from public "
              "market data or from data you add yourself. Rest the pointer on any phrase to learn what it means."))

# ---- assets, in category order (yours first within each category)
entries = ws.registry.entries()
mine_keys = {e.key for e in entries if not e.shared}
by_key = {e.key: e for e in entries if e.shared and e.key not in mine_keys}
by_key.update({e.key: e for e in entries if not e.shared})
names = {k: shown(e.name) for k, e in by_key.items()}
rank = {c: i for i, c in enumerate(CATEGORIES)}
ordered = sorted(by_key.values(),
                 key=lambda e: (rank.get(e.category or "other", len(rank)), e.key not in mine_keys, e.key.lower()))
all_options = [e.key for e in ordered]
if "assets" not in st.session_state:
    st.session_state["assets"] = [k for k in DEFAULT_ASSETS if k in all_options]
queued = [k for k in take_queued_assets() if k in all_options]
current = [k for k in st.session_state["assets"] if k in all_options]
st.session_state["assets"] = list(dict.fromkeys([*current, *queued]))

present = [c for c in CATEGORIES if any(e.category == c for e in ordered)]
chosen = st.pills(tr("Categories"), present, selection_mode="multi", format_func=lambda c: tr(CATEGORY_LABELS[c]),
                  key="asset_categories",
                  help=tip("category", tr("List only these categories below. Assets you already chose stay chosen."))) or []
options = [k for k in all_options if not chosen or by_key[k].category in chosen or k in st.session_state["assets"]]

with st.container(horizontal=True, vertical_alignment="bottom"):
    selected = st.multiselect(
        tr("Assets"), options, key="assets", persist_state="session", placeholder=tr("Choose two or more assets"),
        format_func=lambda k: f"{k} · {names.get(k, k)}",
        help=tip("asset", tr("Built-in assets, the shared catalogue and the ones you added, in category order. Type "
                             "to search.")),
    )
    st.page_link(page_path("add_assets"), label=tr("Add an asset"), icon=":material/add:")
with st.expander(tr("Assets by category"), icon=":material/category:"):
    listed = [e for e in ordered if not chosen or e.category in chosen]
    show_table(pd.DataFrame([{
        "category": e.category_label, "asset": e.key, "name": e.name, "type": e.instrument_type,
        "currency": e.currency or "", "source": e.source_ref, "yours": e.key in mine_keys,
    } for e in listed]), column_config={
        "category": st.column_config.Column(tr("Category"), help=tip("category")),
        "asset": st.column_config.TextColumn(tr("Asset"), pinned=True, help=tip("asset")),
        "name": st.column_config.Column(tr("Name"), help=tip("name")),
        "type": st.column_config.Column(tr("Type"), help=tip("type")),
        "currency": st.column_config.Column(tr("Priced in"), help=tip("priced_in")),
        "source": st.column_config.Column(tr("Source"), help=tip("source")),
        "yours": st.column_config.CheckboxColumn(tr("Added by you"), help=tip("added_by_you")),
    }, alt=tr("Assets by category"))

# ---- per-asset settings, kept between runs
saved_assets: dict = st.session_state.setdefault("_per_asset", {})
saved_groups: list = st.session_state.setdefault("_groups", [])
saved_customs: list = st.session_state.setdefault("_customs", [])
# Editors start from the saved values; a new version after each run keeps edits from being applied twice.
ver = st.session_state.setdefault("_editors_v", 0)


def _per_asset_frame(keys: list[str]) -> pd.DataFrame:
    rows = []
    for k in keys:
        s = saved_assets.get(k, {})
        rows.append({"asset": k, "name": names.get(k, k), "min_pct": s.get("min_pct"), "max_pct": s.get("max_pct"),
                     "view_pct": s.get("view_pct")})
    return pd.DataFrame(rows, columns=["asset", "name", "min_pct", "max_pct", "view_pct"]).astype(
        {"min_pct": "float64", "max_pct": "float64", "view_pct": "float64"})


def _customs_frame(keys: list[str]) -> pd.DataFrame:
    rows = [{"name": c["name"], **{k: c["weights"].get(k) for k in keys}} for c in saved_customs]
    frame = pd.DataFrame(rows, columns=["name", *keys])
    return frame.astype({k: "float64" for k in keys})


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


base_ccy = currency_picker()
follow_currency("set_rf")

with st.form("frontier_settings"):
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = st.slider(tr("History (years)"), 1, 25, 5, key="set_years", persist_state="session",
                          help=tip("history_years"))
        frequency = st.selectbox(tr("Return frequency"), list(FREQUENCIES), format_func=FREQUENCIES.get, key="set_freq",
                                 persist_state="session",
                                 help=tip("return_frequency", tr("Weekly is a good default. Use monthly or auto when "
                                                                 "your own data is monthly.")))
    with c2:
        rf_pct = st.number_input(tr("Risk-free rate (% a year)"), value=4.0, step=0.25, format="%.2f", key="set_rf",
                                 persist_state="session", help=tip("risk_free_rate", tr("For the Sharpe ratio, the "
                                                                                        "maximum-Sharpe portfolio "
                                                                                        "and the capital market line")))
        mean = st.selectbox(tr("Expected returns"), list(MEANS), format_func=MEANS.get, key="set_mean",
                            persist_state="session", help=tip("expected_returns_setting"))
        covariance = st.selectbox(tr("Covariance"), list(COVARIANCES), format_func=COVARIANCES.get, key="set_cov",
                                  persist_state="session",
                                  help=tip("covariance", tr("Ledoit-Wolf shrinkage gives steadier weights than the "
                                                            "sample estimate")))
    with c3:
        long_only = st.toggle(tr("Long-only (no short selling)"), True, key="set_long", persist_state="session",
                              help=tip("long_only"))
        max_w = st.slider(tr("Maximum weight per asset (%)"), 5, 100, 100, step=5, key="set_maxw", persist_state="session",
                          help=tip("max_weight"))
        compare = st.checkbox(tr("Also draw the frontier with short selling allowed"), key="set_compare",
                              persist_state="session", help=tip("unconstrained"))

    with st.expander(tr("More settings"), icon=":material/tune:"):
        st.markdown(tr("**Per asset**: weight limits and your own expected returns (leave blank to use the estimate)."),
                    help=tip("per_asset"))
        per_asset = edit_table(
            _per_asset_frame(selected), hide_index=True, key=f"per_asset_{ver}_{'|'.join(selected)}",
            column_config={
                "asset": st.column_config.TextColumn(tr("Asset"), disabled=True, help=tip("asset")),
                "name": st.column_config.TextColumn(tr("Name"), disabled=True, help=tip("name")),
                "min_pct": st.column_config.NumberColumn(tr("Min weight %"), step=1.0, format="%.1f", help=tip("min_weight")),
                "max_pct": st.column_config.NumberColumn(tr("Max weight %"), step=1.0, format="%.1f", help=tip("max_weight")),
                "view_pct": st.column_config.NumberColumn(tr("Expected return % a year (your view)"), step=0.5,
                                                          format="%.2f", help=tip("own_view")),
            }, alt=tr("Per-asset weight limits and expected-return views"),
        )
        st.markdown(tr("**Group limits**: total weight of several assets, such as crypto at most 10%."),
                    help=tip("group_limits"))
        groups = edit_table(
            pd.DataFrame(saved_groups, columns=["name", "assets", "min_pct", "max_pct"]).astype(
                {"name": "string", "assets": "string", "min_pct": "float64", "max_pct": "float64"}),
            num_rows="dynamic", hide_index=True, key=f"groups_editor_{ver}",
            column_config={
                "name": st.column_config.TextColumn(tr("Group"), required=True, help=tip("group_limits")),
                "assets": st.column_config.TextColumn(tr("Assets (comma-separated keys)"), required=True,
                                                      help=tip("group_limits")),
                "min_pct": st.column_config.NumberColumn(tr("Min %"), format="%.1f", help=tip("group_limits")),
                "max_pct": st.column_config.NumberColumn(tr("Max %"), format="%.1f", help=tip("group_limits")),
            }, alt=tr("Group weight limits"),
        )
        st.markdown(tr("**Your portfolios**: allocations to compare with the frontier (weights in %, rescaled to "
                       "100%)."),
                    help=tip("your_portfolios"))
        customs = edit_table(
            _customs_frame(selected), num_rows="dynamic", hide_index=True, key=f"customs_{ver}_{'|'.join(selected)}",
            column_config={"name": st.column_config.TextColumn(tr("Name"), required=True, help=tip("name")),
                           **{k: st.column_config.NumberColumn(k, format="%.1f", help=explain_asset(k)) for k in selected}},
            alt=tr("Your own portfolios"),
        )
        d1, d2, d3 = st.columns(3, gap="large")
        with d1:
            references = st.multiselect(tr("Reference portfolios"), list(REFERENCE), default=list(REFERENCE),
                                        format_func=lambda k: tr(REFERENCE_LABELS[k]), key="set_refs",
                                        persist_state="session",
                                        help=tip("reference_portfolios"))
            start = st.date_input(tr("Start date (optional)"), value=None, key="set_start", persist_state="session",
                                  help=tip("start_date", tr("Overrides the history slider")))
            end = st.date_input(tr("End date (optional)"), value=None, key="set_end", persist_state="session",
                                help=tip("end_date", tr("Default: today")))
        with d2:
            points = st.slider(tr("Frontier points"), 20, 300, 100, step=10, key="set_points", persist_state="session",
                               help=tip("frontier_points"))
            cloud = st.slider(tr("Random portfolios in the background"), 0, 20000, 4000, step=500, key="set_cloud",
                              persist_state="session", help=tip("random_portfolios"))
            halflife = st.number_input(tr("EWMA half-life (periods, 0 for the default)"), min_value=0.0, value=0.0,
                                       step=1.0, key="set_halflife", persist_state="session", help=tip("halflife"))
        with d3:
            sharpe_cloud = st.toggle(tr("Colour the random portfolios by Sharpe ratio"), False, key="set_sharpe_cloud",
                                     persist_state="session", help=tip("sharpe_cloud"))
            log_growth = st.toggle(tr("Growth charts on a log scale"), True, key="set_log", persist_state="session",
                                   help=tip("log_scale"))
            show_cml = st.toggle(tr("Capital market line"), True, key="set_cml", persist_state="session", help=tip("cml"))
        st.markdown(tr("**Deflated Sharpe ratio**: the portfolio most likely to beat luck, after allowing for how "
                       "many independent tries were made and for skewness and fat tails."), help=tip("dsr"))
        e1, e2, e3 = st.columns(3, gap="large")
        with e1:
            dsr_on = st.toggle(tr("Find the highest-DSR portfolio"), True, key="set_dsr", persist_state="session",
                               help=tip("dsr_switch"))
            dsr_search = st.radio(tr("Search among"), list(DSR_SEARCH), format_func=DSR_SEARCH.get, key="set_dsr_search",
                                  persist_state="session", help=tip("search_among"))
        with e2:
            sr0_from = st.radio(
                tr("SR₀ (the best Sharpe ratio expected without skill) from"), list(SR0_FROM), format_func=SR0_FROM.get,
                key="set_dsr_sr0", persist_state="session",
                help=tip("sr0", tr("Resamples: your own search, rerun on 200 resamples of the returns with every "
                                   "mean removed, so it follows your limits and the number of assets. The other two "
                                   "use the paper's formula with that N.")))
            dsr_trials = st.number_input(
                tr("Your own N (0 = use the choice above)"), min_value=0.0, value=0.0, step=1.0, format="%.1f",
                key="set_dsr_trials", persist_state="session",
                help=tip("trials_n", tr("To deflate for everything you tried, count each set of assets, history "
                                        "window and estimator.")))
        with e3:
            dsr_conf = st.slider(tr("Confidence (%)"), 80, 99, 95, key="set_dsr_conf", persist_state="session",
                                 help=tip("confidence"))
            dsr_var = st.number_input(
                tr("Variance of trial Sharpe ratios, with an N (0 = 1/(T-1))"), min_value=0.0, value=0.0, step=0.05,
                format="%.3f", key="set_dsr_var", persist_state="session",
                help=tip("trials_variance", tr("Used when SR₀ comes from an N: the variance of the annualised Sharpe "
                                               "ratios across your trials, as in the paper (0.5 in its example). 0 "
                                               "uses 1/(T-1) per period, the variance of a Sharpe ratio estimate "
                                               "without skill.")))
        st.markdown(tr("**Wasserstein DRO**: the portfolio with the best worst case over every return distribution "
                       "close to the history (minimax), and the robust mean-variance frontier."), help=tip("dro"))
        f1, f2, f3 = st.columns(3, gap="large")
        with f1:
            dro_on = st.toggle(tr("Find the Wasserstein DRO portfolio"), True, key="set_dro", persist_state="session",
                               help=tip("dro_switch"))
            robust_on = st.toggle(tr("Robust mean-variance frontier"), True, key="set_dro_robust", persist_state="session",
                                  help=tip("robust_frontier"))
        with f2:
            dro_radius = st.number_input(
                tr("Your own radius (0 = cross-validation)"), min_value=0.0, max_value=10.0, value=0.0, step=0.01,
                format="%.3f", key="set_dro_radius", persist_state="session",
                help=tip("radius", tr("In median asset volatilities a period, so the same value fits daily, weekly "
                                      "and monthly data: 0.1 lets the historical returns move by a tenth of a "
                                      "typical asset's volatility on average. 0 chooses the radius by blocked "
                                      "cross-validation.")))
            dro_folds = st.slider(tr("Cross-validation folds"), 2, 10, 5, key="set_dro_folds", persist_state="session",
                                  help=tip("cross_validation", tr("Blocks of consecutive returns; each block needs "
                                                                  "at least 20 returns")))
        with f3:
            dro_rho = st.number_input(tr("Weight of the CVaR"), min_value=0.0, max_value=100.0, value=1.0, step=0.5,
                                      key="set_dro_rho", persist_state="session", help=tip("cvar_weight"))
            dro_level = st.slider(tr("CVaR level (%)"), 80, 99, 95, key="set_dro_level", persist_state="session",
                                  help=tip("cvar_level", tr("95 averages the losses of the worst 5% of periods")))

    submitted = st.form_submit_button(tr("Compute frontier"), type="primary", icon=":material/play_arrow:")


def _build_config() -> dict:
    lo_default = 0.0 if long_only else (-max_w / 100 if max_w < 100 else None)
    hi_default = max_w / 100 if max_w < 100 else (1.0 if long_only else None)
    bounds: dict = {}
    views: dict = {}
    for row in per_asset.to_dict("records"):
        k = row["asset"]
        saved_assets[k] = {c: (None if _blank(row[c]) else float(row[c])) for c in ("min_pct", "max_pct", "view_pct")}
        lo, hi = saved_assets[k]["min_pct"], saved_assets[k]["max_pct"]
        if lo is not None or hi is not None:
            bounds[k] = [lo / 100 if lo is not None else lo_default, hi / 100 if hi is not None else hi_default]
        if saved_assets[k]["view_pct"] is not None:
            views[k] = saved_assets[k]["view_pct"] / 100
    group_rows = []
    for row in groups.to_dict("records"):
        if _blank(row.get("name")) or _blank(row.get("assets")) or not str(row["assets"]).strip():
            continue
        members = [m.strip() for m in str(row["assets"]).split(",") if m.strip()]
        g = {"name": str(row["name"]).strip(), "assets": members}
        if not _blank(row.get("min_pct")):
            g["min"] = float(row["min_pct"]) / 100
        if not _blank(row.get("max_pct")):
            g["max"] = float(row["max_pct"]) / 100
        group_rows.append(g)
    saved_groups[:] = [{"name": g["name"], "assets": ", ".join(g["assets"]),
                        "min_pct": None if "min" not in g else g["min"] * 100,
                        "max_pct": None if "max" not in g else g["max"] * 100} for g in group_rows]
    custom: dict = {}
    saved_customs[:] = []
    for row in customs.to_dict("records"):
        label = "" if _blank(row.get("name")) else str(row["name"]).strip()
        if not label:
            continue
        weights = {k: float(row[k]) / 100 for k in selected if not _blank(row.get(k))}
        if not weights:
            continue
        custom[label] = weights
        saved_customs.append({"name": label, "weights": {k: v * 100 for k, v in weights.items()}})
    period: dict = {"lookback_years": float(years)}
    if start is not None:
        period = {"start": start.isoformat()}
    if end is not None:
        period["end"] = end.isoformat()
    raw: dict = {
        "name": "frontier",
        "assets": list(selected),
        "risk_free_rate": rf_pct / 100,
        "period": period,
        "estimation": {"frequency": frequency, "mean": mean, "covariance": covariance,
                       "halflife": halflife or None, "expected_returns": views},
        "constraints": {"short_selling": not long_only, "bounds": bounds, "groups": group_rows},
        "frontier": {"points": points, "compare_unconstrained": compare},
        "plot": {"random_portfolios": cloud, "color_cloud_by_sharpe": sharpe_cloud, "log_growth": log_growth,
                 "show_cml": show_cml, "title": str(assets_title(selected)), "png": False, "html": False},
        "analysis": {
            "reference_portfolios": list(references), "custom_portfolios": custom,
            "dsr": {"enabled": dsr_on, "sr0_from": sr0_from, "trials": dsr_trials if dsr_trials >= 1 else None,
                    "trials_variance": dsr_var if dsr_var > 0 else None, "confidence": dsr_conf / 100,
                    "search": dsr_search},
            "dro": {"enabled": dro_on, "radius": dro_radius if dro_radius > 0 else None, "radius_unit": "volatility",
                    "risk_aversion": dro_rho, "cvar_level": dro_level / 100, "folds": dro_folds,
                    "robust_frontier": robust_on},
        },
        "data": {"base_currency": base_ccy},
    }
    if max_w < 100:
        raw["constraints"]["default_bounds"] = [lo_default, hi_default]
    st.session_state["_editors_v"] = ver + 1
    return raw


if submitted:
    if len(selected) < 2:
        st.warning(tr("Choose at least two assets."), icon=":material/warning:")
    else:
        try:
            with st.spinner(tr("Fetching prices and computing the frontier..."), show_time=True):
                st.session_state["frontier_result"] = compute(_build_config())
        except EfrontierError as exc:
            st.error(tr(exc), icon=":material/error:")

result = st.session_state.get("frontier_result")
if result is not None:
    if set(result.inputs.assets) != set(selected) or result.config.data.base_currency != base_ccy:
        st.info(tr("These results are for the assets and base currency computed last ({currency}). Compute again to "
                   "include your changes.", currency=result.config.data.base_currency), icon=":material/history:")
    components.show_results(result, "frontier")
    st.divider()
    glance(result)
elif not submitted:
    st.info(tr("Choose assets and press Compute frontier. The first run fetches prices, which can take a few seconds "
               "per asset."), icon=":material/info:")
