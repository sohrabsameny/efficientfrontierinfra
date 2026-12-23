"""Results of a run in the web app: summary, charts, tables, exploration and downloads."""

from __future__ import annotations

import dataclasses
import io
import json
import zipfile
from datetime import date

import pandas as pd
import streamlit as st
import yaml

from efrontier import __version__
from efrontier import catalogue as cat
from efrontier.assets import AssetSpec
from efrontier.errors import EfrontierError
from efrontier.glossary import tip
from efrontier.i18n import N_, Name, msg, number, same_language, sentences, shown, tr
from efrontier.model import Portfolio
from efrontier.optimize import portfolios as ports
from efrontier.pipeline import RunResult, build_custom
from efrontier.plotting import (
    ChartData,
    asset_growth_plotly,
    chart_data,
    composition_plotly,
    correlation_plotly,
    drawdown_plotly,
    dro_cv_plotly,
    dro_path_plotly,
    dro_subtitle,
    dsr_plotly,
    dsr_subtitle,
    frontier_plotly,
    growth_plotly,
    marked_lookup,
    multiple_text,
    risk_plotly,
    robust_plotly,
    weights_plotly,
)
from efrontier.report import build_report, csv_tables, html_page, png_bytes

from .display import edit_table, show_chart, show_table
from .languages import tabs
from .learn import explain_asset
from .state import dark_mode, num, pct, probability

TABS = [N_("Frontier"), N_("Deflated Sharpe"), N_("Wasserstein DRO"), N_("Allocation"), N_("Risk"), N_("Correlation"),
        N_("History"), N_("Portfolios"), N_("Assets"), N_("Explore"), N_("Downloads")]
#: How often returns are measured, said of the returns: Arabic has another form of the word for it.
OFTEN = {"daily": N_("daily@@returns"), "weekly": N_("weekly@@returns"), "monthly": N_("monthly@@returns"),
         "quarterly": N_("quarterly@@returns"), "annual": N_("annual@@returns")}
PLOTLY_CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}
PNG_LABELS = {
    "frontier": N_("Frontier chart"),
    "weights": N_("Allocation chart"),
    "risk": N_("Risk contribution chart"),
    "correlation": N_("Correlation chart"),
    "history": N_("History chart"),
    "dsr": N_("Deflated Sharpe chart"),
    "dro": N_("Wasserstein DRO chart"),
    "robust_frontier": N_("Robust frontier chart"),
}


def _pct_cols(frame: pd.DataFrame, cols) -> pd.DataFrame:
    """Copy with the given decimal columns in percent, for ``PCT`` number columns (two decimals, always)."""
    out = frame.copy()
    for c in cols:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce") * 100.0
    return out


def _pct_column(label: str, help: str | None = None):
    return st.column_config.NumberColumn(label, format="%.2f%%", help=help)


def run_id(result: RunResult) -> str:
    """Identifies one run, so widgets tied to its numbers start fresh for a new run."""
    return f"{result.config.name}-{result.created_at}-{id(result)}"


def show_results(result: RunResult, prefix: str) -> None:
    data = chart_data(result)
    dark = dark_mode()
    _summary(result, data)
    for w in result.warnings:
        st.warning(tr(w), icon=":material/warning:")
    notes = [(k, note) for k, ns in result.data_notes.items() for note in ns]
    if notes:
        with st.expander(tr("Data notes ({n})", n=len(notes)), icon=":material/info:"):
            st.markdown("\n".join(f"- **{k}**: {tr(note)}" for k, note in notes))
    tab = dict(zip(TABS, tabs(TABS, f"{prefix}_tab")))
    with tab["Frontier"]:
        if tab["Frontier"].open:
            _frontier_tab(result, data, prefix, dark)
    with tab["Deflated Sharpe"]:
        if tab["Deflated Sharpe"].open:
            _dsr_tab(result, data, dark)
    with tab["Wasserstein DRO"]:
        if tab["Wasserstein DRO"].open:
            _dro_tab(result, data, dark)
    with tab["Allocation"]:
        if tab["Allocation"].open:
            st.caption(tr("Weights of each frontier portfolio, from the GMV (left) to the highest-return end "
                          "(right). Hover for exact weights."))
            show_chart(weights_plotly(data, height=460, dark=dark), theme=None, config=PLOTLY_CONFIG,
                       alt=tr("Stacked area chart of asset weights along the efficient frontier"))
    with tab["Risk"]:
        if tab["Risk"].open:
            st.caption(tr("Share of each frontier portfolio's variance that comes from each asset. Compare it with "
                          "the weights: an asset can hold a small weight and still carry much of the risk."))
            show_chart(risk_plotly(data, height=460, dark=dark), theme=None, config=PLOTLY_CONFIG,
                       alt=tr("Risk contributions of each asset along the efficient frontier"))
    with tab["Correlation"]:
        if tab["Correlation"].open:
            st.caption(sentences(
                tr("Correlation of returns over the estimation window: red moves together, blue offsets, grey is "
                   "unrelated."),
                tr("Shrinkage pulls the values towards their average.") if _shrunk(result) else ""))
            show_chart(correlation_plotly(data, dark=dark), theme=None, config=PLOTLY_CONFIG,
                       alt=tr("Correlation matrix heatmap"))
    with tab["History"]:
        if tab["History"].open:
            _history_tab(data, dark)
    with tab["Portfolios"]:
        if tab["Portfolios"].open:
            _portfolios_tab(result)
    with tab["Assets"]:
        if tab["Assets"].open:
            _assets_tab(result, data, dark)
    with tab["Explore"]:
        if tab["Explore"].open:
            _explore_tab(result, prefix, dark)
    with tab["Downloads"]:
        if tab["Downloads"].open:
            _downloads_tab(result, prefix)


