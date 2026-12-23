"""Shared parts of the method pages and of the summary cards on the Frontier page."""

from __future__ import annotations

import json
import math
from typing import Callable

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from efrontier import __version__
from efrontier.assets import CATEGORIES
from efrontier.config import parse_config
from efrontier.data.base import utc_today
from efrontier.errors import EfrontierError
from efrontier.glossary import explain, tip
from efrontier.i18n import N_, day, language, listing, msg, number, sentences, shown, tr
from efrontier.methods import METHODS, ORDER, MethodResult, base_weights, run_all, run_method
from efrontier.methods.common import dsr_text
from efrontier.plotting import SLOTS_DARK, SLOTS_LIGHT
from efrontier.webapp.state import (
    DEFAULT_ASSETS,
    chosen_currency,
    currency_picker,
    dark_mode,
    num,
    page_path,
    workspace,
)
from efrontier.webapp.display import show_chart, show_table

BENCHMARK = {
    "regimes": N_("the base portfolio held throughout"),
    "taxloss": N_("the same contributions without harvesting"),
    "costs": N_("the same rebalancing that ignores costs when choosing"),
    "dfl": N_("least-squares forecasts in the same optimiser"),
    "diversity": N_("the base mix bought once and left to drift"),
    "signatures": N_("the base portfolio rebalanced monthly"),
    "entropy": N_("the same optimiser without the views"),
    "conformal": N_("the same protection sized by normal theory"),
    "shrinkage": N_("the same portfolio on linear shrinkage"),
    "hrp": N_("the constrained minimum-variance portfolio"),
    "causal": N_("the same portfolio on the plain correlation covariance"),
    "goals": N_("the best mix held throughout"),
    "reference": N_("the reference mix itself"),
    "audit": N_("holding every strategy equally"),
}
USES_BASE = {"regimes", "taxloss", "diversity", "signatures", "reference", "audit"}
PERCENT = {"cagr", "volatility", "max_drawdown", "turnover_per_year", "cost_per_year", "after_tax_irr",
           "before_final_tax_irr", "active_return", "tracking_error", "chance", "chance_in_model",
           "median_of_goal", "bad_case_of_goal", "good_case_of_goal"}
MONEY = {"final_after_tax", "final_value", "losses_harvested", "tax_credits"}
NAMES = {
    "cagr": N_("Growth a year"), "volatility": N_("Volatility"), "sharpe": N_("Sharpe"),
    "max_drawdown": N_("Worst drawdown"),
    "turnover_per_year": N_("Turnover a year"), "cost_per_year": N_("Costs a year"), "final_growth": N_("Growth of 1"),
    "years": N_("Years"), "decision_cost": N_("Decision cost"), "after_tax_irr": N_("After-tax return a year"),
    "before_final_tax_irr": N_("Before the final sale"), "final_after_tax": N_("Final value after tax"),
    "final_value": N_("Final value"), "losses_harvested": N_("Losses harvested"), "tax_credits": N_("Tax credits"),
    "drift_per_year": N_("Drift (from rebalancing)"), "generating_function_per_year": N_("Generating function"),
    "relative_log_return_per_year": N_("Log return over the benchmark"), "tax_credit": N_("Tax credit"),
    "chance": N_("Chance of the goal"), "chance_in_model": N_("Chance in the model"),
    "median_of_goal": N_("Median, of the goal"), "bad_case_of_goal": N_("Worst tenth below"),
    "good_case_of_goal": N_("Best tenth above"), "dsr": N_("Deflated for every try"),
    "dsr_one_try": N_("As if tried once"), "sample": N_("Sample"), "nonlinear": N_("Nonlinear (QIS)"),
    "linear": N_("Linear (Ledoit-Wolf)"),
    "active_risk": N_("Active risk used"), "added": N_("Return added a year"),
    "weight": N_("Weight"), "reference": N_("Reference"), "now": N_("Now"), "active": N_("Active"),
}
FORMATS = {"decision_cost": "%.4f"}
CHART = {"displaylogo": False}


def _results() -> dict:
    return st.session_state.setdefault("methods_results", {})


def points(result: MethodResult) -> str:
    """The headline number in its own unit: growth a year, or a chance."""
    value = result.headline.get("value")
    if value is None:
        return tr("n/a")
    if result.headline.get("unit", "points a year") == "points a year":
        return tr("{points} pts a year", points=number(value * 100, "+.2f"))
    return tr("{points} pts", points=number(value * 100, "+.1f"))


