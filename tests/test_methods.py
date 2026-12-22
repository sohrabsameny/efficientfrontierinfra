"""The methods beside the frontier: their mathematics, their backtests, the CLI, the API and the web pages."""

from __future__ import annotations

import itertools
import json
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from conftest import FakeYahoo
from efrontier.config import parse_config
from efrontier.data.base import PriceSeries
from efrontier.errors import InputError
from efrontier.methods import METHODS, ORDER, base_weights, describe, load_market, make_settings, run_all, run_method
from efrontier.methods.common import dsr_text, gain_test, schedule, simulate, verdict
from efrontier.methods.costs import CostSettings, rolling_cost_drag
from efrontier.methods.dfl import decision_cost, fit
from efrontier.methods.diversity import DiversitySettings, diversity_weights
from efrontier.methods.regimes import _viterbi, fit_jump_model, online_states
from efrontier.methods.signatures import signature2
from efrontier.methods.taxloss import TaxSettings
from efrontier.pipeline import Workspace
from test_pipeline import cli_env  # noqa: F401 - fixture

END = date(2026, 11, 30)  # the synthetic prices run from 2018-01-01 to here


def _config(assets=("SPY", "AGG", "GLD"), **extra):
    return parse_config({"assets": list(assets), "risk_free_rate": 0.02, **extra})


@pytest.fixture(scope="module")
def market(tmp_path_factory):
    ws = Workspace(tmp_path_factory.mktemp("m") / "home", sources={"yahoo": FakeYahoo()})
    return load_market(_config(), ws, 9, END, cash="fixed")


# --------------------------------------------------------------------------- shared machinery


def test_market_data_and_fixed_cash(market):
    assert market.assets == ("SPY", "AGG", "GLD")
    assert market.rf_source == "fixed 2.00%" and market.rf.sum() == pytest.approx(
        0.02 * (market.prices.index[-1] - market.prices.index[0]).days / 365.25)
    assert len(market.returns) == len(market.prices) - 1
    assert market.since(3).start > market.start


def test_without_fred_the_tbill_falls_back_to_the_fixed_rate(tmp_path):
    ws = Workspace(tmp_path / "home", sources={"yahoo": FakeYahoo()})
    m = load_market(_config(), ws, 2, END)
    assert m.rf_source == "fixed 2.00%" and any("could not be fetched" in n for n in m.notes)
    with pytest.raises(InputError, match="cash must be"):
        load_market(_config(), ws, 2, END, cash="bank")


def test_simulate_charges_each_trade_once():
    idx = pd.bdate_range("2024-01-01", periods=6)
    returns = pd.DataFrame({"A": [0.01] * 6, "B": [0.0] * 6}, index=idx)
    rf = pd.Series(0.0, idx)
    costs = np.array([0.001, 0.002])
    bt = simulate(returns, rf, {0: np.array([0.5, 0.5]), 3: np.array([1.0, 0.0])}, costs)
    assert bt.cost.iloc[0] == pytest.approx(0.001 * 0.5 + 0.002 * 0.5)
    assert bt.turnover.iloc[0] == 0  # buying out of cash is the investment, not turnover
    wa = 0.5 * 1.01**3 / (0.5 * 1.01**3 + 0.5)  # A's weight after three days of drift
    assert bt.cost.iloc[3] == pytest.approx(0.001 * (1 - wa) + 0.002 * (1 - wa))
    assert bt.turnover.iloc[3] == pytest.approx(1 - wa)
    assert bt.cost.iloc[[1, 2, 4, 5]].sum() == 0
    g0 = 0.5 * 1.01 + 0.5
    assert bt.net.iloc[0] == pytest.approx((1 - bt.cost.iloc[0]) * g0 - 1)
    assert bt.net.iloc[4] == pytest.approx(0.01)  # all in A after the second trade
    assert list(bt.targets.index) == [idx[0], idx[3]]