def _shrunk(result: RunResult) -> bool:
    return result.estimation is not None and result.estimation.diagnostics.get("covariance_method") == "ledoit_wolf"


def _summary(result: RunResult, data: ChartData) -> None:
    f = result.frontier
    st.caption(data.subtitle)
    with st.container(horizontal=True):
        st.metric(tr("GMV volatility"), pct(f.gmv.volatility), border=True,
                  help=tip("gmv_volatility", tr("Minimum-variance portfolio: expected return {expected_return}",
                                                expected_return=pct(f.gmv.expected_return))))
        if f.tangency is not None and f.tangency.sharpe is not None:
            st.metric(tr("Max Sharpe ratio"), num(f.tangency.sharpe), border=True,
                      help=tip("max_sharpe_ratio", tr("Expected return {expected_return}, volatility {volatility}",
                                                      expected_return=pct(f.tangency.expected_return),
                                                      volatility=pct(f.tangency.volatility))))
        if result.dsr is not None:
            st.metric(tr("Max DSR"), probability(result.dsr.stats.dsr), border=True,
                      help=tip("max_dsr", tr("{verdict}. {describe}. Details on the Deflated Sharpe tab.",
                                             verdict=result.dsr.verdict(), describe=result.dsr.benchmark.describe())))
        if result.dro is not None:
            e = result.dro.stats
            st.metric(tr("DRO worst-case return"), pct(e["worst_case_return"]), border=True,
                      help=tip("worst_case_return",
                               tr("Of the Wasserstein DRO portfolio, estimate {expected_return}; {describe}. Details "
                                  "on the Wasserstein DRO tab.",
                                  expected_return=pct(result.dro.portfolio.expected_return),
                                  describe=result.dro.describe())))
        if f.max_return is not None:
            st.metric(tr("Highest return"), pct(f.max_return.expected_return), border=True,
                      help=tip("highest_return", tr("Volatility {volatility}",
                                                    volatility=pct(f.max_return.volatility))))
        if result.estimation is not None:
            d = result.estimation.diagnostics
            st.metric(tr("Returns used"), tr("{n} {frequency}", n=d["observations"],
                                             frequency=tr(OFTEN[d["frequency"]])), border=True,
                      help=tip("returns_used", tr("{start} to {end}", start=d['window']['start'],
                                                  end=d['window']['end'])))
        else:
            st.metric(tr("Assets"), str(result.inputs.n), border=True, help=tip("asset", tr("Direct inputs: no price "
                                                                                            "history")))


# --------------------------------------------------------------------------- frontier and selection


def _selected(state, fig, data: ChartData) -> tuple[str, Portfolio] | None:
    """The portfolio behind the last clicked point, from the chart's selection state."""
    try:
        points = state["selection"]["points"]
    except (KeyError, TypeError):
        return None
    if not points:
        return None
    pt = points[-1]
    meta = fig.layout.meta or {}
    curve = pt.get("curve_number")
    if curve == meta.get("frontier_curve"):
        idx = pt.get("point_index", pt.get("point_number"))
        if idx is None or not (0 <= int(idx) < len(data.frontier.efficient)):
            return None
        p = data.frontier.efficient[int(idx)]
        return tr("Frontier portfolio at {volatility} volatility", volatility=pct(p.volatility)), p
    name = (meta.get("marked") or {}).get(str(curve))
    if name is not None:
        p = marked_lookup(data).get(name)
        if p is not None:
            return shown(name), p
    return None


def _frontier_tab(result: RunResult, data: ChartData, prefix: str, dark: bool) -> None:
    key = f"{prefix}_frontier_chart_{run_id(result)}"
    fig = frontier_plotly(data, height=620, dark=dark, selectable=True)
    show_chart(fig, key=key, on_select="rerun", selection_mode="points", theme=None, config=PLOTLY_CONFIG,
               alt=tr("Efficient frontier chart: expected return against volatility"))
    chosen = _selected(st.session_state.get(key), fig, data)
    if chosen is None:
        st.caption(tr("Click a point on the frontier, or a marked portfolio, to see its weights and risk. "
                      "Double-click the chart to clear the selection."))
        return
    label, portfolio = chosen
    portfolio_card(result, portfolio, label, dark)


