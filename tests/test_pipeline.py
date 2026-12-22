"""End to end: configs, asset resolution (registry, explicit, LLM), outputs, CLI and REST API."""

import json

import pandas as pd
import pytest
import yaml

from efrontier import __version__
from efrontier.cli import main
from efrontier.config import parse_config
from efrontier.errors import InputError, UnconfirmedAssetError, UnknownAssetError
from efrontier.pipeline import run
from test_llm import SUBMIT, ScriptedLLM, call, turn

PRICES_CONFIG = {
    "name": "test",
    "assets": ["SPY", "AGG", "gold", "BTC", "yahoo:SAP.DE"],
    "risk_free_rate": 0.04,
    "period": {"start": "2021-01-01", "end": "2026-11-30"},
    "estimation": {"frequency": "weekly", "covariance": "ledoit_wolf"},
    "constraints": {"bounds": {"BTC": [0, 0.2]}, "groups": [{"name": "equity", "assets": ["SPY", "SAP.DE"], "max": 0.6}]},
    "frontier": {"points": 40, "compare_unconstrained": True},
    "plot": {"random_portfolios": 300},
}

MOMENTS_CONFIG = {
    "name": "moments",
    "moments": {
        "assets": ["Bonds", "Stocks", "Gold"],
        "expected_returns": [0.03, 0.08, 0.05],
        "volatilities": [0.05, 0.18, 0.15],
        "correlation": [[1, 0.1, 0.2], [0.1, 1, 0.05], [0.2, 0.05, 1]],
    },
    "risk_free_rate": 0.02,
    "frontier": {"points": 30},
}


def test_config_validation():
    with pytest.raises(InputError, match="either 'assets'"):
        parse_config({"assets": ["SPY", "AGG"], "moments": MOMENTS_CONFIG["moments"]})
    with pytest.raises(InputError, match="API keys"):
        parse_config({"assets": ["SPY", "AGG"], "llm": {"api_key": "sk-ant-x"}})
    with pytest.raises(InputError, match="unknown_field"):
        parse_config({"assets": ["SPY", "AGG"], "unknown_field": 1})
    with pytest.raises(InputError, match="at least two"):
        parse_config({"assets": ["SPY"]})