def test_schedule_trades_the_day_after_the_decision():
    idx = pd.bdate_range("2024-01-01", periods=10)  # Monday 1 January
    out = schedule(idx, {idx[2]: [1.0], pd.Timestamp("2024-01-06"): [0.5], idx[-1]: [0.2]}, delay=0)
    assert sorted(out) == [3, 5]  # Saturday 6 January counts as Friday's close; the last day has no next day
    assert sorted(schedule(idx, {idx[2]: [1.0]}, delay=2)) == [5]


def test_gain_test_and_verdict():
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2020-01-01", periods=1500)
    bench = pd.Series(rng.normal(0.0003, 0.01, len(idx)), idx)
    better = bench + 0.0008 + rng.normal(0, 0.001, len(idx))
    g = gain_test(better, bench, trials=1)
    assert g["active_return"] > 0.15 and g["passes"] and "more than luck" in verdict(g)
    worse = gain_test(bench - 0.0002 + rng.normal(0, 0.001, len(idx)), bench)
    assert "trails its benchmark" in verdict(worse)
    assert "could be luck" in verdict(worse, gain=0.001)  # the headline's growth difference decides the sign
    many = gain_test(bench + 0.00005 + rng.normal(0, 0.001, len(idx)), bench, trials=100)
    assert not many["passes"] and "could be luck" in verdict(many)
    assert verdict(gain_test(bench.iloc[:10], bench.iloc[:10])) == "too little data to test the gain"
    assert dsr_text(0.949) == "94.9%" and dsr_text(0.951) == "95%" and dsr_text(0.42) == "42%"


def test_make_settings_converts_and_checks():
    s = make_settings("regimes", {"penalty": "25", "penalties": "10,25", "sortino_halflives": [5, 21], "delay": 0})
    assert s.penalty == 25.0 and s.penalties == (10.0, 25.0) and s.sortino_halflives == (5, 21) and s.trials == 2
    assert make_settings("regimes", {"penalties": ""}).trials == 1  # an empty grid: the fixed penalty
    d = make_settings("diversity", {"caps": "SPY:50,AGG:20", "p": "-0.5"})
    assert d.caps == {"SPY": 50.0, "AGG": 20.0} and d.p == -0.5
    assert make_settings("diversity", {"caps": "none"}).caps is None
    assert make_settings("taxloss", {"wash_sale": "no"}).wash_sale is False
    assert make_settings("costs", {"objective": "min_variance"}).objective == "min_variance"
    for key, bad, message in [("regimes", {"nope": 1}, "has no setting"), ("regimes", {"refit_months": 1.5}, "whole"),
                              ("costs", {"objective": "x"}, "one of"), ("regimes", {"years": 0}, "between"),
                              ("dfl", {"lookbacks": ",".join(["5"] * 21)}, "at most 20"),
                              ("taxloss", {"short_rate": 1.5}, "between"), ("regimes", {"penalty": "nan"}, "finite"),
                              ("signatures", {"ridge": True}, "number"), ("nope", {}, "no method")]:
        with pytest.raises(InputError, match=message):
            make_settings(key, bad)


def test_describe_lists_every_method_with_its_evidence():
    d = describe()
    assert [m["key"] for m in d] == list(ORDER)
    assert all(m["evidence"] and m["evidence"][0]["url"].startswith("https://doi.org/") for m in d if m["key"] != "reference")
    assert d[0]["settings"]["penalties"] == {"default": [5.0, 15.0, 35.0, 70.0, 150.0], "type": "list of number"}
    json.dumps(d)


# --------------------------------------------------------------------------- jump-model regimes


def test_viterbi_matches_brute_force():
    rng = np.random.default_rng(0)
    l0, l1 = rng.uniform(0, 2, 9).tolist(), rng.uniform(0, 2, 9).tolist()
    states, obj = _viterbi(l0, l1, 0.7)

    def cost(path):
        return sum(l1[t] if s else l0[t] for t, s in enumerate(path)) + 0.7 * sum(a != b for a, b in zip(path, path[1:]))

    best = min(itertools.product((0, 1), repeat=9), key=cost)
    assert obj == pytest.approx(cost(best)) and cost(tuple(states)) == pytest.approx(cost(best))