def _tag(assets, currency) -> tuple:
    return (*sorted(assets), currency or "")


def remember(key: str, assets, result: MethodResult) -> None:
    _results()[key] = (_tag(assets, result.settings.get("base_currency")), result)


def recall(key: str, assets) -> MethodResult | None:
    stored = _results().get(key)
    return stored[1] if stored and stored[0] == _tag(assets, chosen_currency()) else None


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def colours() -> list[str]:
    return SLOTS_DARK if dark_mode() else SLOTS_LIGHT


# --------------------------------------------------------------------------- inputs


def asset_picker() -> list[str]:
    """The asset choice shared with the Frontier and Through time pages."""
    ws = workspace()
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
        selected = st.multiselect(tr("Assets"), options, key="assets", persist_state="session",
                                  placeholder=tr("Choose two or more assets"),
                                  format_func=lambda k: f"{k} · {shown(by_key[k].name)}",
                                  help=tip("asset", tr("Shared with the Frontier page. The methods use the dates all "
                                                       "of them trade.")))
        st.page_link(page_path("add_assets"), label=tr("Add an asset"), icon=":material/add:")
    return selected


def frontier_run(selected) -> object | None:
    """The last frontier run, when it was computed for these assets in this base currency."""
    fr = st.session_state.get("frontier_result")
    return fr if (fr is not None and set(fr.inputs.assets) == set(selected)
                  and fr.config.data.base_currency == chosen_currency()) else None


def run_config(selected):
    """The frontier run's configuration for these assets, or one built from the Frontier page's settings."""
    fr = frontier_run(selected)
    if fr is not None:
        return fr.config
    long_only = st.session_state.get("set_long", True)
    max_w = st.session_state.get("set_maxw", 100)
    raw = {"assets": list(selected), "risk_free_rate": float(st.session_state.get("set_rf", 4.0)) / 100,
           "constraints": {"short_selling": not long_only},
           "data": {"base_currency": chosen_currency()}}
    if max_w < 100:
        raw["constraints"]["default_bounds"] = [0.0 if long_only else -max_w / 100, max_w / 100]
    return parse_config(raw)


def base_choice(key: str, selected) -> tuple[dict | None, str]:
    fr = frontier_run(selected)
    options = (["frontier", "equal"] if fr is not None else ["equal"])
    labels = {"frontier": tr("Your frontier run's best mix"), "equal": tr("Equal weight")}
    if st.session_state.get(f"{key}_base") not in options:
        st.session_state.pop(f"{key}_base", None)  # the frontier run was for other assets
    pick = st.radio(tr("Base portfolio"), options, format_func=labels.get, key=f"{key}_base", horizontal=True,
                    help=tip("base_portfolio", tr("The frontier run's mix is its maximum-DSR portfolio (maximum "
                                                  "Sharpe or minimum variance when there is none)")))
    if pick == "frontier" and fr is not None:
        return base_weights(fr)
    return None, msg("equal weight")


def years_slider(key: str, default: float, low: int = 3, high: int = 25) -> float:
    return float(st.slider(tr("History (years)"), low, high, int(default), key=f"{key}_years",
                           help=tip("history_years", tr("How far back the prices go; the methods use the dates all "
                                                        "the assets trade"))))


def cost_input(key: str, default: float = 10.0) -> float:
    return float(st.number_input(tr("Trading cost (basis points, one way)"), 0.0, 200.0, default, step=1.0,
                                 key=f"{key}_cost", help=tip("trading_cost", tr("Paid on the weight that changes "
                                                                                "hands at every trade"))))


# --------------------------------------------------------------------------- page