def portfolio_card(result: RunResult, portfolio: Portfolio, label: str, dark: bool) -> None:
    a = result.analyse(portfolio, label)
    with st.container(border=True):
        st.markdown(tr("**{label}**", label=Name(label)))
        with st.container(horizontal=True):
            st.metric(tr("Expected return"), pct(a.expected_return), help=tip("expected_return"))
            st.metric(tr("Volatility"), pct(a.volatility), help=tip("volatility"))
            st.metric(tr("Sharpe ratio"), num(a.sharpe), help=tip("sharpe_ratio"))
            st.metric(tr("VaR 95%, 1 year"), pct(a.var_95), help=tip("var", tr("Normal model, as a loss; negative "
                                                                               "means a gain")))
            st.metric(tr("Diversification ratio"), num(a.diversification_ratio), help=tip("diversification_ratio"))
            st.metric(tr("Effective N"), num(a.effective_n), help=tip("effective_n", tr("1 / sum of squared weights")))
            if a.history:
                st.metric(tr("Max drawdown (in-sample)"), pct(a.history.get("max_drawdown")), help=tip("max_drawdown"))
            if a.dsr:
                st.metric(tr("DSR (in-sample)"), probability(a.dsr.get("dsr")),
                          help=tip("dsr", tr("PSR(0), before deflation: {psr_0}",
                                             psr_0=probability(a.dsr.get('psr_0')))))
            if a.dro and result.dro is not None and result.dro.radius > 0:
                st.metric(tr("Worst-case return"), pct(a.dro.get("worst_case_return")),
                          help=tip("worst_case_return",
                                   tr("A year; radius {radius_multiple} median asset volatilities a period. "
                                      "Worst-case volatility {worst_case_volatility}",
                                      radius_multiple=multiple_text(result.dro.radius_multiple),
                                      worst_case_volatility=pct(a.dro.get('worst_case_volatility')))))
        if a.within_constraints is False:
            st.warning(tr("This portfolio breaks the limits of this run."), icon=":material/rule:")
        show_chart(composition_plotly(portfolio, result.inputs, dark=dark), theme=None, config=PLOTLY_CONFIG,
                   alt=tr("Weights and risk contributions of {label}", label=Name(label)))
        rows = pd.DataFrame({
            "asset": list(result.inputs.assets),
            "name": [result.asset_label(k) for k in result.inputs.assets],
            "weight": portfolio.weights,
            "risk_contribution": [a.risk_contributions[k] for k in result.inputs.assets],
        })
        show_table(_pct_cols(rows, ["weight", "risk_contribution"]), column_config={
            "asset": st.column_config.Column(tr("Asset"), help=tip("asset")),
            "name": st.column_config.Column(tr("Name"), help=tip("name")),
            "weight": _pct_column(tr("Weight"), tip("weight")),
            "risk_contribution": _pct_column(tr("Risk contribution"), tip("risk_contribution")),
        }, alt=tr("Weights of {label}", label=Name(label)))


# --------------------------------------------------------------------------- other tabs