def test_jump_model_recovers_persistent_regimes():
    rng = np.random.default_rng(1)
    truth = np.repeat([0, 1, 0, 1, 0], [150, 120, 200, 80, 150])
    z = np.where(truth[:, None] == 1, 1.5, -1.5) + rng.normal(0, 1.0, (len(truth), 3))
    fitted = fit_jump_model(z, penalty=20.0)
    s = fitted.states if fitted.states[0] == truth[0] else 1 - fitted.states
    assert (s == truth).mean() > 0.98
    online = online_states(z, fitted.centres, 20.0)
    online = online if online[0] == truth[0] else 1 - online
    assert (online == truth).mean() > 0.95  # a few days late at each switch, never early
    assert (np.diff(online) != 0).sum() < 12


def test_penalty_falls_back_to_the_fixed_one_when_nothing_validates():
    from efrontier.methods.regimes import RegimeSettings, asset_regimes

    idx = pd.bdate_range("2015-01-01", "2024-12-31")
    flat = pd.Series(0.0, idx)  # no variation: every in/out rule's Sharpe ratio is undefined
    labels, used = asset_regimes(flat, RegimeSettings(penalty=42.0, penalties=(5.0, 15.0)), pd.Timestamp("2019-01-01"))
    assert used and set(used) == {42.0} and len(labels) > 0


def test_regimes_run(market):
    r = run_method("regimes", None, None, make_settings("regimes", {"train_years": 4, "years": 9}), market=market)
    assert set(r.strategies) == {"Regime overlay", "Base portfolio"} and r.gain["trials"] == 5
    assert r.tables["assets"]["penalty"].between(5, 150).all()  # the median of the penalties chosen
    assert list(r.tables["assets"]["asset"]) == ["SPY", "AGG", "GLD"]
    assert set(np.unique(r.extras["states"].to_numpy())) <= {0.0, 1.0}
    assert r.headline["value"] == pytest.approx(r.strategies["Regime overlay"]["cagr"]
                                                - r.strategies["Base portfolio"]["cagr"])
    json.dumps(r.to_dict())


# --------------------------------------------------------------------------- tax-loss harvesting


class CrashYahoo(FakeYahoo):
    """SPY falls by a third over 2019 and recovers by 2021; AGG rises slowly."""

    def fetch(self, symbol, start=None, end=None):
        idx = pd.bdate_range("2018-01-01", "2023-12-29")
        t = np.arange(len(idx)) / 252.0
        if symbol == "SPY":
            p = 100 * np.where(t < 1, 1.0, np.where(t < 2, 1 - (t - 1) / 3, np.minimum(2 / 3 + (t - 2) * 0.5, 1.6)))
        elif symbol == "AGG":
            p = 100 * np.exp(0.02 * t)
        else:
            return super().fetch(symbol, start, end)
        return PriceSeries(pd.Series(p, idx), "USD", {"provider": "yahoo"}).window(start, end)


def test_tax_loss_harvesting_on_a_fall_and_recovery(tmp_path):
    ws = Workspace(tmp_path / "home", sources={"yahoo": CrashYahoo()})
    config = parse_config({"assets": ["SPY", "AGG"], "risk_free_rate": 0.0, "period": {"end": "2023-12-29"}})
    m = load_market(config, ws, 5.9, date(2023, 12, 29), cash="fixed")
    r = run_method("taxloss", None, None, TaxSettings(years=5.9), {"SPY": 0.8, "AGG": 0.2}, market=m)
    h, p = r.strategies["With harvesting"], r.strategies["Without harvesting"]
    assert h["losses_harvested"] > 10_000
    assert 0.15 * h["losses_harvested"] - 1 <= h["tax_credits"] <= 0.35 * h["losses_harvested"] + 1
    assert h["after_tax_irr"] > p["after_tax_irr"] and r.headline["value"] > 0
    years = r.tables["years"]
    assert years["harvests"].sum() > 0 and set(years["year"]) <= {2018, 2019, 2020}  # SPY falls from December 2018
    flat = run_method("taxloss", None, None, TaxSettings(years=5.9, short_rate=0.0, long_rate=0.0, wash_sale=False,
                                                         cost_bp=0.0), {"SPY": 0.8, "AGG": 0.2}, market=m)
    assert abs(flat.headline["value"]) < 1e-9  # no tax and no costs: harvesting changes nothing