def page(key: str, settings_form: Callable[[], object], extra: Callable[[MethodResult], None] | None = None,
         how_to_read: str = "") -> None:
    m = METHODS[key]
    st.title(tr(m.title), help=tip(key))  # each method's glossary entry has the method's key as its id
    st.caption(sentences(tr(m.blurb), tr("Measured after trading costs against {benchmark}.",
                                         benchmark=msg(BENCHMARK[key]))))
    selected = asset_picker()
    currency_picker()
    with st.form(f"{key}_form"):
        settings = settings_form()
        weights, label = base_choice(key, selected) if key in USES_BASE else (None, "")
        submitted = st.form_submit_button(tr("Compute"), type="primary", icon=":material/play_arrow:")
    if submitted:
        if len(selected) < 2:
            st.warning(tr("Choose at least two assets."), icon=":material/warning:")
        else:
            bar = st.progress(0.0, text=tr("Fetching prices"))
            try:
                with st.spinner(tr("Computing"), show_time=True):
                    result = run_method(key, run_config(selected), workspace(), settings, weights,
                                        progress=lambda text: bar.progress(0.5, text=tr(text)))
                remember(key, selected, result)
                if label:
                    result.settings["base_label"] = label
            except EfrontierError as exc:
                st.error(tr(exc), icon=":material/error:")
            bar.empty()
    result = recall(key, selected)
    if result is None:
        if not submitted:
            st.info(tr("Choose assets and settings, then press Compute. Results from Run all on the Frontier page "
                       "appear here too."), icon=":material/info:")
        return
    show(key, result, extra, how_to_read)


def show(key: str, result: MethodResult, extra=None, how_to_read: str = "") -> None:
    h, g = result.headline, result.gain
    c1, c2, c3 = st.columns(3)
    c1.metric(tr(h.get("label", "")), points(result), help=explain(
        h.get("label", ""), tr("{start} to {end}, in {currency}, after trading costs", start=day(result.start, "%b %Y"),
                               end=day(result.end, "%b %Y"),
                               currency=result.settings.get("base_currency") or msg("the quote currencies"))))
    if result.extras.get("cards"):
        for column, (name, text, note) in zip((c2, c3), result.extras["cards"]):
            column.metric(tr(name), tr(text), help=explain(name, tr(note), f"method_{key}"))
    elif key == "taxloss":
        a, b = result.strategies["With harvesting"], result.strategies["Without harvesting"]
        pre = None if a.get("before_final_tax_irr") is None or b.get("before_final_tax_irr") is None else \
            a["before_final_tax_irr"] - b["before_final_tax_irr"]
        c2.metric(tr("Before the final sale"), tr("n/a") if pre is None else
                  tr("{points} pts a year", points=number(pre * 100, "+.2f")), help=tip("before_final_sale"))
        c3.metric(tr("Losses harvested"), tr(number(a.get("losses_harvested") or 0, ",.0f")),
                  help=tip("losses_harvested", tr("Tax credits {tax_credits}, reinvested as they arose",
                                                  tax_credits=number(a.get('tax_credits') or 0, ",.0f"))))
    else:
        dsr = g.get("dsr")
        c2.metric(tr("More than luck?"), tr("n/a") if dsr is None else
                  tr("DSR {dsr}", dsr=dsr_text(dsr, g.get("confidence", 0.95))),
                  help=tip("more_than_luck", tr("The deflated Sharpe ratio of the daily gain over the benchmark, for "
                                                "{trials} variant(s) tried; it passes at {confidence}",
                                                trials=g.get('trials', 1),
                                                confidence=number(g.get('confidence', 0.95), ".0%"))))
        ir = g.get("information_ratio")
        c3.metric(tr("Information ratio"), num(ir), help=tip("information_ratio"))
    st.caption(tr("{text}. {detail}. Verdict: {verdict}.", text=_cap(tr(h.get("text", ""))),
                  detail=_cap(tr(h.get("detail", ""))), verdict=result.gain_verdict))
    show_chart(growth_figure(result), key=f"{key}_growth", config=CHART)
    stats = pd.DataFrame(result.strategies).T.apply(pd.to_numeric, errors="coerce")
    stats[[c for c in stats.columns if c in MONEY]] = stats[[c for c in stats.columns if c in MONEY]].round(0)
    show_table(stats.rename(index=shown), hide_index=None, column_config={
        c: st.column_config.NumberColumn(tr(NAMES.get(c, c)), format="percent" if c in PERCENT else
                                         "localized" if c in MONEY else FORMATS.get(c, "%.2f"),
                                         help=explain(NAMES.get(c, c), page=f"method_{key}"))
        for c in stats.columns}, alt=tr("{title}: every strategy's statistics", title=msg(result.title)))
    if extra is not None:
        extra(result)
    notes = [tr(note) for note in result.notes if note]
    base = result.settings.get("base_label")
    with st.expander(tr("How to read this, and the evidence"), icon=":material/help:"):
        if how_to_read:
            st.markdown(tr(how_to_read))
        if base:
            st.markdown(tr("Base portfolio: {base}.", base=base))
        st.markdown(tr("Evidence: {links}.", links=listing([f"[{title}]({url})" for title, url in METHODS[key].evidence],
                                                           "; ")))
        st.markdown(sentences(tr("Cash: {source}.", source=result.rf_source), *notes))
    tag = f"efrontier_{utc_today().isoformat()}_{key}_v{__version__}"
    with st.container(horizontal=True):
        st.download_button(tr("Everything (JSON)"), data=lambda: json.dumps(result.to_dict(), indent=2),
                           file_name=f"{tag}.json", mime="application/json", on_click="ignore",
                           icon=":material/data_object:", key=f"{key}_dl_json", type="primary")
        st.download_button(tr("Growth (CSV)"), data=lambda: result.growth.to_csv(), file_name=f"{tag}.csv",
                           mime="text/csv", on_click="ignore", icon=":material/table:", key=f"{key}_dl_csv")