def _dsr_tab(result: RunResult, data: ChartData, dark: bool) -> None:
    d = result.dsr
    if d is None:
        st.info(tr("No deflated Sharpe ratio for this run: {why}.", why=result.dsr_note or msg("it is switched off")),
                icon=":material/info:")
        return
    b, s = d.benchmark, d.stats
    st.caption(tr("The deflated Sharpe ratio (DSR) is the probability that a portfolio's true Sharpe ratio beats "
                  "SR₀, the best that the same search would show without skill, allowing for skewness and fat tails "
                  "(Bailey and López de Prado, 2014). It scores the realised returns of the estimation window, so it "
                  "is in-sample. Settings: More settings, Deflated Sharpe ratio."))
    with st.container(horizontal=True):
        st.metric(tr("Max DSR"), probability(s.dsr), border=True, help=tip("max_dsr"))
        st.metric(tr("PSR(0)"), probability(s.psr0), border=True, help=tip("psr0"))
        trials_help = {
            "simulated": tr("Implied by the simulated SR₀"),
            "assets": tr("The number of assets"),
            "effective assets": tr("Effective number of independent assets, from their return correlations"),
        }.get(b.trials_from, tr("Your setting; the effective number of assets is {effective}",
                                effective=number(b.effective_assets, ".1f")))
        st.metric(tr("Implied N") if b.trials_from == "simulated" else tr("Trials N"), tr(number(b.trials, ".1f")),
                  border=True, help=tip("implied_n" if b.trials_from == "simulated" else "trials_n", trials_help))
        sr0_help = tr("From N = {trials} tries", trials=number(b.trials, ".1f"))
        if b.trials_from == "simulated":
            sr0_help = tr("From {n} no-skill resamples of your search, standard error {error}", n=b.simulations,
                          error=num(b.sr0_se_annual))
        st.metric(tr("SR₀ a year"), num(b.sr0_annual), border=True, help=tip("sr0", sr0_help))
        st.metric(tr("Realised Sharpe a year"), num(s.sharpe_annual), border=True,
                  help=tip("realised_sharpe", tr("Skewness {skewness}, kurtosis {kurtosis} (3 for a normal "
                                                 "distribution)", skewness=number(s.skewness, ".2f"),
                                                 kurtosis=number(s.kurtosis, ".1f"))))
    if d.passes:
        st.success(tr("{verdict}.", verdict=d.verdict()), icon=":material/verified:")
    else:
        st.info(tr("{verdict}.", verdict=d.verdict()), icon=":material/query_stats:")
    for note in d.notes:
        st.info(tr(note), icon=":material/info:")
    show_chart(dsr_plotly(data, height=440, dark=dark), theme=None, config=PLOTLY_CONFIG,
               alt=tr("Deflated Sharpe ratio and PSR(0) of each frontier portfolio"))
    st.caption(tr("{subtitle}. Hover the line for each frontier portfolio.", subtitle=dsr_subtitle(data)))
    frame = pd.DataFrame([a.row() for a in result.analytics()])
    frame["years_needed"] = [tr("never") if pd.isna(v) else tr(number(v, ",.1f")) for v in frame["years_needed"]]
    cols = ["portfolio", "realised_sharpe", "skewness", "kurtosis", "psr_0", "dsr", "years_needed"]
    pc = st.column_config.NumberColumn
    show_table(_pct_cols(frame[[c for c in cols if c in frame.columns]], ["psr_0", "dsr"]), column_config={
        "portfolio": st.column_config.TextColumn(tr("Portfolio"), pinned=True, help=tip("portfolio")),
        "realised_sharpe": pc(tr("Realised Sharpe"), format="%.2f", help=tip("realised_sharpe", tr("A year, in-sample"))),
        "skewness": pc(tr("Skewness"), format="%.2f", help=tip("skewness")),
        "kurtosis": pc(tr("Kurtosis"), format="%.1f", help=tip("kurtosis", tr("3 for a normal distribution"))),
        "psr_0": _pct_column(tr("PSR(0)"), tip("psr0")),
        "dsr": _pct_column(tr("DSR"), tip("dsr")),
        "years_needed": st.column_config.TextColumn(
            tr("Years for {confidence}", confidence=number(b.confidence, ".0%")),
            help=tip("years_needed", tr("Never, when the realised Sharpe ratio is not high enough for more data to "
                                        "help"))),
    }, alt=tr("Deflated Sharpe ratio of the key portfolios"))
    portfolio_card(result, d.best, d.best.label or "Max DSR", dark)