# --------------------------------------------------------------------------- trading costs


def test_cost_term_cuts_turnover_and_costs(market):
    s = CostSettings(multiplier=10.0, sweep=(0.0, 2.0, 10.0), lookback_days=126, years=9)
    r = run_method("costs", None, None, s, market=market)
    sweep = r.tables["sweep"].set_index("multiplier")
    assert sweep.loc[10.0, "turnover_per_year"] < sweep.loc[0.0, "turnover_per_year"]
    assert sweep.loc[10.0, "cost_per_year"] < sweep.loc[0.0, "cost_per_year"]
    a, b = r.strategies["With the cost term (x10)"], r.strategies["Without the cost term"]
    assert a["cost_per_year"] < b["cost_per_year"] and r.gain["trials"] == 2
    assert rolling_cost_drag([None, 0.2, 0.4], 1.0, 10) == {"traded_per_year": pytest.approx(0.6),
                                                            "cost_per_year": pytest.approx(0.0006)}
    assert rolling_cost_drag([None], 1.0, 10) == {}


# --------------------------------------------------------------------------- decision-focused learning


def test_dfl_closed_form_minimises_the_decision_cost():
    from scipy.optimize import minimize

    rng = np.random.default_rng(2)
    n, p, t_count, gamma = 3, 4, 40, 3.0
    xs = [rng.normal(size=(n, p)) for _ in range(t_count)]
    covs = []
    for _ in range(t_count):
        a = rng.normal(size=(n, n))
        covs.append(a @ a.T / n + 0.1 * np.eye(n))
    ys = [x @ np.array([0.5, -0.2, 0.1, 0.3]) + rng.normal(0, 0.5, n) for x in xs]
    theta = fit(xs, ys, covs, 0.0)
    numeric = minimize(lambda th: sum(decision_cost(x @ th, y, c, gamma) for x, y, c in zip(xs, ys, covs)),
                       np.zeros(p), method="BFGS", options={"gtol": 1e-10}).x
    assert np.allclose(theta, numeric, atol=1e-5)
    assert np.allclose(fit(xs, ys, [np.eye(n)] * t_count, 0.0), fit(xs, ys, None, 0.0))  # identity: least squares
    assert np.linalg.norm(fit(xs, ys, covs, 10.0)) < np.linalg.norm(theta)  # the ridge shrinks


def test_dfl_run(market):
    r = run_method("dfl", None, None, make_settings("dfl", {"years": 9, "min_train_months": 24}), market=market)
    assert set(r.strategies) == {"Decision-focused", "Least squares", "Trailing mean", "Equal weight"}
    assert r.strategies["Decision-focused"]["decision_cost"] is not None
    assert len(r.tables["coefficients"]) == 3 * 3  # intercept and two trends per asset


# --------------------------------------------------------------------------- diversity weighting


def test_diversity_weights():
    mu = np.array([0.6, 0.3, 0.1])
    assert np.allclose(diversity_weights(mu, 1.0), mu)
    assert np.allclose(diversity_weights(mu, 0.0), 1 / 3)
    half = diversity_weights(mu, 0.5)
    assert half[0] < mu[0] and half[2] > mu[2] and half.sum() == pytest.approx(1.0)
    neg = diversity_weights(mu, -0.5)
    assert neg[2] > neg[1] > neg[0]  # below zero the smallest holding is the largest
    held = diversity_weights(np.array([0.6, 0.4, 0.0]), -0.5)  # an asset the benchmark does not hold stays out
    assert held[2] == 0 and held.sum() == pytest.approx(1.0) and held[1] > held[0]
    assert np.allclose(diversity_weights(np.array([0.6, 0.4, 0.0]), 0.0), [0.5, 0.5, 0.0])


