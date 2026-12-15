"""Deflated Sharpe ratio: the paper's numbers, the statistics, the search and its place in a run."""

from __future__ import annotations

import json
import math

import numpy as np
import pytest
import yaml

from efrontier import MarketInputs, __version__
from efrontier import dsr
from efrontier.cli import main
from efrontier.config import parse_config
from efrontier.errors import InputError
from efrontier.model import Constraints, GroupConstraint
from efrontier.optimize import compute_frontier
from efrontier.pipeline import run
from efrontier.plotting import (
    Marked,
    chart_data,
    dsr_plotly,
    dsr_png,
    frontier_plotly,
    marked_portfolios,
    merge_coincident,
)

@pytest.fixture
def cli_env(tmp_path, monkeypatch, fake_yahoo):
    import efrontier.pipeline as pipeline

    monkeypatch.setattr(pipeline, "default_sources", lambda base_dir=None: {"yahoo": fake_yahoo})
    monkeypatch.chdir(tmp_path)
    return tmp_path


# The worked example in Bailey and López de Prado (2014): the best of N trials has an annualised
# Sharpe ratio of 2.5 over five years of daily returns (250 a year), skewness -3, kurtosis 10, and
# the trials' annualised Sharpe ratios have variance 1/2.
PAPER = {"sr": 2.5 / math.sqrt(250), "T": 1250, "skew": -3.0, "kurt": 10.0, "V": 0.5 / 250}


def paper_dsr(n: float, skew: float = -3.0, kurt: float = 10.0) -> float:
    sr0 = math.sqrt(PAPER["V"]) * dsr.expected_max_closed_form(n)
    return float(dsr.psr(PAPER["sr"], sr0, PAPER["T"], skew, kurt))


def test_paper_example_with_its_closed_form():
    assert paper_dsr(100) == pytest.approx(0.9004, abs=5e-5)  # "about 90%": not significant at 95%
    assert paper_dsr(46) == pytest.approx(0.9505, abs=5e-5)  # the largest N that still passes
    assert paper_dsr(88, skew=0.0, kurt=3.0) == pytest.approx(0.9505, abs=5e-5)  # normal returns pass up to 88


def test_expected_max_is_exact_where_the_closed_form_is_not():
    assert dsr.expected_max(1) == 0.0
    assert dsr.expected_max(2) == pytest.approx(1 / math.sqrt(math.pi), abs=1e-9)
    assert dsr.expected_max(3) == pytest.approx(3 / (2 * math.sqrt(math.pi)), abs=1e-9)
    assert dsr.expected_max(100) == pytest.approx(2.50759, abs=1e-5)
    assert dsr.expected_max(100) == pytest.approx(dsr.expected_max_closed_form(100), rel=0.01)
    assert dsr.expected_max(1.1) > 0 > dsr.expected_max_closed_form(1.1)  # the approximation breaks near N = 1
    values = [dsr.expected_max(n) for n in (1, 1.5, 3, 10, 1e3, 1e6, 1e9)]
    assert values == sorted(values) and values[-1] < 6.2
    rng = np.random.default_rng(7)
    assert dsr.expected_max(5) == pytest.approx(rng.standard_normal((200_000, 5)).max(axis=1).mean(), abs=0.01)
    with pytest.raises(InputError):
        dsr.expected_max(0.5)


def test_psr_and_moments():
    assert float(dsr.psr(0.1, 0.1, 500, -1.0, 6.0)) == pytest.approx(0.5)
    rng = np.random.default_rng(3)
    x = rng.standard_normal((20_000, 2)) * [0.01, 0.02] + [0.001, -0.002]
    sr, g3, g4 = dsr.sample_moments(x, rf=0.0005)
    assert sr[0] == pytest.approx((0.001 - 0.0005) / 0.01, abs=0.02)
    assert np.allclose(g3, 0, atol=0.06) and np.allclose(g4, 3, atol=0.12)
    flat = dsr.sample_moments(np.ones((50, 1)))
    assert all(np.isnan(v[0]) for v in flat)


def test_effective_trials_counts_independent_assets():
    rng = np.random.default_rng(11)
    assert dsr.effective_trials(rng.standard_normal((50_000, 6))) == pytest.approx(6, abs=0.05)
    f = rng.standard_normal((50_000, 1))
    assert dsr.effective_trials(np.hstack([f, 2 * f, -f])) == pytest.approx(1)
    rho, k = 0.5, 8  # equicorrelated: k / (1 + (k - 1) rho^2)
    x = math.sqrt(rho) * f + math.sqrt(1 - rho) * rng.standard_normal((50_000, k))
    assert dsr.effective_trials(x) == pytest.approx(k / (1 + (k - 1) * rho**2), rel=0.03)
    with_cash = np.hstack([rng.standard_normal((500, 2)), np.zeros((500, 1))])  # no variance: not a trial
    assert dsr.effective_trials(with_cash) == pytest.approx(2, abs=0.2)


