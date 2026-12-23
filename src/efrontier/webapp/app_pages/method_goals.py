"""Goal planner page: the mix that makes reaching an amount by a date most likely."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import N_, tr
from efrontier.methods.goals import GoalSettings
from efrontier.webapp import methods_ui as ui
from efrontier.webapp.learn import explain_asset
from efrontier.webapp.display import show_chart, show_table

KEY = "goals"
CHART = {"displaylogo": False}


def settings_form() -> GoalSettings:
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        initial = st.number_input(tr("Starting amount"), 100.0, 1e12, 100_000.0, step=10_000.0, key="goal_initial",
                                  help=tip("starting_amount"))
        yearly = st.number_input(tr("Added each year"), 0.0, 1e11, 12_000.0, step=1_000.0, key="goal_yearly",
                                 help=tip("yearly_addition"))
    with c2:
        goal = st.number_input(tr("Goal (0 = what the middle mix reaches half the time)"), 0.0, 1e14, 0.0, step=50_000.0,
                               key="goal_goal", help=tip("goal"))
        horizon = st.slider(tr("Years to go"), 2, 40, 10, key="goal_horizon", help=tip("horizon"))
    with c3:
        years = ui.years_slider(KEY, 15, 5, 25)
        shrink = st.slider(tr("Pull expected returns together (%)"), 0, 100, 50, step=10, key="goal_shrink",
                           help=tip("pull_returns"))
        cost = ui.cost_input(KEY)
    return GoalSettings(initial=float(initial), yearly=float(yearly), goal=float(goal) or None, horizon=int(horizon),
                        mean_shrink=shrink / 100, cost_bp=cost, years=years)


def extra(result) -> None:
    policy = result.extras.get("policy")
    if policy is not None:
        fig = ui.heat_figure(policy, tr("The plan: how much risk to take, by year and by wealth"), tr("Year"), tr("Wealth, "
                                                                                                                  "share "
                                                                                                                  "of "
                                                                                                                  "the "
                                                                                                                  "goal"),
                             tr("Year %{x}, at %{y:.0%} of the goal: %{z:.1%} volatility"))
        fig.update_yaxes(tickformat=".0%")
        show_chart(fig, key="goal_policy", config=CHART)
        st.caption(tr("The colour is the volatility of the mix to hold, on the scale at the right. The plan takes "
                      "risk when behind and gives it up once the goal is within reach."))
    ui.weights_view(result, "start", N_("The mix to start with"))
    with st.expander(tr("Every mix the plan can use")):
        table = result.tables["mixes"]
        show_table(table, column_config={
            "mix": st.column_config.Column(tr("Mix"), help=tip("mix_number")),
            "expected_return": st.column_config.NumberColumn(tr("Expected return"), format="percent",
                                                                           help=tip("expected_return")),
            "volatility": st.column_config.NumberColumn(tr("Volatility"), format="percent", help=tip("volatility")),
            "chance_if_fixed": st.column_config.NumberColumn(tr("Chance if held throughout"), format="percent",
                                                             help=tip("chance_held")),
            **{a: st.column_config.NumberColumn(a, format="percent", help=explain_asset(a)) for a in result.assets}}, alt=tr("The "
                                                                                                                             "mixes"))


HOW = N_("""
- Each year the planner looks at the money and the years left, and picks the mix with the best chance of the goal. It is
  tested on simulated futures made of real months from this history, against the best single mix and a glide path that starts
  risky and ends safe.
- It maximises the **chance**, so it gives up upside once the goal is close and takes more risk when behind: look at the
  worst tenth of futures as well as the chance.
- The expected returns come from this history, pulled towards their average. If the future is poorer, every chance here is
  too high; the comparison between the plans holds up better than the levels.
""")

ui.page(KEY, settings_form, extra, HOW)