def test_prices_run_writes_versioned_outputs(workspace, tmp_path):
    res = run(parse_config(PRICES_CONFIG), workspace=workspace, out_dir=tmp_path / "out")
    assert list(res.inputs.assets) == ["SPY", "AGG", "GLD", "BTC", "SAP.DE"]
    assert [a.how for a in res.assets] == ["registry", "registry", "registry", "registry", "explicit"]
    sap = res.assets[-1].spec
    assert sap.name == "SAP SE" and sap.currency == "EUR"
    assert any("from EUR to USD" in n for n in res.data_notes["SAP.DE"])
    for p in res.frontier.efficient + [res.frontier.tangency]:
        assert p.weights[3] <= 0.2 + 1e-7
        assert p.weights[0] + p.weights[4] <= 0.6 + 1e-7
    assert res.unconstrained is not None and res.unconstrained.engine == "analytic"
    tag = f"v{__version__}"
    names = sorted(p.name for p in res.outputs.values())
    assert names == sorted(f"{stem}_{tag}.{ext}" for stem, ext in [
        ("asset_inputs", "csv"), ("correlation", "csv"), ("frontier_points", "csv"), ("portfolios", "csv"),
        ("growth", "csv"), ("report", "json"), ("frontier", "html"), ("frontier", "png"), ("weights", "png"),
        ("risk", "png"), ("correlation", "png"), ("history", "png"), ("dsr", "png"), ("dro_path", "csv"),
        ("robust_frontier", "csv"), ("dro", "png"), ("robust_frontier", "png"),
    ])
    report = json.loads(res.outputs["report_json"].read_text())
    assert report["tool"]["version"] == __version__
    assert report["frontier"]["tangency"]["weights"]["BTC"] <= 0.2 + 1e-7
    assert report["estimation"]["frequency"] == "weekly"
    assert set(report["reference_portfolios"]) == {"equal_weight", "inverse_volatility", "risk_parity", "max_diversification"}
    labels = [a["label"] for a in report["portfolio_analytics"]]
    assert labels[:5] == ["Min variance (GMV)", "Max Sharpe", "Max DSR", "Wasserstein DRO", "Highest return"]
    assert "realised_cagr" in report["portfolio_analytics"][0]["in_sample_history"]
    assert 0 <= report["portfolio_analytics"][0]["deflated_sharpe"]["dsr"] <= 1
    dsr = report["deflated_sharpe"]
    assert dsr["available"] and dsr["benchmark"]["trials_from"] == "simulated"
    assert 1 <= dsr["benchmark"]["trials"] <= 25 and len(dsr["frontier"]) == len(res.frontier.efficient)
    assert dsr["benchmark"]["number_of_assets"] == 5 and dsr["benchmark"]["simulations"] == 200
    best = dsr["best"]["weights"]
    assert best["BTC"] <= 0.2 + 1e-7 and best["SPY"] + best["SAP.DE"] <= 0.6 + 1e-7  # the run's limits hold
    assert dsr["best"]["dsr"] >= max(p["dsr"] for p in dsr["frontier"]) - 1e-9
    dro = report["wasserstein_dro"]
    assert dro["available"] and dro["radius_from"] == "cross-validation" and len(dro["cross_validation"]["fold_radii"]) == 5
    held = dro["portfolio"]["weights"]
    assert held["BTC"] <= 0.2 + 1e-7 and held["SPY"] + held["SAP.DE"] <= 0.6 + 1e-7  # the run's limits hold here too
    costs = [a["worst_case"]["worst_case_cost_period"] for a in report["portfolio_analytics"]]
    assert dro["portfolio"]["worst_case_cost_period"] <= min(costs) + 1e-9
    assert set(report["asset_statistics"]) == {"SPY", "AGG", "GLD", "BTC", "SAP.DE"}
    html = res.outputs["report_html"].read_text()
    assert "Plotly" in html and "SAP SE" in html and "Key portfolios" in html and "Correlation matrix" in html
    assert "Deflated Sharpe ratio" in html and "Wasserstein DRO (minimax)" in html
    assert res.outputs["frontier_png"].stat().st_size > 20_000
    points = res.outputs["frontier_csv"].read_text().splitlines()[0]
    assert "w_SPY" in points and "rc_SPY" in points and ",dsr" in points


def test_moments_run(tmp_path):
    res = run(parse_config(MOMENTS_CONFIG), out_dir=tmp_path)
    assert res.frontier.engine == "qp" and res.estimation is None
    assert res.frontier.tangency is not None
    assert res.report()["run"]["mode"] == "moments"
    assert res.dsr is None and "price history" in res.report()["deflated_sharpe"]["reason"]
    assert not any("deflated" in w for w in res.warnings)  # expected for direct inputs, so no warning
    assert res.dro is None and "price history" in res.report()["wasserstein_dro"]["reason"]
    assert not any("Wasserstein" in w for w in res.warnings)