def test_diversity_with_p_one_is_the_benchmark(market):
    r = run_method("diversity", None, None, DiversitySettings(p=1.0, grid=(), years=9), market=market)
    d = r.tables["decomposition"].iloc[0]
    assert abs(d["relative_log_return_per_year"]) < 1e-9 and d["turnover_per_year"] < 1e-6
    r = run_method("diversity", None, None, DiversitySettings(p=0.5, years=9), {"SPY": 0.6, "AGG": 0.3, "GLD": 0.1},
                   market=market)
    d = r.tables["decomposition"]
    assert np.allclose(d["relative_log_return_per_year"], d["generating_function_per_year"] + d["drift_per_year"])
    assert r.settings["benchmark"].startswith("the base portfolio") and r.gain["trials"] == 3


def test_diversity_with_market_caps(market):
    caps = {"SPY": 50.0, "AGG": 30.0, "GLD": 20.0}
    r = run_method("diversity", None, None, DiversitySettings(caps=caps, years=9), market=market)
    mu = r.extras["market_weights"]
    assert mu.iloc[-1].to_dict() == pytest.approx({"SPY": 0.5, "AGG": 0.3, "GLD": 0.2})
    with pytest.raises(InputError):
        run_method("diversity", None, None, DiversitySettings(caps={"SPY": 1.0}, years=9), market=market)


# --------------------------------------------------------------------------- signatures


def test_signature_shuffle_identity_and_levy_area():
    rng = np.random.default_rng(4)
    path = np.cumsum(rng.normal(size=(30, 3)), axis=0)
    s1, s2 = signature2(path)
    assert np.allclose(s1, path[-1] - path[0])
    assert np.allclose(s2 + s2.T, np.outer(s1, s1))
    square = np.array([[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]], dtype=float)  # anticlockwise, area 1
    _, a = signature2(square)
    assert 0.5 * (a[0, 1] - a[1, 0]) == pytest.approx(1.0)
    _, b = signature2(square[::-1])
    assert 0.5 * (b[0, 1] - b[1, 0]) == pytest.approx(-1.0)


def test_signatures_run(market):
    r = run_method("signatures", None, None, make_settings("signatures", {"years": 9, "min_train_months": 24}),
                   market=market)
    assert set(r.strategies) == {"Signature (levels 1 and 2)", "Move only (level 1)", "Base portfolio"}
    assert list(r.tables["coefficients"]["feature"]) == ["move", "time area", "convexity", "lead-lag area"]


# --------------------------------------------------------------------------- all together


def test_run_all_and_base_weights(tmp_path):
    from efrontier.pipeline import run

    ws = Workspace(tmp_path / "home", sources={"yahoo": FakeYahoo()})
    frontier = run(parse_config({"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.02, "frontier": {"points": 20},
                                 "period": {"start": "2021-01-01", "end": "2025-12-31"},
                                 "analysis": {"dro": {"enabled": False}}}), workspace=ws, write_outputs=False)
    weights, label = base_weights(frontier)
    assert sum(weights.values()) == pytest.approx(1.0) and min(weights.values()) >= 0
    assert label in ("maximum-DSR portfolio", "maximum-Sharpe portfolio", "minimum-variance portfolio")
    summary = run_all(frontier.config, ws, weights, {"regimes": make_settings("regimes", {"years": 9})}, END,
                      base_label=label, cash="fixed")
    assert list(summary.results) == list(ORDER) and not summary.errors
    data = json.loads(json.dumps(summary.to_dict(), allow_nan=False))
    assert data["base_portfolio"] == label and list(data["methods"]) == list(ORDER)
    assert all(math.isfinite(m["headline"]["value"]) for m in data["methods"].values())
    assert len(summary.lines()) == len(ORDER) and all(line.startswith(METHODS[k].title) for k, line in zip(ORDER, summary.lines()))
    with pytest.raises(InputError, match="not among the assets"):
        run_all(frontier.config, ws, {"QQQ": 1.0}, end=END)
    with pytest.raises(InputError, match="zero or more"):
        run_method("regimes", frontier.config, ws, weights={"SPY": -1.0, "AGG": 2.0}, end=END)


