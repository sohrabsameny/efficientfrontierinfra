"""Direct inputs page: a frontier from expected returns, volatilities and correlations you type in."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import streamlit as st

from efrontier.errors import EfrontierError
from efrontier.glossary import tip
from efrontier.optimize.portfolios import LABELS as REFERENCE_LABELS
from efrontier.optimize.portfolios import REFERENCE
from efrontier.webapp import components
from efrontier.webapp.learn import explain_asset
from efrontier.webapp.state import compute

st.title("Frontier from direct inputs", help=tip("direct_inputs"))
st.caption("No price history: type annualised expected returns and volatilities, and the correlations between "
           "the assets. Useful for capital-market assumptions, private assets or a quick what-if.")

DEFAULT = pd.DataFrame({
    "asset": ["Bonds", "Equities", "Gold", "Real estate"],
    "expected_return_pct": [3.5, 7.5, 5.0, 6.0],
    "volatility_pct": [6.0, 16.0, 15.0, 12.0],
})
if "_moments" not in st.session_state:
    st.session_state["_moments"] = DEFAULT.copy()
if "_moments_corr" not in st.session_state:
    st.session_state["_moments_corr"] = {}
ver = st.session_state.setdefault("_moments_v", 0)  # new editors after each run, so edits are not applied twice

st.markdown("**Assets**: expected return and volatility in percent a year. Add or delete rows as needed.",
            help=tip("direct_inputs"))
table = st.data_editor(
    st.session_state["_moments"], num_rows="dynamic", hide_index=True, key=f"moments_editor_{ver}",
    column_config={
        "asset": st.column_config.TextColumn("Asset", required=True, max_chars=40, help=tip("asset")),
        "expected_return_pct": st.column_config.NumberColumn("Expected return %", format="%.2f", required=True,
                                                             help=tip("expected_return")),
        "volatility_pct": st.column_config.NumberColumn("Volatility %", format="%.2f", min_value=0.0, required=True,
                                                        help=tip("volatility")),
    }, alt="Expected returns and volatilities",
)
rows = [r for r in table.to_dict("records")
        if isinstance(r.get("asset"), str) and r["asset"].strip()
        and not any(v is None or (isinstance(v, float) and math.isnan(v)) for v in (r.get("expected_return_pct"), r.get("volatility_pct")))]
assets = [r["asset"].strip() for r in rows]
dupes = sorted({a for a in assets if assets.count(a) > 1})

saved_corr: dict = st.session_state["_moments_corr"]


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def _corr_frame(names: list[str]) -> pd.DataFrame:
    n = len(names)
    m = np.eye(n)
    for i in range(n):
        for j in range(n):
            if i != j:
                m[i, j] = saved_corr.get(_pair(names[i], names[j]), 0.2)
    return pd.DataFrame(m, index=names, columns=names)


corr = None
if dupes:
    st.error(f"Each asset needs a unique name: {', '.join(dupes)}", icon=":material/error:")
elif len(assets) >= 2:
    st.markdown("**Correlations** between -1 and 1. Edit either half of the matrix; the other half follows.",
                help=tip("correlation"))
    base = _corr_frame(assets)
    edited = st.data_editor(
        base, key=f"corr_{ver}_{'|'.join(assets)}",
        column_config={a: st.column_config.NumberColumn(a, min_value=-1.0, max_value=1.0, step=0.05, format="%.2f",
                                                        help=explain_asset(a)) for a in assets}, alt="Correlation matrix",
    )
    m = edited.to_numpy(dtype=float, copy=True)  # writable: pandas 3 returns read-only views
    b = base.to_numpy(dtype=float)
    n = len(assets)
    for i in range(n):
        for j in range(i + 1, n):
            upper_changed = not math.isclose(m[i, j], b[i, j])
            lower_changed = not math.isclose(m[j, i], b[j, i])
            value = m[j, i] if (lower_changed and not upper_changed) else m[i, j]
            m[i, j] = m[j, i] = value
    np.fill_diagonal(m, 1.0)
    corr = m

c1, c2, c3 = st.columns(3, gap="large")
with c1:
    rf_pct = st.number_input("Risk-free rate (% a year)", value=3.0, step=0.25, format="%.2f", key="in_rf",
                             persist_state="session", help=tip("risk_free_rate"))
    points = st.slider("Frontier points", 20, 300, 100, step=10, key="in_points", persist_state="session",
                       help=tip("frontier_points"))
with c2:
    long_only = st.toggle("Long-only (no short selling)", True, key="in_long", persist_state="session",
                          help=tip("long_only"))
    max_w = st.slider("Maximum weight per asset (%)", 5, 100, 100, step=5, key="in_maxw", persist_state="session",
                      help=tip("max_weight"))
with c3:
    compare = st.checkbox("Also draw the frontier with short selling allowed", key="in_compare",
                          persist_state="session", help=tip("unconstrained"))
    references = st.multiselect("Reference portfolios", list(REFERENCE), default=list(REFERENCE),
                                format_func=REFERENCE_LABELS.get, key="in_refs", persist_state="session",
                                help=tip("reference_portfolios"))

go = st.button("Compute frontier", type="primary", icon=":material/play_arrow:", disabled=corr is None,
               key="in_go")
if go and corr is not None:
    st.session_state["_moments"] = pd.DataFrame(rows, columns=list(DEFAULT.columns))
    for i, a in enumerate(assets):
        for j, b2 in enumerate(assets):
            if i < j:
                saved_corr[_pair(a, b2)] = float(corr[i, j])
    st.session_state["_moments_v"] = ver + 1
    constraints: dict = {"short_selling": not long_only}
    if max_w < 100:
        constraints["default_bounds"] = [0.0 if long_only else -max_w / 100, max_w / 100]
    raw = {
        "name": "inputs",
        "moments": {
            "assets": assets,
            "expected_returns": [r["expected_return_pct"] / 100 for r in rows],
            "volatilities": [r["volatility_pct"] / 100 for r in rows],
            "correlation": corr.tolist(),
        },
        "risk_free_rate": rf_pct / 100,
        "constraints": constraints,
        "frontier": {"points": points, "compare_unconstrained": compare},
        "plot": {"title": "Efficient frontier from direct inputs", "png": False, "html": False},
        "analysis": {"reference_portfolios": list(references)},
    }
    try:
        st.session_state["inputs_result"] = compute(raw)
    except EfrontierError as exc:
        st.error(str(exc), icon=":material/error:")

result = st.session_state.get("inputs_result")
if result is not None:
    components.show_results(result, "inputs")