def test_unknown_asset_without_llm(workspace, monkeypatch):
    for var in ("EFRONTIER_LLM_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    cfg = parse_config({"assets": ["SPY", "Tesla"]})
    with pytest.raises(UnknownAssetError, match="Tesla"):
        run(cfg, workspace=workspace, write_outputs=False)


def _tesla_llm():
    return ScriptedLLM([
        turn(call(1, "search_instruments", query="Tesla")),
        turn(call(2, "probe_price_history", provider="yahoo", symbol="TSLA")),
        turn(call(3, "submit_asset", **SUBMIT)),
    ])


def test_llm_resolution_needs_acceptance(workspace):
    cfg = parse_config({"assets": ["SPY", "Tesla"], "frontier": {"points": 20}})
    with pytest.raises(UnconfirmedAssetError) as err:
        run(cfg, workspace=workspace, llm=_tesla_llm(), write_outputs=False)
    assert err.value.proposal.spec.symbol == "TSLA"
    assert workspace.registry.get("TSLA") is None
    res = run(cfg, workspace=workspace, llm=_tesla_llm(), confirm=lambda r: True, write_outputs=False)
    assert res.assets[1].how == "llm" and res.assets[1].spec.key == "TSLA"
    assert workspace.registry.get("tesla").origin == "llm"  # stored, findable by the original text
    # second run: found in the registry, the LLM is not consulted
    res2 = run(cfg, workspace=workspace, llm=ScriptedLLM([]), write_outputs=False)
    assert res2.assets[1].how == "registry"


def test_llm_auto_accept_respects_threshold(workspace):
    cfg = parse_config({"assets": ["SPY", "Tesla"], "llm": {"auto_accept": True, "min_confidence": 0.95}})
    with pytest.raises(UnconfirmedAssetError):  # 0.93 < 0.95 and nobody to ask
        run(cfg, workspace=workspace, llm=_tesla_llm(), write_outputs=False)
    cfg = parse_config({"assets": ["SPY", "Tesla"], "llm": {"auto_accept": True, "min_confidence": 0.9}})
    res = run(cfg, workspace=workspace, llm=_tesla_llm(), write_outputs=False)
    assert res.assets[1].spec.key == "TSLA"


# --------------------------------------------------------------------------- CLI


@pytest.fixture
def cli_env(tmp_path, monkeypatch, fake_yahoo):
    import efrontier.pipeline as pipeline

    monkeypatch.setattr(pipeline, "default_sources", lambda base_dir=None: {"yahoo": fake_yahoo})
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_cli_moments_config(cli_env, capsys):
    path = cli_env / "m.yaml"
    path.write_text(yaml.safe_dump(MOMENTS_CONFIG))
    assert main(["run", str(path), "--out", "out", "--no-html"]) == 0
    out = capsys.readouterr().out
    assert "GMV" in out and "Max Sharpe" in out
    assert list((cli_env / "out").glob(f"moments_*/frontier_v{__version__}.png"))
    assert not list((cli_env / "out").glob("moments_*/history_*.png"))  # no price history


def test_cli_frontier_and_assets(cli_env, capsys):
    assert main(["--home", "h", "frontier", "SPY", "AGG", "GLD", "--rf", "0.03", "--max-weight", "0.6",
                 "--frequency", "weekly", "--no-png", "--no-html", "--start", "2022-01-01"]) == 0
    assert "Efficient frontier" in capsys.readouterr().out
    assert main(["--home", "h", "assets", "add-manual", "TSLA", "--provider", "yahoo", "--symbol", "TSLA",
                 "--name", "Tesla", "--class", "equity"]) == 0
    capsys.readouterr()
    assert main(["--home", "h", "assets", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert any(e["key"] == "TSLA" and e["origin"] == "user" for e in listed)
    assert main(["--home", "h", "assets", "show", "TSLA"]) == 0
    shown = capsys.readouterr().out
    assert '"symbol": "TSLA"' in shown and '"currency": "USD"' in shown
    assert main(["--home", "h", "assets", "remove", "TSLA"]) == 0
    assert main(["--home", "h", "assets", "show", "TSLA"]) == 1
    assert main(["--home", "h", "fetch", "yahoo:SAP.DE"]) == 0
    assert '"currency": "EUR"' in capsys.readouterr().out
    assert main(["example"]) == 0
    assert parse_config(yaml.safe_load(capsys.readouterr().out)).name == "example"


def test_cli_own_data_commands(cli_env, capsys):
    from efrontier.data.manual import template_csv

    assert main(["--home", "h", "assets", "template", "--values", "returns_pct"]) == 0
    assert capsys.readouterr().out == template_csv("returns_pct")
    rows = ["date;nav"] + [f"{d.strftime('%d/%m/%Y')};{100 * 1.01 ** i:.2f}".replace(".", ",")
                           for i, d in enumerate(pd.date_range("2021-01-31", periods=40, freq="ME"))]
    (cli_env / "fund.csv").write_text("\n".join(rows))
    assert main(["--home", "h", "assets", "import", "MYFUND", "fund.csv", "--name", "My fund", "--day-first"]) == 0
    out = capsys.readouterr().out
    assert "added MYFUND" in out and "40 monthly values" in out
    assert main(["--home", "h", "assets", "import", "MYFUND", "fund.csv"]) == 1  # key taken
    assert "already used" in capsys.readouterr().err
    assert main(["--home", "h", "assets", "export", "--out", "bundle.json"]) == 0
    assert main(["--home", "h", "assets", "remove", "MYFUND"]) == 0
    assert main(["--home", "h", "assets", "import-bundle", "bundle.json"]) == 0
    assert "imported 1 assets: MYFUND" in capsys.readouterr().out
    assert main(["--home", "h", "frontier", "SPY", "AGG", "MYFUND", "--frequency", "auto", "--no-png", "--no-html",
                 "--start", "2021-01-01", "--end", "2024-04-30"]) == 0
    assert "MYFUND" in capsys.readouterr().out


def test_cli_reports_errors(cli_env, capsys):
    assert main(["--home", "h", "frontier", "SPY", "NOT-A-REAL-THING-XYZ"]) == 1
    assert "error:" in capsys.readouterr().err


# --------------------------------------------------------------------------- REST API


@pytest.fixture
def client(workspace):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from efrontier.service import create_app

    return TestClient(create_app(workspace))


def test_api_frontier_json_html_png(client):
    r = client.get("/health")
    assert r.json()["version"] == __version__
    cfg = dict(PRICES_CONFIG, frontier={"points": 25})
    r = client.post("/frontier", json=cfg)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["frontier"]["engine"] == "qp" and len(body["frontier"]["efficient"]) == 25
    r = client.post("/frontier?format=html", json=MOMENTS_CONFIG)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    r = client.post("/frontier?format=png", json=MOMENTS_CONFIG)
    assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    r = client.post("/frontier?format=png&chart=correlation&dark=true", json=MOMENTS_CONFIG)
    assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    r = client.post("/frontier?format=png&chart=history", json=MOMENTS_CONFIG)
    assert r.status_code == 422  # direct inputs have no history
    r = client.post("/frontier?format=png&chart=nonsense", json=MOMENTS_CONFIG)
    assert r.status_code == 422


def test_api_own_data_and_bundles(client):
    import base64
    import io

    csv = "date,close\n" + "\n".join(f"{d.date()},{100 + i}" for i, d in
                                       enumerate(pd.date_range("2021-01-31", periods=36, freq="ME")))
    r = client.post("/assets/manual", json={"key": "MYFUND", "name": "My fund", "csv": csv, "currency": "USD"})
    assert r.status_code == 201, r.text
    assert r.json()["summary"]["frequency"] == "monthly" and r.json()["asset"]["provider"] == "manual"
    r = client.get("/assets/MYFUND/series")
    assert r.status_code == 200 and len(r.json()["values"]) == 36
    assert client.post("/assets/manual", json={"key": "MYFUND", "csv": csv}).status_code == 422  # taken
    assert client.post("/assets/manual", json={"key": "X"}).status_code == 422  # no payload
    pytest.importorskip("openpyxl")
    buf = io.BytesIO()
    pd.DataFrame({"Date": pd.date_range("2021-01-31", periods=36, freq="ME"), "NAV": range(100, 136)}).to_excel(
        buf, index=False)
    r = client.post("/assets/manual", json={"key": "XL", "file_base64": base64.b64encode(buf.getvalue()).decode(),
                                            "filename": "nav.xlsx"})
    assert r.status_code == 201, r.text
    assert client.get("/templates/returns_pct").text.startswith("# efrontier template")
    assert client.get("/templates/nope").status_code == 404
    bundle = client.get("/bundle").json()
    assert {a["key"] for a in bundle["assets"]} == {"MYFUND", "XL"}
    assert client.delete("/assets/MYFUND").status_code == 200
    assert client.post("/bundle", json=bundle).json() == {"imported": ["MYFUND", "XL"]}
    r = client.post("/frontier", json={"assets": ["SPY", "AGG", "MYFUND"], "estimation": {"frequency": "auto"},
                                       "period": {"start": "2021-01-01", "end": "2024-01-31"}})
    assert r.status_code == 200, r.text
    assert r.json()["estimation"]["frequency"] == "monthly"


def test_api_errors_and_assets(client, monkeypatch):
    for var in ("EFRONTIER_LLM_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    r = client.post("/frontier", json={"assets": ["SPY", "Tesla"]})
    assert r.status_code == 422 and r.json()["error"] == "UnknownAssetError"
    r = client.post("/frontier", json={"assets": ["SPY"], "x": 1})
    assert r.status_code == 422
    r = client.post("/assets/resolve", json={"query": "Tesla"})
    assert r.status_code == 400
    r = client.post("/assets", json={"key": "TSLA", "name": "Tesla", "provider": "yahoo", "symbol": "TSLA"})
    assert r.status_code == 201 and r.json()["currency"] == "USD"
    assert client.get("/assets/TSLA").json()["symbol"] == "TSLA"
    assert client.delete("/assets/TSLA").status_code == 200
    assert client.get("/assets/TSLA").status_code == 404


def test_api_token(client, monkeypatch):
    monkeypatch.setenv("EFRONTIER_API_TOKEN", "s3cret")
    assert client.get("/assets").status_code == 401
    assert client.get("/assets", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert client.get("/health").status_code == 200


def test_api_conflict_carries_proposal(workspace, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    import efrontier.service as service

    monkeypatch.setattr(service, "make_provider", lambda *a, **k: _tesla_llm())
    c = TestClient(service.create_app(workspace))
    r = c.post("/frontier", json={"assets": ["SPY", "Tesla"]}, headers={"X-LLM-API-Key": "sk-ant-test"})
    assert r.status_code == 409
    proposal = r.json()["proposal"]
    assert proposal["spec"]["symbol"] == "TSLA"
    assert c.post("/assets", json=proposal["spec"]).status_code == 201
    assert c.post("/frontier", json={"assets": ["SPY", "Tesla"], "frontier": {"points": 20}}).status_code == 200


def test_direct_inputs_flag_a_riskless_mix(workspace):
    from efrontier.config import parse_config
    from efrontier.pipeline import run

    raw = {"name": "deg", "moments": {"assets": ["A", "B", "C"], "expected_returns": [0.05, 0.06, 0.07],
                                      "volatilities": [0.1, 0.1, 0.2],
                                      "correlation": [[1, 1, 0.2], [1, 1, 0.2], [0.2, 0.2, 1]]},
           "frontier": {"points": 20}}
    res = run(parse_config(raw), workspace=workspace, write_outputs=False)
    assert any("correlation of 1.0000" in w for w in res.warnings)
    assert any("singular" in w for w in res.warnings)

    refs = ["equal_weight", "inverse_volatility", "risk_parity", "max_diversification"]
    # A perfect hedge: 2/3 A + 1/3 B has no risk and earns 5.33%, above the 2% risk-free rate.
    hedge = {"name": "hedge", "risk_free_rate": 0.02, "frontier": {"points": 20},
             "analysis": {"reference_portfolios": refs},
             "moments": {"assets": ["A", "B", "C"], "expected_returns": [0.05, 0.06, 0.07],
                         "volatilities": [0.1, 0.2, 0.15], "correlation": [[1, -1, 0], [-1, 1, 0], [0, 0, 1]]}}
    res = run(parse_config(hedge), workspace=workspace, write_outputs=False)
    assert any("correlation of -1.0000" in w and "almost riskless" in w for w in res.warnings)
    assert res.frontier.tangency is None
    assert any("no tangency portfolio" in w for w in res.warnings)
    # one reference that cannot be built no longer takes the others with it
    assert {"equal_weight", "inverse_volatility"} <= set(res.references)
    assert any(w.startswith("Max diversification reference portfolio skipped") for w in res.warnings)

    cash = {"name": "cash", "risk_free_rate": 0.02, "frontier": {"points": 20},
            "analysis": {"reference_portfolios": refs},
            "moments": {"assets": ["CASH", "B", "C"], "expected_returns": [0.02, 0.06, 0.07],
                        "volatilities": [0.0, 0.2, 0.15]}}
    res = run(parse_config(cash), workspace=workspace, write_outputs=False)
    assert any("CASH has zero volatility" in w for w in res.warnings)
    assert res.frontier.tangency is not None and res.frontier.tangency.volatility > 0.05  # cash earns only the risk-free rate
    assert "equal_weight" in res.references and "inverse_volatility" not in res.references

    plain = {"name": "plain", "moments": {"assets": ["A", "B", "C"], "expected_returns": [0.05, 0.06, 0.07],
                                          "volatilities": [0.1, 0.2, 0.15],
                                          "correlation": [[1, 0.3, 0.1], [0.3, 1, 0.2], [0.1, 0.2, 1]]},
             "frontier": {"points": 20}}
    res = run(parse_config(plain), workspace=workspace, write_outputs=False)
    assert not [w for w in res.warnings if "correlation of" in w or "singular" in w or "zero volatility" in w]