# --------------------------------------------------------------------------- CLI and API


def test_cli_methods(cli_env, capsys):  # noqa: F811 - fixture
    from efrontier import __version__
    from efrontier.cli import main

    assert main(["--home", "h", "methods", "costs", "SPY", "AGG", "GLD", "--years", "5", "--end", END.isoformat(),
                 "--rf", "0.02", "--set", "sweep=0,5", "--cost-bp", "20", "--out", "out"]) == 0
    out = capsys.readouterr().out
    assert "Trading costs (" in out and "Net growth over cost-blind rebalancing" in out
    stem = f"methods_costs_{END.isoformat()}_v{__version__}"
    assert sorted(p.name for p in (cli_env / "out").iterdir()) == [f"{stem}.csv", f"{stem}.json"]
    data = json.loads((cli_env / "out" / f"{stem}.json").read_text())
    assert data["settings"]["cost_bp"] == 20 and data["settings"]["sweep"] == [0.0, 5.0]
    assert data["risk_free_rate_source"] == "fixed 2.00%"
    assert main(["--home", "h", "methods", "all", "SPY", "AGG", "--end", END.isoformat(), "--rf", "0.02",
                 "--weights", "SPY=0.6,AGG=0.4", "--set", "regimes.train_years=4", "--set", "ridge=2", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert list(data["methods"]) == list(ORDER) and data["base_weights"] == {"SPY": 0.6, "AGG": 0.4}
    assert data["methods"]["dfl"]["settings"]["ridge"] == 2 and data["methods"]["signatures"]["settings"]["ridge"] == 2
    assert main(["--home", "h", "methods", "dfl", "SPY", "AGG", "--set", "penalty=3"]) == 1
    assert "no method run here has that setting" in capsys.readouterr().err
    assert main(["--home", "h", "methods", "regimes", "SPY", "AGG", "--weights", "SPY=half"]) == 1
    assert "not a number" in capsys.readouterr().err


def test_api_methods(workspace):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from efrontier.service import create_app

    c = TestClient(create_app(workspace))
    listed = c.get("/methods").json()["methods"]
    assert [m["key"] for m in listed] == list(ORDER)
    body = {"config": {"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.02}, "risk_free_rate": "fixed",
            "end": END.isoformat(), "settings": {"years": 6, "min_train_months": 24}}
    r = c.post("/methods/dfl", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["method"] == "dfl" and r.json()["risk_free_rate_source"] == "fixed 2.00%"
    r = c.post("/methods/all", json={**body, "settings": {"regimes": {"penalty": 25, "years": 8}},
                                     "weights": {"SPY": 0.5, "AGG": 0.5}})
    assert r.status_code == 200, r.text
    assert r.json()["methods"]["regimes"]["settings"]["penalty"] == 25 and r.json()["base_portfolio"] == "the weights given"
    assert c.post("/methods/nope", json=body).status_code == 404
    assert c.post("/methods/all", json={**body, "settings": {"bogus": {}}}).status_code == 422
    r = c.post("/methods/regimes", json={**body, "settings": {"penalty": -3}})
    assert r.status_code == 422 and "between" in r.json()["detail"]
    r = c.post("/methods/regimes", json={**body, "settings": {}, "weights": {"QQQ": 1}})
    assert r.status_code == 422 and "not among the assets" in r.json()["detail"]