def _dro_tab(result: RunResult, data: ChartData, dark: bool) -> None:
    d = result.dro
    if d is None:
        st.info(tr("No Wasserstein DRO for this run: {why}.", why=result.dro_note or msg("it is switched off")),
                icon=":material/info:")
        return
    s, e = d.settings, d.stats
    level = number(s.cvar_level, ".0%")
    st.caption(tr("The Wasserstein DRO (minimax) portfolio has the best worst case of mean loss plus CVaR over every "
                  "return distribution within a Wasserstein distance of the history: the historical returns may move "
                  "by that much on average (Mohajerin Esfahani and Kuhn, 2018). The robust frontier does the same "
                  "for mean and variance (Blanchet, Chen and Zhou, 2022). In-sample, like the history it is built "
                  "on. Settings: More settings, Wasserstein DRO."))
    with st.container(horizontal=True):
        how = msg("{folds}-fold cross-validation", folds=d.cv.folds) if d.cv is not None else msg("your setting")
        st.metric(tr("Radius"), multiple_text(d.radius_multiple), border=True,
                  help=tip("radius", tr("In median asset volatilities a period ({radius} in returns a period), from "
                                        "{how}", radius=number(d.radius, ".3g"), how=how)))
        st.metric(tr("Worst-case return"), pct(e["worst_case_return"]), border=True,
                  help=tip("worst_case_return", tr("A year, of the Wasserstein DRO portfolio; its estimate is "
                                                   "{expected_return}",
                                                   expected_return=pct(d.portfolio.expected_return))))
        st.metric(tr("Worst-case CVaR {level}", level=level), pct(e["worst_case_cvar_period"]), border=True,
                  help=tip("worst_case_cvar", tr("Mean loss in the worst {share} of periods, a period, in the worst "
                                                 "case; {cvar_period} in the history",
                                                 share=number(1 - s.cvar_level, ".0%"),
                                                 cvar_period=pct(e['cvar_period']))))
        st.metric(tr("Expected return"), pct(d.portfolio.expected_return), border=True,
                  help=tip("expected_return", tr("Of the Wasserstein DRO portfolio; volatility {volatility}, Sharpe "
                                                 "ratio {sharpe}", volatility=pct(d.portfolio.volatility),
                                                 sharpe=num(d.portfolio.sharpe))))
    for note in d.notes:
        st.info(tr(note), icon=":material/info:")
    fig = robust_plotly(data, height=480, dark=dark)
    if fig is not None:
        show_chart(fig, theme=None, config=PLOTLY_CONFIG,
                   alt=tr("Robust mean-variance frontier in worst-case terms beside the efficient frontier"))
        st.caption(tr("Dashed: the robust frontier, the worst-case return and volatility of each robust portfolio "
                      "over the ball. Dotted: where the same portfolios sit under the run's estimates. The gap to "
                      "the efficient frontier is the price of robustness at this radius."))
    show_chart(dro_path_plotly(data, height=420, dark=dark), theme=None, config=PLOTLY_CONFIG,
               alt=tr("Weights of the Wasserstein DRO portfolio as the radius grows"))
    st.caption(tr("{subtitle}. At radius 0 the historical mean-CVaR optimum; the weights move towards equal weight "
                  "as the ball widens.", subtitle=dro_subtitle(d)))
    fig = dro_cv_plotly(data, height=380, dark=dark)
    if fig is not None:
        show_chart(fig, theme=None, config=PLOTLY_CONFIG, alt=tr("Cross-validation of the Wasserstein radius"))
        st.caption(sentences(
            tr("Blocked {folds}-fold cross-validation: each fold fits the portfolio on the other blocks of returns "
               "and scores it on its own. Below zero, robustness lowered the out-of-sample cost. The radius in use "
               "is the mean of the folds' best radii.", folds=d.cv.folds),
            tr("The axis stops at 2.5 times the deepest dip; double-click the chart to see all.")
            if fig.layout.yaxis.range else ""))
    frame = pd.DataFrame([a.row() for a in result.analytics()])
    cols = ["portfolio", "expected_return", "worst_case_return", "volatility", "worst_case_volatility", "cvar_period",
            "worst_case_cvar_period", "worst_case_cost_period"]
    show_table(_pct_cols(frame[[c for c in cols if c in frame.columns]], cols[1:]), column_config={
        "portfolio": st.column_config.TextColumn(tr("Portfolio"), pinned=True, help=tip("portfolio")),
        "expected_return": _pct_column(tr("Return"), tip("expected_return", tr("A year, the run's estimate"))),
        "worst_case_return": _pct_column(tr("Worst-case return"), tip("worst_case_return", tr("A year, the worst "
                                                                                              "case over the ball"))),
        "volatility": _pct_column(tr("Volatility"), tip("volatility")),
        "worst_case_volatility": _pct_column(tr("Worst-case volatility"),
                                             tip("worst_case_volatility", tr("A year, over the type-2 ball of the "
                                                                             "same radius"))),
        "cvar_period": _pct_column(tr("CVaR {level}", level=level), tip("cvar", tr("A period, from the returns"))),
        "worst_case_cvar_period": _pct_column(tr("Worst-case CVaR"), tip("worst_case_cvar", tr("A period"))),
        "worst_case_cost_period": _pct_column(
            tr("Worst-case cost"), tip("worst_case_cost", tr("Mean loss + {risk_aversion} x CVaR, a period, in the "
                                                             "worst case: the Wasserstein DRO portfolio has the "
                                                             "lowest within your limits",
                                                             risk_aversion=number(s.risk_aversion, "g")))),
    }, alt=tr("Worst-case figures of the key portfolios"))
    portfolio_card(result, d.portfolio, d.portfolio.label or "Wasserstein DRO", dark)


def _history_tab(data: ChartData, dark: bool) -> None:
    if data.returns is None:
        st.info(tr("No price history: this run used direct inputs."), icon=":material/info:")
        return
    st.caption(tr("Growth of 1 and drawdowns with fixed weights rebalanced every period. In-sample: the weights were "
                  "chosen with this same data, so these paths flatter the optimised portfolios."))
    show_chart(growth_plotly(data, height=440, dark=dark), theme=None, config=PLOTLY_CONFIG,
               alt=tr("Growth of 1 of the key portfolios"))
    show_chart(drawdown_plotly(data, height=300, dark=dark), theme=None, config=PLOTLY_CONFIG,
               alt=tr("Drawdowns of the key portfolios"))