def _returns(t=1500, n=5, seed=2, drift=0.0008):
    rng = np.random.default_rng(seed)
    mu = rng.uniform(0.0, drift, n)
    shocks = rng.standard_t(4, size=(t, n)) * 0.01
    common = rng.standard_normal((t, 1)) * 0.006
    return mu + shocks + common


def test_gradient_matches_finite_differences():
    r = _returns()
    bench = dsr.make_benchmark(r, 252, 0.02, dsr.DSRSettings(sr0_from="assets"))
    f = dsr.ZScore(r, bench)
    w = np.random.default_rng(0).dirichlet(np.ones(5))
    z, g = f.value_and_grad(w)
    eps = 1e-6
    num = np.array([(f.value_and_grad(w + eps * e)[0] - f.value_and_grad(w - eps * e)[0]) / (2 * eps) for e in np.eye(5)])
    assert np.allclose(g, num, atol=1e-6)
    assert dsr.score(w, r, bench)[0].z == pytest.approx(z)


def test_benchmark_sources_and_overrides():
    r = _returns()
    b = dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings(sr0_from="effective_assets"))
    assert b.trials_from == "effective assets" and 1 < b.trials < 5 and b.trials == b.effective_assets
    assert b.variance == pytest.approx(1 / (len(r) - 1)) and b.variance_from == "no skill"
    assert b.sr0 == pytest.approx(dsr.expected_max(b.trials) / math.sqrt(len(r) - 1))
    a = dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings(sr0_from="assets"))
    assert a.trials == 5 == a.number_of_assets and a.trials_text() == "N = 5 assets"
    with pytest.raises(InputError):  # the simulation runs the search, so it needs its limits
        dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings())
    mine = dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings(trials=40, trials_variance=0.5, confidence=0.9))
    assert mine.trials == 40 and mine.trials_from == "setting" and mine.variance_from == "setting"
    assert mine.sr0_annual == pytest.approx(math.sqrt(0.5) * dsr.expected_max(40))
    assert "your setting" in mine.trials_text()
    with pytest.raises(InputError):
        dsr.make_benchmark(r[:5], 252, 0.0, dsr.DSRSettings())
    for bad in ({"trials": 0.5}, {"trials_variance": -1.0}, {"confidence": 0.4}, {"search": "everything"},
                {"sr0_from": "guess"}, {"simulations": 5}):
        with pytest.raises(InputError):
            dsr.DSRSettings(**bad)


def test_years_needed_is_where_the_dsr_reaches_the_confidence():
    r = _returns()
    bench = dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings(sr0_from="assets"))
    w = np.full(5, 0.2)
    s = dsr.score(w, r, bench)[0]
    assert s.sharpe > 0 and s.needed is not None
    t = s.needed
    sr0 = bench.expected_max / math.sqrt(t - 1)  # with V = 1/(T-1), SR0 shrinks as T grows
    assert float(dsr.psr(s.sharpe, sr0, t, s.skewness, s.kurtosis)) == pytest.approx(0.95, abs=1e-9)
    fixed = dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings(sr0_from="assets", trials_variance=0.05))
    s2 = dsr.score(w, r, fixed)[0]
    if s2.needed is not None:
        assert float(dsr.psr(s2.sharpe, fixed.sr0, s2.needed, s2.skewness, s2.kurtosis)) == pytest.approx(0.95, abs=1e-9)
    losing = dsr.score(np.eye(5)[int(np.argmin(r.mean(axis=0)))], r - 0.002, bench)[0]
    assert losing.needed is None and losing.needed_years is None


def test_simulated_sr0_follows_the_search():
    rng = np.random.default_rng(9)
    r = rng.standard_normal((750, 6)) * 0.01 + 0.0003
    names = tuple(f"A{i}" for i in range(6))
    free = Constraints.long_only(names)
    b = dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings(), free)
    assert b.trials_from == "simulated" and b.simulations == 200 and 0 < b.sr0_se < b.sr0
    assert b.expected_max == pytest.approx(b.sr0 * math.sqrt(len(r) - 1))
    assert dsr.expected_max(b.trials) == pytest.approx(b.expected_max, rel=1e-6)  # the implied N
    assert 2 < b.trials < 40 and "implied N" in b.trials_text()
    again = dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings(), free)
    assert again.sr0 == b.sr0  # a fixed seed: the same data give the same SR0
    # A narrower search finds less without skill: three assets, or a 25% cap, or one fixed mix.
    three = dsr.make_benchmark(r[:, :3], 252, 0.0, dsr.DSRSettings(), Constraints.long_only(names[:3]))
    capped = dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings(), Constraints.long_only(names, max_weight=0.25))
    fixed = Constraints(names, np.full(6, 1 / 6), np.full(6, 1 / 6))
    one = dsr.make_benchmark(r, 252, 0.0, dsr.DSRSettings(), fixed)
    assert three.sr0 < b.sr0 and capped.sr0 < b.sr0
    assert abs(one.sr0) < 4 * one.sr0_se and one.trials < 1.5


