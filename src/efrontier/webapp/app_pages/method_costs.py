"""Trading costs page: monthly re-optimisation that charges itself for trading, against one that does not."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.methods.costs import CostSettings, rolling_cost_drag
from efrontier.webapp import methods_ui as ui

KEY = "costs"
OBJECTIVES = {"mean_variance": "Mean-variance (trailing mean returns)", "min_variance": "Minimum variance"}


def settings_form() -> CostSettings:
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        years = ui.years_slider(KEY, 10, 3, 25)
        cost = ui.cost_input(KEY)
    with c2:
        multiplier = st.slider("Cost multiplier", 0.0, 20.0, 5.0, step=0.5, key="cost_mult",
                               help=tip("cost_multiplier"))
        objective = st.radio("Objective", list(OBJECTIVES), format_func=OBJECTIVES.get, key="cost_obj",
                             help=tip("objective"))
    with c3:
        gamma = st.slider("Risk aversion", 1.0, 20.0, 5.0, step=0.5, key="cost_gamma", help=tip("risk_aversion"))
        lookback = st.select_slider("Estimation window (days)", [126, 252, 504], 252, key="cost_lookback",
                                    help=tip("estimation_window"))
    return CostSettings(cost_bp=cost, multiplier=float(multiplier), objective=objective, risk_aversion=float(gamma),
                        lookback_days=int(lookback), years=years)


def extra(result) -> None:
    sweep = result.tables["sweep"]
    c1, c2 = st.columns(2)
    c1.plotly_chart(ui.line_figure(sweep, "multiplier", "sharpe", "Net Sharpe ratio by cost multiplier",
                                   x_title="Cost multiplier"), key="cost_sweep_sharpe", config={"displaylogo": False})
    c2.plotly_chart(ui.line_figure(sweep, "multiplier", "turnover_per_year", "Turnover a year by cost multiplier",
                                   percent=True, x_title="Cost multiplier"), key="cost_sweep_turnover",
                    config={"displaylogo": False})
    rolling = st.session_state.get("rolling_result")
    if rolling is not None and set(rolling.assets) == set(result.assets):
        drag = rolling_cost_drag(rolling.turnover(), rolling.settings.step, result.settings["cost_bp"])
        if drag:
            st.caption(f"Your Through time path trades {drag['traded_per_year']:.0%} of the portfolio a year, which at "
                       f"{result.settings['cost_bp']:g} bp costs about {drag['cost_per_year'] * 1e4:.0f} bp a year.")


HOW = """
- Each month the portfolio is re-optimised on the last year of returns, starting from the weights it drifted to. **With
  the cost term**, the objective subtracts the multiplier times the cost of each trade (Ledoit and Wolf, 2025); **without**,
  costs are ignored when choosing but still paid.
- The sweep shows every multiplier tried; each counts as a trial in the DSR of the gain.
- The gain is certain in sign but scales with turnover: a policy that trades little has little to save.
"""

ui.page(KEY, settings_form, extra, HOW)