def _portfolios_tab(result: RunResult) -> None:
    rows = [a.row() for a in result.analytics()]
    frame = pd.DataFrame(rows)
    base = ["portfolio", "expected_return", "volatility", "sharpe", "var_95_1y", "es_95_1y", "diversification_ratio",
            "effective_n", "realised_cagr", "max_drawdown", "sortino", "calmar", "dsr", "worst_case_return",
            "within_constraints"]
    cols = [c for c in base if c in frame.columns and not frame[c].isna().all()]
    pc = st.column_config.NumberColumn
    values = _pct_cols(frame[cols], ["expected_return", "volatility", "var_95_1y", "es_95_1y", "realised_cagr",
                                    "max_drawdown", "dsr", "worst_case_return"])
    show_table(values, column_config={
        "portfolio": st.column_config.TextColumn(tr("Portfolio"), pinned=True, help=tip("portfolio")),
        "expected_return": _pct_column(tr("Return"), tip("expected_return")),
        "volatility": _pct_column(tr("Volatility"), tip("volatility")),
        "sharpe": pc(tr("Sharpe"), format="%.2f", help=tip("sharpe_ratio")),
        "var_95_1y": _pct_column(tr("VaR 95%"), tip("var", tr("One year, normal model, as a loss; negative means a "
                                                              "gain"))),
        "es_95_1y": _pct_column(tr("ES 95%"), tip("es")),
        "diversification_ratio": pc(tr("Div. ratio"), format="%.2f",
                                    help=tip("diversification_ratio", tr("Weighted asset volatility / portfolio "
                                                                         "volatility"))),
        "effective_n": pc(tr("Effective N"), format="%.2f", help=tip("effective_n", tr("1 / sum of squared weights"))),
        "realised_cagr": _pct_column(tr("Realised CAGR"), tip("cagr", tr("In-sample"))),
        "max_drawdown": _pct_column(tr("Max drawdown"), tip("max_drawdown", tr("In-sample"))),
        "sortino": pc(tr("Sortino"), format="%.2f", help=tip("sortino", tr("In-sample"))),
        "calmar": pc(tr("Calmar"), format="%.2f", help=tip("calmar", tr("In-sample"))),
        "dsr": _pct_column(tr("DSR"), tip("dsr", tr("In-sample; see the Deflated Sharpe tab"))),
        "worst_case_return": _pct_column(tr("Worst-case return"), tip("worst_case_return", tr("A year; see the "
                                                                                              "Wasserstein DRO tab"))),
        "within_constraints": st.column_config.CheckboxColumn(tr("Within limits"), help=tip("within_limits")),
    }, alt=tr("Key portfolios and their risk measures"))
    with st.expander(tr("Weights and risk contributions"), icon=":material/table:"):
        assets = list(result.inputs.assets)
        weights = frame[["portfolio", *[f"w_{a}" for a in assets]]].rename(columns={f"w_{a}": a for a in assets})
        risk = frame[["portfolio", *[f"rc_{a}" for a in assets]]].rename(columns={f"rc_{a}": a for a in assets})
        weights, risk = _pct_cols(weights, assets), _pct_cols(risk, assets)
        cfg = {"portfolio": st.column_config.TextColumn(tr("Portfolio"), pinned=True, help=tip("portfolio")),
               **{a: _pct_column(a, explain_asset(a)) for a in assets}}
        st.markdown(tr("Weights"), help=tip("weight"))
        show_table(weights, column_config=cfg, alt=tr("Weights of the key portfolios"))
        st.markdown(tr("Risk contributions"), help=tip("risk_contribution"))
        show_table(risk, column_config=cfg, alt=tr("Risk contributions of the key portfolios"))


def _assets_tab(result: RunResult, data: ChartData, dark: bool) -> None:
    stats = result.asset_stats().reset_index()
    stats.insert(1, "name", [result.asset_label(k) for k in stats["asset"]])
    specs = {a.spec.key: a.spec for a in result.assets}
    stats.insert(2, "category", [specs[k].category_label if k in specs else "" for k in stats["asset"]])
    stats.insert(3, "type", [specs[k].instrument_type if k in specs else N_("Direct input") for k in stats["asset"]])
    stats.insert(4, "source", [specs[k].source_ref if k in specs else N_("direct input") for k in stats["asset"]])
    pc = st.column_config.NumberColumn
    stats = _pct_cols(stats, ["expected_return", "volatility", "realised_cagr", "max_drawdown", "var_95_period",
                              "worst_period", "best_period"])
    show_table(stats, column_config={
        "asset": st.column_config.TextColumn(tr("Asset"), pinned=True, help=tip("asset")),
        "name": st.column_config.Column(tr("Name"), help=tip("name")),
        "category": st.column_config.Column(tr("Category"), help=tip("category")),
        "type": st.column_config.Column(tr("Type"), help=tip("type")),
        "source": st.column_config.Column(tr("Source"), help=tip("source")),
        "expected_return": _pct_column(tr("Expected return"), tip("expected_return")),
        "volatility": _pct_column(tr("Volatility"), tip("volatility")),
        "sharpe": pc(tr("Sharpe"), format="%.2f", help=tip("sharpe_ratio")),
        "realised_cagr": _pct_column(tr("Realised CAGR"), tip("cagr", tr("In-sample"))),
        "sortino": pc(tr("Sortino"), format="%.2f", help=tip("sortino")),
        "max_drawdown": _pct_column(tr("Max drawdown"), tip("max_drawdown")),
        "var_95_period": _pct_column(tr("VaR 95% per period"), tip("var_period", tr("Historical, one return period"))),
        "skewness": pc(tr("Skewness"), format="%.2f", help=tip("skewness")),
        "excess_kurtosis": pc(tr("Excess kurtosis"), format="%.2f", help=tip("excess_kurtosis")),
        "worst_period": _pct_column(tr("Worst period"), tip("worst_period")),
        "best_period": _pct_column(tr("Best period"), tip("best_period")),
    }, alt=tr("Per-asset inputs and statistics"))
    fig = asset_growth_plotly(data, dark=dark)
    if fig is not None:
        show_chart(fig, theme=None, config=PLOTLY_CONFIG, alt=tr("Growth of 1 of each asset"))