def test_implied_trials_inverts_the_expected_maximum():
    for n in (1.5, 4, 37, 5000):
        assert dsr.implied_trials(dsr.expected_max(n)) == pytest.approx(n, rel=1e-6)
    assert dsr.implied_trials(0.0) == 1.0 and dsr.implied_trials(-0.3) == 1.0


def _frontier(r, constraints=None, rf=0.0, ppy=252):
    inputs = MarketInputs(tuple(f"A{i}" for i in range(r.shape[1])), r.mean(axis=0) * ppy,
                          np.cov(r, rowvar=False) * ppy)
    return inputs, compute_frontier(inputs, constraints, risk_free_rate=rf, n_points=60)


def test_search_beats_or_matches_the_frontier_within_the_limits():
    r = _returns()
    limits = Constraints(tuple(f"A{i}" for i in range(5)), np.zeros(5), np.full(5, 0.45),
                         (GroupConstraint("first two", ("A0", "A1"), max=0.5),))
    inputs, f = _frontier(r, limits, rf=0.01)
    out = dsr.compute(r, inputs, f, 252, 0.01)
    w = out.best.weights
    assert limits.max_violation(w) <= 1e-7 and w[0] + w[1] <= 0.5 + 1e-7
    assert out.stats.z >= max(s.z for s in out.frontier) - 1e-9
    assert out.best.label == "Max DSR" and out.found_by in ("search", "frontier")
    # With historical means the best mix sits next to the tangency portfolio.
    assert np.max(np.abs(w - f.tangency.weights)) < 0.05
    assert out.evaluate(f.tangency.weights).dsr <= out.stats.dsr + 1e-12
    only = dsr.compute(r, inputs, f, 252, 0.01, dsr.DSRSettings(search="frontier"))
    assert only.found_by == "frontier" and np.allclose(only.best.weights, f.efficient[only.frontier_best].weights)


def test_search_leaves_a_frontier_built_from_other_returns():
    # Only A0 earned anything over the window, while the views expect A0 to do worst: the frontier
    # holds at most the GMV's share of A0, and the best realised mix lies off it.
    rng = np.random.default_rng(4)
    r = rng.standard_normal((1500, 4)) * 0.01
    r = r - r.mean(axis=0) + np.array([0.0006, 0.0, 0.0, 0.0])
    inputs = MarketInputs(("A0", "A1", "A2", "A3"), np.array([-0.05, 0.02, 0.04, 0.06]), np.cov(r, rowvar=False) * 252)
    f = compute_frontier(inputs, Constraints.long_only(inputs.assets), risk_free_rate=0.0, n_points=60)
    out = dsr.compute(r, inputs, f, 252, 0.0)
    assert out.found_by == "search" and out.stats.dsr > out.frontier[out.frontier_best].dsr + 0.2
    assert out.best.weights[0] > 0.9 > max(p.weights[0] for p in f.efficient)
    assert out.notes and "off the frontier" in out.notes[0]


def test_unlimited_shorts_fall_back_to_the_frontier():
    r = _returns(seed=5)
    inputs, f = _frontier(r, Constraints.unconstrained(tuple(f"A{i}" for i in range(5))), rf=0.6)  # rf above every mean
    out = dsr.compute(r, inputs, f, 252, 0.6)
    assert out.found_by == "frontier" and any("no position limits" in n for n in out.notes)