# --------------------------------------------------------------------------- charts


def _layout(fig: go.Figure, title: str, height: int = 380, log: bool = False, percent: bool = False) -> go.Figure:
    fig.update_layout(title=title, height=height, margin=dict(l=10, r=10, t=50, b=10), hovermode="x unified",
                      legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0))
    if log:
        fig.update_yaxes(type="log")
    if percent:
        fig.update_yaxes(tickformat=".2~%")  # 5%, and 0.05% where the numbers are that small
    return fig


def growth_figure(result: MethodResult) -> go.Figure:
    fig = go.Figure()
    cols = colours()
    g = result.growth
    if result.method == "taxloss":  # both grow alike: show harvesting's lead, which is the point
        lead = g["With harvesting"] / g["Without harvesting"] - 1.0
        fig.add_trace(go.Scatter(x=lead.index, y=lead, name=tr("Lead of harvesting"), mode="lines", fill="tozeroy",
                                 line=dict(color=cols[0], width=2),
                                 hovertemplate="%{x|%b %Y}: %{y:+.2%}<extra></extra>"))
        return _layout(fig, tr("Value with harvesting over value without, before the final sale"), percent=True)
    if result.method == "goals":
        for i, name in enumerate(g.columns):
            fig.add_trace(go.Scatter(x=g.index, y=g[name], name=shown(name), mode="lines+markers",
                                     line=dict(color=cols[i % len(cols)], width=2),
                                     hovertemplate=tr("%{y:.0%} of the goal")))
        fig.add_hline(y=1.0, line=dict(color="gray", dash="dot", width=1), annotation_text=tr("goal"))
        return _layout(fig, tr("Median wealth in simulated futures, as a share of the goal"), percent=True)
    for i, name in enumerate(g.columns):
        fig.add_trace(go.Scatter(x=g.index, y=g[name], name=shown(name), mode="lines",
                                 line=dict(color=cols[i % len(cols)], width=2)))
    currency = result.settings.get("base_currency")
    fig = _layout(fig, tr("Growth of 1 {currency}, after costs", currency=currency) if currency else
                  tr("Growth of 1, after costs"), log=True)
    values = g.to_numpy(dtype=float)
    values = values[np.isfinite(values) & (values > 0)]
    if values.size:
        ticks = log_ticks(float(values.min()), float(values.max()))
        fig.update_yaxes(tickvals=ticks, ticktext=[tr(number(v, "g")) for v in ticks])
    return fig


def log_ticks(lo: float, hi: float) -> list[float]:
    """Round values for a log axis from ``lo`` to ``hi``, written in full (20, not the axis's bare 2)."""
    span = hi / lo
    steps = (1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4, 5, 6, 8) if span < 2.5 else (1, 1.5, 2, 3, 4, 5, 7) if span < 10 else (1, 2, 5)
    out = []
    for k in range(math.floor(math.log10(lo)) - 1, math.ceil(math.log10(hi)) + 1):
        out += [round(m * 10.0**k, 10) for m in steps if lo / 1.02 <= m * 10.0**k <= hi * 1.02]
    return out


def bar_figure(frame: pd.DataFrame, x: str, ys: list[str], title: str, percent: bool = False) -> go.Figure:
    fig = go.Figure()
    cols = colours()
    for i, y in enumerate(ys):
        fig.add_trace(go.Bar(x=[shown(v) for v in frame[x].astype(str)], y=frame[y], name=shown(NAMES.get(y, y)),
                             marker_color=cols[i % len(cols)]))
    fig.update_layout(barmode="group")
    return _layout(fig, title, height=320, percent=percent)