def _explore_tab(result: RunResult, prefix: str, dark: bool) -> None:
    f, inputs, rf = result.frontier, result.inputs, result.frontier.risk_free_rate
    rid = run_id(result)
    modes = [N_("Target return"), N_("Target volatility"), N_("Risk aversion"), N_("Your own weights")]
    mode = st.segmented_control(tr("Choose a portfolio by"), modes, default=modes[0], key=f"{prefix}_explore_mode",
                                required=True, format_func=tr, help=tip("explore"))
    top = f.max_return or f.efficient[-1]
    chosen: tuple[str, Portfolio] | None = None
    try:
        if mode == "Target return":
            lo, hi = f.gmv.expected_return * 100, top.expected_return * 100
            if hi - lo < 1e-6:
                st.info(tr("The frontier is a single portfolio here."))
                return
            target = st.slider(tr("Target expected return (% a year)"), lo, hi, (lo + hi) / 2, step=(hi - lo) / 200,
                               format="%.2f", key=f"{prefix}_target_ret_{rid}", help=tip("target_return"))
            p = ports.at_return(inputs, f.constraints, target / 100, rf)
            chosen = (tr("Target return {target}", target=number(target / 100, ".2%")), p)
        elif mode == "Target volatility":
            lo, hi = f.gmv.volatility * 100, top.volatility * 100
            if hi - lo < 1e-6:
                st.info(tr("The frontier is a single portfolio here."))
                return
            target = st.slider(tr("Target volatility (% a year)"), lo, hi, (lo + hi) / 2, step=(hi - lo) / 200,
                               format="%.2f", key=f"{prefix}_target_vol_{rid}", help=tip("target_volatility"))
            p = ports.at_volatility(inputs, f.constraints, target / 100, rf)
            chosen = (tr("Target volatility {target}", target=number(target / 100, ".2%")), p)
        elif mode == "Risk aversion":
            ra = st.slider(tr("Risk aversion"), 0.5, 30.0, 4.0, step=0.5, key=f"{prefix}_ra_{rid}",
                           help=tip("risk_aversion", tr("Maximises expected return minus risk aversion times half "
                                                        "the variance. Higher values move towards the GMV.")))
            p = ports.max_utility(inputs, f.constraints, ra, rf)
            chosen = (tr("Risk aversion {value}", value=number(ra, "g")), p)
        else:
            chosen = _own_weights(result, prefix, rid)
    except EfrontierError as exc:
        st.error(tr(exc), icon=":material/error:")
        return
    if chosen is None:
        return
    label, portfolio = chosen
    marked = chart_data(result, dataclasses.replace(portfolio, label=label))
    show_chart(frontier_plotly(marked, height=480, dark=dark), theme=None, config=PLOTLY_CONFIG,
               key=f"{prefix}_explore_chart", alt=tr("Efficient frontier with the chosen portfolio"))
    portfolio_card(result, portfolio, label, dark)


def _own_weights(result: RunResult, prefix: str, rid: str) -> tuple[str, Portfolio] | None:
    assets = list(result.inputs.assets)
    base = pd.DataFrame({"asset": assets, "weight_pct": [round(100 / len(assets), 2)] * len(assets)})
    st.caption(tr("Weights in percent. Shorts are negative numbers."))
    edited = edit_table(base, hide_index=True, key=f"{prefix}_own_{rid}", column_config={
        "asset": st.column_config.TextColumn(tr("Asset"), disabled=True, help=tip("asset")),
        "weight_pct": st.column_config.NumberColumn(tr("Weight %"), step=0.5, format="%.2f", help=tip("weight")),
    }, alt=tr("Weights of your portfolio"))
    normalise = st.toggle(tr("Rescale to 100%"), value=True, key=f"{prefix}_own_norm_{rid}", help=tip("rescale"))
    weights = {a: float(w or 0.0) / 100 for a, w in zip(edited["asset"], edited["weight_pct"])}
    total = sum(weights.values())
    st.caption(tr("Total {total}", total=number(total, ".2%")))
    if abs(total) < 1e-9:
        st.info(tr("Give at least one asset a weight."))
        return None
    return tr("Your portfolio"), build_custom("Your portfolio", weights, result.inputs, None,
                                              result.frontier.risk_free_rate, normalise)


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in files.items():
            z.writestr(name, content)
    return buf.getvalue()