def test_charts_mark_the_best_dsr(workspace, tmp_path):
    cfg = parse_config({"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.02, "frontier": {"points": 40},
                        "period": {"start": "2021-01-01", "end": "2025-12-31"}, "estimation": {"frequency": "weekly"}})
    res = run(cfg, workspace=workspace, write_outputs=False)
    data = chart_data(res)
    marked = marked_portfolios(data)
    best = next(m for m in marked if m.role == "max_dsr")
    assert best.short() == f"Max DSR {dsr.probability(res.dsr.stats.dsr)}"
    fig = frontier_plotly(data)
    trace = next(t for t in fig.data if t.name == "Max DSR")
    assert trace.marker.symbol == "circle-open" and "DSR" in trace.customdata[0]
    frontier_trace = fig.data[fig.layout.meta["frontier_curve"]]
    assert all("DSR" in t for t in frontier_trace.text)
    fig2 = dsr_plotly(data)
    names = [t.name for t in fig2.data]
    assert names[:3] == ["95% confidence", "PSR(0), no deflation", "Deflated Sharpe ratio"] and "Max DSR" in names
    assert dsr_png(data, tmp_path / "dsr.png") is True and (tmp_path / "dsr.png").stat().st_size > 20_000
    data.dsr = None
    assert dsr_plotly(data) is None and dsr_png(data, tmp_path / "none.png") is False
    assert all(m.role != "max_dsr" for m in marked_portfolios(data))


def test_coincident_max_dsr_folds_into_max_sharpe():
    from efrontier.model import Portfolio

    p = Portfolio(np.array([0.5, 0.5]), 0.08, 0.12, 0.5, "x")
    merged = merge_coincident([Marked("tangency", "Max Sharpe", p), Marked("max_dsr", "Max DSR", p, short_text="Max DSR 97.0%")])
    assert len(merged) == 1 and merged[0].name == "Max Sharpe = Max DSR"
    assert merged[0].short() == "Max Sharpe 0.50 = Max DSR 97.0%"


def test_run_settings_cli_flags_and_api(workspace, cli_env, capsys):
    base = {"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.02, "frontier": {"points": 30},
            "period": {"start": "2021-01-01", "end": "2025-12-31"}}
    off = run(parse_config({**base, "analysis": {"dsr": {"enabled": False}}}), workspace=workspace, write_outputs=False)
    assert off.dsr is None and "Max DSR" not in off.key_portfolios() and not off.warnings
    mine = run(parse_config({**base, "analysis": {"dsr": {"trials": 25, "confidence": 0.9, "search": "frontier",
                                                          "trials_variance": 0.5}}}),
               workspace=workspace, write_outputs=False)
    assert mine.dsr.benchmark.trials == 25 and mine.dsr.found_by == "frontier"
    assert mine.dsr.benchmark.sr0_annual == pytest.approx(math.sqrt(0.5) * dsr.expected_max(25))
    sim = run(parse_config({**base, "analysis": {"dsr": {"trials_variance": 0.5, "simulations": 50}}}),
              workspace=workspace, write_outputs=False)
    assert sim.dsr.benchmark.trials_from == "simulated" and sim.dsr.benchmark.simulations == 50
    assert any("used only when SR0 comes from a number of trials" in n for n in sim.dsr.notes)
    assert "Max DSR" in mine.key_portfolios() and mine.analytics()[0].dsr["dsr"] is not None
    with pytest.raises(InputError):
        parse_config({**base, "analysis": {"dsr": {"trials": 0}}})
    path = cli_env / "c.yaml"
    path.write_text(yaml.safe_dump(base))
    assert main(["run", str(path), "--out", "out", "--no-png", "--no-html", "--dsr-trials", "12", "--dsr-confidence",
                 "0.9"]) == 0
    out = capsys.readouterr().out
    assert "Max DSR:" in out and "Deflated Sharpe ratio: Max DSR" in out and "N = 12 (your setting)" in out
    assert main(["run", str(path), "--out", "out", "--no-png", "--no-html", "--dsr-sr0", "assets"]) == 0
    assert "N = 3 assets" in capsys.readouterr().out
    assert main(["run", str(path), "--out", "out", "--no-png", "--no-html", "--no-dsr", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["deflated_sharpe"]["available"] is False and report["tool"]["version"] == __version__


def test_api_dsr_chart(workspace):
    from fastapi.testclient import TestClient

    from efrontier.service import create_app

    client = TestClient(create_app(workspace))
    cfg = {"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.02, "frontier": {"points": 25},
           "period": {"start": "2021-01-01", "end": "2025-12-31"}}
    r = client.post("/frontier?format=png&chart=dsr", json=cfg)
    assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    body = client.post("/frontier", json=cfg).json()
    assert body["deflated_sharpe"]["best"]["dsr"] > 0
    moments = {"moments": {"assets": ["A", "B"], "expected_returns": [0.05, 0.08], "volatilities": [0.1, 0.2]}}
    r = client.post("/frontier?format=png&chart=dsr", json=moments)
    assert r.status_code == 422 and "price history" in r.json()["detail"]


def test_probability_never_rounds_up_to_the_threshold():
    assert dsr.probability(0.9496) == "94.9%" and dsr.probability(0.95) == "95.0%"
    assert dsr.probability(1.0) == "100.0%" and dsr.probability(None) == "n/a"