def line_figure(frame: pd.DataFrame, x: str, y: str, title: str, percent: bool = False,
                x_title: str = "") -> go.Figure:
    fig = go.Figure(go.Scatter(x=frame[x], y=frame[y], mode="lines+markers", line=dict(color=colours()[0], width=2),
                               marker=dict(size=8), name=shown(NAMES.get(y, y))))
    fig.update_xaxes(title=x_title or None)
    return _layout(fig, title, height=300, percent=percent)


def heat_figure(frame: pd.DataFrame, title: str, x_title: str, y_title: str, hover: str, height: int = 420) -> go.Figure:
    """A heatmap in one hue, light to dark, of ``frame`` (index: y, columns: x)."""
    scale = [[0, "#16324f"], [1, "#9ec9f5"]] if dark_mode() else [[0, "#e3effb"], [1, "#12467f"]]
    fig = go.Figure(go.Heatmap(z=frame.to_numpy(dtype=float), x=list(frame.columns), y=list(frame.index), colorscale=scale,
                               hovertemplate=hover + "<extra></extra>", colorbar=dict(tickformat=".0%")))
    fig.update_xaxes(title=x_title or None)
    fig.update_yaxes(title=y_title or None)
    fig = _layout(fig, title, height=height)
    return fig.update_layout(hovermode="closest")


def weights_view(result: MethodResult, key: str = "weights",
                 caption: str = N_("Weights at the latest month end")) -> None:
    """The latest target weights, one row per asset."""
    weights = result.tables[key]
    st.markdown(f"**{tr(caption)}**", help=explain(caption, page=f"method_{result.method}"))
    show_table(weights, column_config={
        "asset": st.column_config.TextColumn(tr("Asset"), pinned=True, help=tip("asset")),
        "name": st.column_config.Column(tr("Name"), help=tip("name")),
        **{c: st.column_config.NumberColumn(_cap(shown(NAMES.get(c, c))), format="percent",
                                            help=explain(NAMES.get(c, _cap(c)), page=f"method_{result.method}"))
           for c in weights.columns if c not in ("asset", "name")}}, alt=tr(caption))


# --------------------------------------------------------------------------- Frontier page


def glance(result) -> None:
    """The 'Methods at a glance' strip under the frontier results."""
    st.subheader(tr("Methods at a glance"), help=tip("glance"))
    weights, label = base_weights(result)
    assets = list(result.inputs.assets)
    tag = _tag(assets, result.config.data.base_currency)
    st.caption(tr("{n} methods on these assets, each after trading costs against its own benchmark, with the {label} "
                  "as the base mix. The last one audits the others. Each card opens its page, with the settings and "
                  "the charts.", n=len(ORDER), label=label))
    if st.button(tr("Run all {n}", n=len(ORDER)), icon=":material/bolt:", key="methods_run_all", type="primary"):
        bar = st.progress(0.0, text=tr("Fetching prices"))
        total = len(ORDER) + 1
        steps = iter(range(1, total + 1))

        def progress(text: str) -> None:
            bar.progress(min(next(steps, total) / total, 1.0), text=tr(text))

        try:
            with st.spinner(tr("Running every method"), show_time=True):
                summary = run_all(result.config, workspace(), weights, base_label=label, progress=progress)
            st.session_state["methods_summary"] = (tag, summary)
            for k, r in summary.results.items():
                r.settings["base_label"] = label
                remember(k, assets, r)
        except EfrontierError as exc:
            st.error(tr(exc), icon=":material/error:")
        bar.empty()
    stored = st.session_state.get("methods_summary")
    if not stored or stored[0] != tag:
        return
    summary = stored[1]
    for row in (ORDER[i:i + 3] for i in range(0, len(ORDER), 3)):
        for col, k in zip(st.columns(3), row):
            m = METHODS[k]
            with col.container(border=True):
                st.markdown(f"{m.icon} **{tr(m.title)}**")
                r = summary.results.get(k)
                if r is None:
                    st.caption(tr("Not computed: {why}", why=summary.errors.get(k) or msg("no result")))
                else:
                    st.metric(tr(r.headline.get("label", "")), points(r), help=explain(r.headline.get("label", "")))
                    st.caption(tr("{detail}. {verdict}.", detail=_cap(tr(r.headline.get("detail", ""))),
                                  verdict=_cap(tr(r.gain_verdict))))
                st.page_link(page_path(m.page), label=tr("Open"),
                             icon=":material/arrow_back:" if language().rtl else ":material/arrow_forward:")