def _downloads_tab(result: RunResult, prefix: str) -> None:
    tag = f"v{__version__}"
    base = f"efrontier_{result.created_at[:10]}"  # date of the run
    st.caption(tr("Files are produced when you click. The HTML report works offline and holds every chart and table."))
    with st.container(horizontal=True):
        st.download_button(tr("Interactive report (HTML)"), data=same_language(lambda: html_page(result, plotlyjs="embed")),
                           file_name=f"{base}_report_{tag}.html", mime="text/html", on_click="ignore",
                           icon=":material/description:", key=f"{prefix}_dl_html", type="primary")
        st.download_button(tr("Tables (CSV, zip)"), data=lambda: _zip(csv_tables(result)),
                           file_name=f"{base}_tables_{tag}.zip", mime="application/zip", on_click="ignore",
                           icon=":material/table:", key=f"{prefix}_dl_csv")
        st.download_button(tr("Report (JSON)"), data=lambda: json.dumps(build_report(result), indent=2, ensure_ascii=False),
                           file_name=f"{base}_report_{tag}.json", mime="application/json", on_click="ignore",
                           icon=":material/data_object:", key=f"{prefix}_dl_json")
        st.download_button(tr("Configuration (YAML)"), data=lambda: _config_yaml(result),
                           file_name=f"{base}_config_{tag}.yaml", mime="application/x-yaml", on_click="ignore",
                           icon=":material/settings:", key=f"{prefix}_dl_yaml")
    st.caption(tr("Run the configuration again with `efrontier run <file>`. Assets from your own data need the same "
                  "registry: export and import a bundle."))
    st.markdown(tr("Static charts (PNG)"), help=tip("charts_png"))
    with st.container(horizontal=True):
        for chart, label in PNG_LABELS.items():
            if ((chart == "history" and result.returns is None) or (chart == "dsr" and result.dsr is None)
                    or (chart == "dro" and result.dro is None)
                    or (chart == "robust_frontier" and (result.dro is None or not result.dro.robust))):
                continue
            st.download_button(tr(label), data=same_language(lambda c=chart: png_bytes(result, c) or b""),
                               file_name=f"{base}_{chart}_{tag}.png", mime="image/png", on_click="ignore",
                               icon=":material/image:", key=f"{prefix}_dl_png_{chart}")


def _config_yaml(result: RunResult) -> str:
    raw = result.config.model_dump(mode="json", exclude_defaults=True)
    raw.setdefault("name", result.config.name)
    plot = raw.get("plot") or {}
    for k in ("png", "html"):  # the app switches file outputs off; a saved config should produce them
        plot.pop(k, None)
    head = f"# efrontier v{__version__} configuration, saved from the web app on {result.created_at}\n"
    return head + yaml.safe_dump(raw, sort_keys=False, allow_unicode=True)


def share_link(spec: AssetSpec, series, shared: list[AssetSpec], today: date | None = None) -> str:
    """Offer "Suggest for the shared catalogue" for one of the visitor's assets.

    Shows the link button when the asset is a public market symbol, not already shared, with
    enough recent prices (``series`` is its loaded price series, or None if loading failed).
    Returns a note to show under the buttons, explaining the link or why there is none.
    """
    today = today or date.today()
    if not cat.shareable(spec):
        return tr("Assets made from your own data stay private; they cannot be shared.")
    twin = cat.in_catalogue(spec, shared)
    if twin is not None:
        return tr("Everyone already has this asset in the shared catalogue, as {key}.", key=twin.key)
    if series is None:
        return tr("The prices could not be loaded, so the asset cannot be suggested for now.")
    s = series.summary()
    last = date.fromisoformat(s["last_date"]) if s.get("last_date") else None
    if s["observations"] < cat.MIN_OBSERVATIONS or last is None or (today - last).days > cat.MAX_AGE_DAYS:
        return tr("To be suggested for the shared catalogue, an asset needs at least {n} prices, the last one less "
                  "than {days} days old.", n=cat.MIN_OBSERVATIONS, days=cat.MAX_AGE_DAYS)
    evidence = {"observations": s["observations"], "first_date": s["first_date"], "last_date": s["last_date"],
                "currency": series.currency, "checked_on": today.isoformat()}
    st.link_button(tr("Suggest for the shared catalogue"), cat.suggestion_url(spec, evidence), icon=":material/public:")
    return tr("Opens a GitHub issue with the details filled in (a free GitHub account is needed). If the maintainer "
              "approves it, every visitor can use this asset. Only its symbol and description are shared, never your "
              "data.")
