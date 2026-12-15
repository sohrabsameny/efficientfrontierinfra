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
from efrontier.dsr import probability
from efrontier.errors import EfrontierError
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

from .state import num, pct

TABS = ["Frontier", "Deflated Sharpe", "Wasserstein DRO", "Allocation", "Risk", "Correlation", "History", "Portfolios",
        "Assets", "Explore", "Downloads"]
PLOTLY_CONFIG = {"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}
PNG_LABELS = {
    "frontier": "Frontier chart",
    "weights": "Allocation chart",
    "risk": "Risk contribution chart",
    "correlation": "Correlation chart",
    "history": "History chart",
    "dsr": "Deflated Sharpe chart",
    "dro": "Wasserstein DRO chart",
    "robust_frontier": "Robust frontier chart",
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


def dark_mode() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:  # noqa: BLE001 - older runtimes or no context
        return False


def run_id(result: RunResult) -> str:
    """Identifies one run, so widgets tied to its numbers start fresh for a new run."""
    return f"{result.config.name}-{result.created_at}-{id(result)}"


def show_results(result: RunResult, prefix: str) -> None:
    data = chart_data(result)
    dark = dark_mode()
    _summary(result, data)
    for w in result.warnings:
        st.warning(w, icon=":material/warning:")
    notes = [(k, n) for k, ns in result.data_notes.items() for n in ns]
    if notes:
        with st.expander(f"Data notes ({len(notes)})", icon=":material/info:"):
            st.markdown("\n".join(f"- **{k}**: {n}" for k, n in notes))
    tabs = st.tabs(TABS, key=f"{prefix}_tab", on_change="rerun")
    tab = dict(zip(TABS, tabs))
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
            st.caption("Weights of each frontier portfolio, from the GMV (left) to the highest-return end (right). "
                       "Hover for exact weights.")
            st.plotly_chart(weights_plotly(data, height=460, dark=dark), theme=None, config=PLOTLY_CONFIG,
                            alt="Stacked area chart of asset weights along the efficient frontier")
    with tab["Risk"]:
        if tab["Risk"].open:
            st.caption("Share of each frontier portfolio's variance that comes from each asset. Compare it with the "
                       "weights: an asset can hold a small weight and still carry much of the risk.")
            st.plotly_chart(risk_plotly(data, height=460, dark=dark), theme=None, config=PLOTLY_CONFIG,
                            alt="Risk contributions of each asset along the efficient frontier")
    with tab["Correlation"]:
        if tab["Correlation"].open:
            st.caption("Correlation of returns over the estimation window: red moves together, blue offsets, grey is "
                       "unrelated." + (" Shrinkage pulls the values towards their average." if _shrunk(result) else ""))
            st.plotly_chart(correlation_plotly(data, dark=dark), theme=None, config=PLOTLY_CONFIG,
                            alt="Correlation matrix heatmap")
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
        st.metric("GMV volatility", pct(f.gmv.volatility), border=True,
                  help=f"Minimum-variance portfolio: expected return {pct(f.gmv.expected_return)}")
        if f.tangency is not None and f.tangency.sharpe is not None:
            st.metric("Max Sharpe ratio", num(f.tangency.sharpe), border=True,
                      help=f"Expected return {pct(f.tangency.expected_return)}, volatility {pct(f.tangency.volatility)}")
        if result.dsr is not None:
            st.metric("Max DSR", probability(result.dsr.stats.dsr), border=True,
                      help=f"{result.dsr.verdict()}. {result.dsr.benchmark.describe()}. Details on the Deflated Sharpe tab.")
        if result.dro is not None:
            e = result.dro.stats
            st.metric("DRO worst-case return", pct(e["worst_case_return"]), border=True,
                      help=f"The Wasserstein DRO portfolio's expected return in the worst case over the ball "
                           f"(estimate {pct(result.dro.portfolio.expected_return)}); {result.dro.describe()}. "
                           "Details on the Wasserstein DRO tab.")
        if f.max_return is not None:
            st.metric("Highest return", pct(f.max_return.expected_return), border=True,
                      help=f"Volatility {pct(f.max_return.volatility)}")
        if result.estimation is not None:
            d = result.estimation.diagnostics
            st.metric("Returns used", f"{d['observations']} {d['frequency']}", border=True,
                      help=f"{d['window']['start']} to {d['window']['end']}")
        else:
            st.metric("Assets", str(result.inputs.n), border=True, help="Direct inputs: no price history")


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
        return f"Frontier portfolio at {pct(p.volatility)} volatility", p
    name = (meta.get("marked") or {}).get(str(curve))
    if name is not None:
        p = marked_lookup(data).get(name)
        if p is not None:
            return name, p
    return None


def _frontier_tab(result: RunResult, data: ChartData, prefix: str, dark: bool) -> None:
    key = f"{prefix}_frontier_chart_{run_id(result)}"
    fig = frontier_plotly(data, height=620, dark=dark, selectable=True)
    st.plotly_chart(fig, key=key, on_select="rerun", selection_mode="points", theme=None, config=PLOTLY_CONFIG,
                    alt="Efficient frontier chart: expected return against volatility")
    chosen = _selected(st.session_state.get(key), fig, data)
    if chosen is None:
        st.caption("Click a point on the frontier, or a marked portfolio, to see its weights and risk. "
                   "Double-click the chart to clear the selection.")
        return
    label, portfolio = chosen
    portfolio_card(result, portfolio, label, dark)


def portfolio_card(result: RunResult, portfolio: Portfolio, label: str, dark: bool) -> None:
    a = result.analyse(portfolio, label)
    with st.container(border=True):
        st.markdown(f"**{label}**")
        with st.container(horizontal=True):
            st.metric("Expected return", pct(a.expected_return))
            st.metric("Volatility", pct(a.volatility))
            st.metric("Sharpe ratio", num(a.sharpe))
            st.metric("VaR 95%, 1 year", pct(a.var_95), help="Normal model, as a loss; negative means a gain")
            st.metric("Diversification ratio", num(a.diversification_ratio))
            st.metric("Effective N", num(a.effective_n), help="1 / sum of squared weights")
            if a.history:
                st.metric("Max drawdown (in-sample)", pct(a.history.get("max_drawdown")))
            if a.dsr:
                st.metric("DSR (in-sample)", probability(a.dsr.get("dsr")),
                          help="Deflated Sharpe ratio: probability that the true Sharpe ratio beats SR₀, the best "
                               "that the search would show without skill. PSR(0), before deflation: "
                               f"{probability(a.dsr.get('psr_0'))}")
            if a.dro and result.dro is not None and result.dro.radius > 0:
                st.metric("Worst-case return", pct(a.dro.get("worst_case_return")),
                          help="Expected return a year in the worst case over the run's Wasserstein ball (radius "
                               f"{multiple_text(result.dro.radius_multiple)} median asset volatilities a period); worst-case "
                               f"volatility {pct(a.dro.get('worst_case_volatility'))}")
        if a.within_constraints is False:
            st.warning("This portfolio breaks the limits of this run.", icon=":material/rule:")
        st.plotly_chart(composition_plotly(portfolio, result.inputs, dark=dark), theme=None, config=PLOTLY_CONFIG,
                        alt=f"Weights and risk contributions of {label}")
        rows = pd.DataFrame({
            "asset": list(result.inputs.assets),
            "name": [result.asset_label(k) for k in result.inputs.assets],
            "weight": portfolio.weights,
            "risk_contribution": [a.risk_contributions[k] for k in result.inputs.assets],
        })
        st.dataframe(_pct_cols(rows, ["weight", "risk_contribution"]), hide_index=True, column_config={
            "asset": "Asset", "name": "Name",
            "weight": _pct_column("Weight"),
            "risk_contribution": _pct_column("Risk contribution"),
        }, alt=f"Weights of {label}")


# --------------------------------------------------------------------------- other tabs


def _dsr_tab(result: RunResult, data: ChartData, dark: bool) -> None:
    d = result.dsr
    if d is None:
        st.info(f"No deflated Sharpe ratio for this run: {result.dsr_note or 'it is switched off'}.",
                icon=":material/info:")
        return
    b, s = d.benchmark, d.stats
    st.caption("The deflated Sharpe ratio (DSR) is the probability that a portfolio's true Sharpe ratio beats SR₀, "
               "the best that the same search would show without skill, allowing for skewness and fat tails (Bailey and "
               "López de Prado, 2014). It scores the realised returns of the estimation window, so it is in-sample. "
               "Settings: More settings, Deflated Sharpe ratio.")
    with st.container(horizontal=True):
        st.metric("Max DSR", probability(s.dsr), border=True,
                  help="Highest deflated Sharpe ratio among the portfolios searched")
        st.metric("PSR(0)", probability(s.psr0), border=True,
                  help="Before deflation: probability that its true Sharpe ratio is above zero")
        trials_help = {
            "simulated": "Implied by the simulated SR₀: the number of independent tries without skill whose best "
                         "would show the same Sharpe ratio on average",
            "assets": "The number of assets",
            "effective assets": "Effective number of independent assets, from their return correlations",
        }.get(b.trials_from, f"Your setting; the effective number of assets is {b.effective_assets:.1f}")
        st.metric("Implied N" if b.trials_from == "simulated" else "Trials N", f"{b.trials:.1f}", border=True,
                  help=trials_help)
        sr0_help = "Sharpe ratio that the best of N tries without skill would show on average"
        if b.trials_from == "simulated":
            sr0_help = (f"Average best Sharpe ratio of your search on {b.simulations} resamples of the returns with "
                        f"every mean removed (standard error {num(b.sr0_se_annual)})")
        st.metric("SR₀ a year", num(b.sr0_annual), border=True, help=sr0_help)
        st.metric("Realised Sharpe a year", num(s.sharpe_annual), border=True,
                  help=f"Skewness {s.skewness:.2f}, kurtosis {s.kurtosis:.1f} (3 for a normal distribution)")
    if d.passes:
        st.success(d.verdict() + ".", icon=":material/verified:")
    else:
        st.info(d.verdict() + ".", icon=":material/query_stats:")
    for note in d.notes:
        st.info(note, icon=":material/info:")
    st.plotly_chart(dsr_plotly(data, height=440, dark=dark), theme=None, config=PLOTLY_CONFIG,
                    alt="Deflated Sharpe ratio and PSR(0) of each frontier portfolio")
    st.caption(dsr_subtitle(data) + ". Hover the line for each frontier portfolio.")
    frame = pd.DataFrame([a.row() for a in result.analytics()])
    frame["years_needed"] = [("never" if pd.isna(v) else f"{v:,.1f}") for v in frame["years_needed"]]
    cols = ["portfolio", "realised_sharpe", "skewness", "kurtosis", "psr_0", "dsr", "years_needed"]
    pc = st.column_config.NumberColumn
    st.dataframe(_pct_cols(frame[[c for c in cols if c in frame.columns]], ["psr_0", "dsr"]), hide_index=True, column_config={
        "portfolio": st.column_config.TextColumn("Portfolio", pinned=True),
        "realised_sharpe": pc("Realised Sharpe", format="%.2f", help="A year, in-sample"),
        "skewness": pc("Skewness", format="%.2f"),
        "kurtosis": pc("Kurtosis", format="%.1f", help="3 for a normal distribution"),
        "psr_0": _pct_column("PSR(0)", "Probability that the true Sharpe ratio is above zero"),
        "dsr": _pct_column("DSR", "Deflated Sharpe ratio"),
        "years_needed": st.column_config.TextColumn(
            f"Years for {b.confidence:.0%}",
            help="Years of data after which the DSR would reach the confidence level at the same Sharpe ratio, skewness "
                 "and kurtosis; never when the realised Sharpe ratio is not positive enough for more data to help"),
    }, alt="Deflated Sharpe ratio of the key portfolios")
    portfolio_card(result, d.best, d.best.label or "Max DSR", dark)


def _dro_tab(result: RunResult, data: ChartData, dark: bool) -> None:
    d = result.dro
    if d is None:
        st.info(f"No Wasserstein DRO for this run: {result.dro_note or 'it is switched off'}.", icon=":material/info:")
        return
    s, e = d.settings, d.stats
    level = f"{s.cvar_level:.0%}"
    st.caption("The Wasserstein DRO (minimax) portfolio has the best worst case of mean loss plus CVaR over every return "
               "distribution within a Wasserstein distance of the history: the historical returns may move by that "
               "much on average (Mohajerin Esfahani and Kuhn, 2018). The robust frontier does the same for mean and "
               "variance (Blanchet, Chen and Zhou, 2022). In-sample, like the history it is built on. Settings: More "
               "settings, Wasserstein DRO.")
    with st.container(horizontal=True):
        how = f"{d.cv.folds}-fold cross-validation" if d.cv is not None else "your setting"
        st.metric("Radius", multiple_text(d.radius_multiple), border=True,
                  help=f"In median asset volatilities a period ({d.radius:.3g} in returns a period), from {how}")
        st.metric("Worst-case return", pct(e["worst_case_return"]), border=True,
                  help=f"A year, of the Wasserstein DRO portfolio; its estimate is {pct(d.portfolio.expected_return)}")
        st.metric(f"Worst-case CVaR {level}", pct(e["worst_case_cvar_period"]), border=True,
                  help=f"Mean loss in the worst {1 - s.cvar_level:.0%} of periods, a period, in the worst case; "
                       f"{pct(e['cvar_period'])} in the history")
        st.metric("Expected return", pct(d.portfolio.expected_return), border=True,
                  help=f"Volatility {pct(d.portfolio.volatility)}, Sharpe ratio {num(d.portfolio.sharpe)}")
    for note in d.notes:
        st.info(note, icon=":material/info:")
    fig = robust_plotly(data, height=480, dark=dark)
    if fig is not None:
        st.plotly_chart(fig, theme=None, config=PLOTLY_CONFIG,
                        alt="Robust mean-variance frontier in worst-case terms beside the efficient frontier")
        st.caption("Dashed: the robust frontier, the worst-case return and volatility of each robust portfolio over the "
                   "ball. Dotted: where the same portfolios sit under the run's estimates. The gap to the efficient "
                   "frontier is the price of robustness at this radius.")
    st.plotly_chart(dro_path_plotly(data, height=420, dark=dark), theme=None, config=PLOTLY_CONFIG,
                    alt="Weights of the Wasserstein DRO portfolio as the radius grows")
    st.caption(dro_subtitle(d) + ". At radius 0 the historical mean-CVaR optimum; the weights move towards equal weight "
               "as the ball widens.")
    fig = dro_cv_plotly(data, height=380, dark=dark)
    if fig is not None:
        st.plotly_chart(fig, theme=None, config=PLOTLY_CONFIG, alt="Cross-validation of the Wasserstein radius")
        cut = " The axis stops at 2.5 times the deepest dip; double-click the chart to see all." if fig.layout.yaxis.range else ""
        st.caption(f"Blocked {d.cv.folds}-fold cross-validation: each fold fits the portfolio on the other blocks of "
                   "returns and scores it on its own. Below zero, robustness lowered the out-of-sample cost. The "
                   "radius in use is the mean of the folds' best radii." + cut)
    frame = pd.DataFrame([a.row() for a in result.analytics()])
    cols = ["portfolio", "expected_return", "worst_case_return", "volatility", "worst_case_volatility", "cvar_period",
            "worst_case_cvar_period", "worst_case_cost_period"]
    shown = _pct_cols(frame[[c for c in cols if c in frame.columns]], cols[1:])
    st.dataframe(shown, hide_index=True, column_config={
        "portfolio": st.column_config.TextColumn("Portfolio", pinned=True),
        "expected_return": _pct_column("Return", "A year, the run's estimate"),
        "worst_case_return": _pct_column("Worst-case return", "A year, the worst case over the ball"),
        "volatility": _pct_column("Volatility"),
        "worst_case_volatility": _pct_column("Worst-case volatility", "A year, over the type-2 ball of the same radius"),
        "cvar_period": _pct_column(f"CVaR {level}", "A period, from the returns"),
        "worst_case_cvar_period": _pct_column("Worst-case CVaR", "A period"),
        "worst_case_cost_period": _pct_column(
            "Worst-case cost", f"Mean loss + {s.risk_aversion:g} x CVaR, a period, in the worst case: the Wasserstein "
                               "DRO portfolio has the lowest within your limits"),
    }, alt="Worst-case figures of the key portfolios")
    portfolio_card(result, d.portfolio, d.portfolio.label or "Wasserstein DRO", dark)


def _history_tab(data: ChartData, dark: bool) -> None:
    if data.returns is None:
        st.info("No price history: this run used direct inputs.", icon=":material/info:")
        return
    st.caption("Growth of 1 and drawdowns with fixed weights rebalanced every period. In-sample: the weights were "
               "chosen with this same data, so these paths flatter the optimised portfolios.")
    st.plotly_chart(growth_plotly(data, height=440, dark=dark), theme=None, config=PLOTLY_CONFIG,
                    alt="Growth of 1 of the key portfolios")
    st.plotly_chart(drawdown_plotly(data, height=300, dark=dark), theme=None, config=PLOTLY_CONFIG,
                    alt="Drawdowns of the key portfolios")


def _portfolios_tab(result: RunResult) -> None:
    rows = [a.row() for a in result.analytics()]
    frame = pd.DataFrame(rows)
    base = ["portfolio", "expected_return", "volatility", "sharpe", "var_95_1y", "es_95_1y", "diversification_ratio",
            "effective_n", "realised_cagr", "max_drawdown", "sortino", "calmar", "dsr", "worst_case_return",
            "within_constraints"]
    cols = [c for c in base if c in frame.columns and not frame[c].isna().all()]
    pc = st.column_config.NumberColumn
    shown = _pct_cols(frame[cols], ["expected_return", "volatility", "var_95_1y", "es_95_1y", "realised_cagr",
                                    "max_drawdown", "dsr", "worst_case_return"])
    st.dataframe(shown, hide_index=True, column_config={
        "portfolio": st.column_config.TextColumn("Portfolio", pinned=True),
        "expected_return": _pct_column("Return"),
        "volatility": _pct_column("Volatility"),
        "sharpe": pc("Sharpe", format="%.2f"),
        "var_95_1y": _pct_column("VaR 95%", "One year, normal model, as a loss; negative means a gain"),
        "es_95_1y": _pct_column("ES 95%", "Expected shortfall: average loss beyond the VaR"),
        "diversification_ratio": pc("Div. ratio", format="%.2f", help="Weighted asset volatility / portfolio volatility"),
        "effective_n": pc("Effective N", format="%.2f", help="1 / sum of squared weights"),
        "realised_cagr": _pct_column("Realised CAGR", "In-sample"),
        "max_drawdown": _pct_column("Max drawdown", "In-sample"),
        "sortino": pc("Sortino", format="%.2f", help="In-sample"),
        "calmar": pc("Calmar", format="%.2f", help="In-sample"),
        "dsr": _pct_column("DSR", "Deflated Sharpe ratio, in-sample (see the Deflated Sharpe tab)"),
        "worst_case_return": _pct_column("Worst-case return", "A year, over the Wasserstein ball (see the Wasserstein "
                                                              "DRO tab)"),
        "within_constraints": st.column_config.CheckboxColumn("Within limits"),
    }, alt="Key portfolios and their risk measures")
    with st.expander("Weights and risk contributions", icon=":material/table:"):
        assets = list(result.inputs.assets)
        weights = frame[["portfolio", *[f"w_{a}" for a in assets]]].rename(columns={f"w_{a}": a for a in assets})
        risk = frame[["portfolio", *[f"rc_{a}" for a in assets]]].rename(columns={f"rc_{a}": a for a in assets})
        weights, risk = _pct_cols(weights, assets), _pct_cols(risk, assets)
        cfg = {a: _pct_column(a) for a in assets}
        st.markdown("Weights")
        st.dataframe(weights, hide_index=True, column_config=cfg, alt="Weights of the key portfolios")
        st.markdown("Risk contributions")
        st.dataframe(risk, hide_index=True, column_config=cfg, alt="Risk contributions of the key portfolios")


def _assets_tab(result: RunResult, data: ChartData, dark: bool) -> None:
    stats = result.asset_stats().reset_index()
    stats.insert(1, "name", [result.asset_label(k) for k in stats["asset"]])
    specs = {a.spec.key: a.spec for a in result.assets}
    stats.insert(2, "category", [specs[k].category_label if k in specs else "" for k in stats["asset"]])
    stats.insert(3, "type", [specs[k].instrument_type if k in specs else "Direct input" for k in stats["asset"]])
    stats.insert(4, "source", [specs[k].source_ref if k in specs else "direct input" for k in stats["asset"]])
    pc = st.column_config.NumberColumn
    stats = _pct_cols(stats, ["expected_return", "volatility", "realised_cagr", "max_drawdown", "var_95_period",
                              "worst_period", "best_period"])
    st.dataframe(stats, hide_index=True, column_config={
        "asset": st.column_config.TextColumn("Asset", pinned=True), "name": "Name", "category": "Category",
        "type": "Type", "source": "Source",
        "expected_return": _pct_column("Expected return"),
        "volatility": _pct_column("Volatility"),
        "sharpe": pc("Sharpe", format="%.2f"),
        "realised_cagr": _pct_column("Realised CAGR", "In-sample"),
        "sortino": pc("Sortino", format="%.2f"),
        "max_drawdown": _pct_column("Max drawdown"),
        "var_95_period": _pct_column("VaR 95% per period", "Historical, one return period"),
        "skewness": pc("Skewness", format="%.2f"),
        "excess_kurtosis": pc("Excess kurtosis", format="%.2f"),
        "worst_period": _pct_column("Worst period"),
        "best_period": _pct_column("Best period"),
    }, alt="Per-asset inputs and statistics")
    fig = asset_growth_plotly(data, dark=dark)
    if fig is not None:
        st.plotly_chart(fig, theme=None, config=PLOTLY_CONFIG, alt="Growth of 1 of each asset")


def _explore_tab(result: RunResult, prefix: str, dark: bool) -> None:
    f, inputs, rf = result.frontier, result.inputs, result.frontier.risk_free_rate
    rid = run_id(result)
    modes = ["Target return", "Target volatility", "Risk aversion", "Your own weights"]
    mode = st.segmented_control("Choose a portfolio by", modes, default=modes[0], key=f"{prefix}_explore_mode",
                                required=True)
    top = f.max_return or f.efficient[-1]
    chosen: tuple[str, Portfolio] | None = None
    try:
        if mode == "Target return":
            lo, hi = f.gmv.expected_return * 100, top.expected_return * 100
            if hi - lo < 1e-6:
                st.info("The frontier is a single portfolio here.")
                return
            target = st.slider("Target expected return (% a year)", lo, hi, (lo + hi) / 2, step=(hi - lo) / 200,
                               format="%.2f", key=f"{prefix}_target_ret_{rid}")
            p = ports.at_return(inputs, f.constraints, target / 100, rf)
            chosen = (f"Target return {target:.2f}%", p)
        elif mode == "Target volatility":
            lo, hi = f.gmv.volatility * 100, top.volatility * 100
            if hi - lo < 1e-6:
                st.info("The frontier is a single portfolio here.")
                return
            target = st.slider("Target volatility (% a year)", lo, hi, (lo + hi) / 2, step=(hi - lo) / 200,
                               format="%.2f", key=f"{prefix}_target_vol_{rid}")
            p = ports.at_volatility(inputs, f.constraints, target / 100, rf)
            chosen = (f"Target volatility {target:.2f}%", p)
        elif mode == "Risk aversion":
            ra = st.slider("Risk aversion", 0.5, 30.0, 4.0, step=0.5, key=f"{prefix}_ra_{rid}",
                           help="Maximises expected return minus risk aversion times half the variance. "
                                "Higher values move towards the GMV.")
            p = ports.max_utility(inputs, f.constraints, ra, rf)
            chosen = (f"Risk aversion {ra:g}", p)
        else:
            chosen = _own_weights(result, prefix, rid)
    except EfrontierError as exc:
        st.error(str(exc), icon=":material/error:")
        return
    if chosen is None:
        return
    label, portfolio = chosen
    shown = chart_data(result, dataclasses.replace(portfolio, label=label))
    st.plotly_chart(frontier_plotly(shown, height=480, dark=dark), theme=None, config=PLOTLY_CONFIG,
                    key=f"{prefix}_explore_chart", alt="Efficient frontier with the chosen portfolio")
    portfolio_card(result, portfolio, label, dark)


def _own_weights(result: RunResult, prefix: str, rid: str) -> tuple[str, Portfolio] | None:
    assets = list(result.inputs.assets)
    base = pd.DataFrame({"asset": assets, "weight_pct": [round(100 / len(assets), 2)] * len(assets)})
    st.caption("Weights in percent. Shorts are negative numbers.")
    edited = st.data_editor(base, hide_index=True, key=f"{prefix}_own_{rid}", column_config={
        "asset": st.column_config.TextColumn("Asset", disabled=True),
        "weight_pct": st.column_config.NumberColumn("Weight %", step=0.5, format="%.2f"),
    }, alt="Weights of your portfolio")
    normalise = st.toggle("Rescale to 100%", value=True, key=f"{prefix}_own_norm_{rid}")
    weights = {a: float(w or 0.0) / 100 for a, w in zip(edited["asset"], edited["weight_pct"])}
    total = sum(weights.values())
    st.caption(f"Total {total:.2%}")
    if abs(total) < 1e-9:
        st.info("Give at least one asset a weight.")
        return None
    return "Your portfolio", build_custom("Your portfolio", weights, result.inputs, None,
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
    st.caption("Files are produced when you click. The HTML report works offline and holds every chart and table.")
    with st.container(horizontal=True):
        st.download_button("Interactive report (HTML)", data=lambda: html_page(result, plotlyjs="embed"),
                           file_name=f"{base}_report_{tag}.html", mime="text/html", on_click="ignore",
                           icon=":material/description:", key=f"{prefix}_dl_html", type="primary")
        st.download_button("Tables (CSV, zip)", data=lambda: _zip(csv_tables(result)),
                           file_name=f"{base}_tables_{tag}.zip", mime="application/zip", on_click="ignore",
                           icon=":material/table:", key=f"{prefix}_dl_csv")
        st.download_button("Report (JSON)", data=lambda: json.dumps(build_report(result), indent=2, ensure_ascii=False),
                           file_name=f"{base}_report_{tag}.json", mime="application/json", on_click="ignore",
                           icon=":material/data_object:", key=f"{prefix}_dl_json")
        st.download_button("Configuration (YAML)", data=lambda: _config_yaml(result),
                           file_name=f"{base}_config_{tag}.yaml", mime="application/x-yaml", on_click="ignore",
                           icon=":material/settings:", key=f"{prefix}_dl_yaml",
                           help="Run it again with: efrontier run <file>. Assets from your own data need the same "
                                "registry (export and import a bundle).")
    st.markdown("Static charts (PNG)")
    with st.container(horizontal=True):
        for chart, label in PNG_LABELS.items():
            if ((chart == "history" and result.returns is None) or (chart == "dsr" and result.dsr is None)
                    or (chart == "dro" and result.dro is None)
                    or (chart == "robust_frontier" and (result.dro is None or not result.dro.robust))):
                continue
            st.download_button(label, data=lambda c=chart: png_bytes(result, c) or b"",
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
        return "Assets made from your own data stay private; they cannot be shared."
    twin = cat.in_catalogue(spec, shared)
    if twin is not None:
        return f"Everyone already has this asset in the shared catalogue, as {twin.key}."
    if series is None:
        return "The prices could not be loaded, so the asset cannot be suggested for now."
    s = series.summary()
    last = date.fromisoformat(s["last_date"]) if s.get("last_date") else None
    if s["observations"] < cat.MIN_OBSERVATIONS or last is None or (today - last).days > cat.MAX_AGE_DAYS:
        return (f"To be suggested for the shared catalogue, an asset needs at least {cat.MIN_OBSERVATIONS} prices, "
                f"the last one less than {cat.MAX_AGE_DAYS} days old.")
    evidence = {"observations": s["observations"], "first_date": s["first_date"], "last_date": s["last_date"],
                "currency": series.currency, "checked_on": today.isoformat()}
    st.link_button("Suggest for the shared catalogue", cat.suggestion_url(spec, evidence), icon=":material/public:")
    return ("Opens a GitHub issue with the details filled in (a free GitHub account is needed). If the maintainer "
            "approves it, every visitor can use this asset. Only its symbol and description are shared, never your "
            "data.")
