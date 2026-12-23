"""Web app (Streamlit), offline: every page, adding your own data, and the public-mode key rule."""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from conftest import FakeYahoo, unexplained  # noqa: E402
from efrontier import __version__  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ENTRY = str(ROOT / "streamlit_app.py")


@pytest.fixture
def app(monkeypatch, tmp_path):
    import efrontier.webapp.state as state

    monkeypatch.setattr(state, "SOURCE_FACTORY", lambda: {"yahoo": FakeYahoo()})
    monkeypatch.setattr(state, "PUBLIC", True)
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))  # the shared market-data cache
    at = AppTest.from_file(ENTRY, default_timeout=180)
    at.run()
    assert not at.exception, at.exception
    return at


def _button(at, label):
    found = [b for b in at.button if b.label == label]
    assert found, f"no button '{label}' in {[b.label for b in at.button]}"
    return found[0]


def _ok(at, own=("Mine", "Point", "A", "B", "EUFUND")):
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]
    assert unexplained(at, own) == []  # every phrase on the page has its place in the glossary


def test_frontier_page(app):
    at = app
    assert at.title[0].value == "Efficient frontier"
    assert at.multiselect(key="assets").value == ["SPY", "AGG", "GLD", "BTC"]
    _button(at, "Compute frontier").click().run()
    _ok(at)
    labels = [m.label for m in at.metric]
    assert labels[:6] == ["GMV volatility", "Max Sharpe ratio", "Max DSR", "DRO worst-case return", "Highest return",
                          "Returns used"]
    assert [t.label for t in at.tabs][:4] == ["Frontier", "Deflated Sharpe", "Wasserstein DRO", "Allocation"]
    assert len(at.get("plotly_chart")) >= 1


def test_every_results_tab_renders(tmp_path, monkeypatch):
    """Render each tab's content directly, since a test cannot click tabs."""
    script = tmp_path / "tabs_app.py"
    script.write_text(f'''
import sys
sys.path.insert(0, {str(ROOT / "src")!r})
sys.path.insert(0, {str(ROOT / "tests")!r})
from conftest import FakeYahoo
from efrontier.config import parse_config
from efrontier.pipeline import Workspace, run
from efrontier.plotting import chart_data
from efrontier.webapp import components as c
ws = Workspace({str(tmp_path / "home")!r}, sources={{"yahoo": FakeYahoo()}})
res = run(parse_config({{"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.03, "frontier": {{"points": 30}},
                        "period": {{"start": "2021-01-01", "end": "2025-12-31"}},
                        "analysis": {{"custom_portfolios": {{"Mine": {{"SPY": 0.5, "AGG": 0.5}}}}}}}}),
          workspace=ws, write_outputs=False)
data = chart_data(res)
c._frontier_tab(res, data, "t", False)
c._dsr_tab(res, data, False)
c._dro_tab(res, data, True)
c._history_tab(data, True)
c._portfolios_tab(res)
c._assets_tab(res, data, False)
c._explore_tab(res, "t", False)
c._downloads_tab(res, "t")
c.portfolio_card(res, res.frontier.efficient[5], "Point", True)
direct = run(parse_config({{"moments": {{"assets": ["A", "B"], "expected_returns": [0.05, 0.08],
                                          "volatilities": [0.1, 0.2]}}}}), write_outputs=False)
c._dsr_tab(direct, chart_data(direct), False)
c._dro_tab(direct, chart_data(direct), False)
''')
    at = AppTest.from_file(str(script), default_timeout=180).run()
    _ok(at)
    assert len(at.get("plotly_chart")) >= 10
    assert len(at.dataframe) >= 6
    assert {b.label for b in at.get("download_button")} >= {"Interactive report (HTML)", "Tables (CSV, zip)",
                                                             "Frontier chart", "History chart", "Deflated Sharpe chart",
                                                             "Wasserstein DRO chart", "Robust frontier chart"}
    assert any(m.label == "Max DSR" for m in at.metric)
    assets_table = next(d.value for d in at.dataframe if {"category", "expected_return"} <= set(d.value.columns))
    assert list(assets_table.columns[:5]) == ["asset", "name", "category", "type", "source"]
    assert dict(zip(assets_table["asset"], assets_table["category"])) == {
        "SPY": "Equities", "AGG": "Bonds and cash", "GLD": "Commodities"}
    assert set(assets_table["type"]) == {"ETF"}
    assert any(m.label == "Worst-case CVaR 95%" for m in at.metric) and any(m.label == "Radius" for m in at.metric)
    assert any("No deflated Sharpe ratio" in i.value and "price history" in i.value for i in at.info)
    assert any("No Wasserstein DRO" in i.value and "price history" in i.value for i in at.info)
    at.segmented_control(key="t_explore_mode").set_value("Your own weights").run()
    _ok(at)
    at.segmented_control(key="t_explore_mode").set_value("Risk aversion").run()
    _ok(at)


def test_through_time_page(app):
    import efrontier.webapp.state as state

    at = app
    at.switch_page(state.page_path("through_time")).run()
    _ok(at)
    assert at.title[0].value == "Through time"
    assert at.multiselect(key="assets").value == ["SPY", "AGG", "GLD", "BTC"]  # shared with the Frontier page
    assert any("24 windows of 2 years" in c.value for c in at.caption)
    assert any(c.value.startswith(f"efrontier v{__version__}") for c in at.caption)  # the footer, before computing
    at.slider(key="roll_depth").set_value(5)
    at.slider(key="roll_sims").set_value(50)
    at.date_input(key="roll_end").set_value(date(2026, 11, 30))  # where the synthetic prices end
    _button(at, "Compute through time").click().run()
    _ok(at)
    assert [m.label for m in at.metric][:4] == ["Windows computed", "Mix passes at 95% confidence",
                                                "Change between windows", "Largest holding most often"]
    assert at.metric[0].value == "4 of 4"
    assert any("could not be fetched" in w.value for w in at.warning)  # no FRED offline: the fixed rate is used
    assert len(at.get("plotly_chart")) == 1
    pick = at.select_slider(key="rolling_pick")
    assert pick.value == "2024-2026" and pick.options[0] == "2021-2023"
    pick.set_value("2022-2024").run()
    _ok(at)
    assert any(s.value == "Window 2022-2024" for s in at.subheader)
    assert "Deflated Sharpe ratio" in [m.label for m in at.metric]
    assert any(m.value.startswith("- **River**") for m in at.markdown)  # the reading guide is a list, not code
    # 6-month windows, a 6-month step
    at.select_slider(key="roll_years").set_value(0.5)
    at.select_slider(key="roll_step").set_value(0.5)
    at.slider(key="roll_depth").set_value(2)
    _button(at, "Compute through time").click().run()
    _ok(at)
    assert any("4 windows of 6 months, 6 months apart" in c.value for c in at.caption)
    assert at.metric[0].value == "4 of 4"
    assert at.select_slider(key="rolling_pick").value == "May 2026-Nov 2026"
    # weekly returns in 6-month windows are too few: a warning before computing
    at.selectbox(key="roll_freq").set_value("weekly")
    _button(at, "Compute through time").click().run()
    assert any("about 26 weekly returns each" in w.value for w in at.warning)


def test_direct_inputs_page(app):
    import efrontier.webapp.state as state

    at = app
    at.switch_page(state.page_path("inputs")).run()  # the path the app registered, also from an installed wheel
    _ok(at)
    _button(at, "Compute frontier").click().run()
    _ok(at)
    assert [m.label for m in at.metric][-1] == "Assets"


def test_add_own_data_and_use_it(app):
    import efrontier.webapp.state as state

    at = app
    at.switch_page(state.page_path("add_assets")).run()
    _ok(at)
    assert any("FRED" in str(o) for o in at.selectbox(key="mkt_provider").options)
    at.selectbox(key="mkt_provider").set_value("fred").run()
    _ok(at)
    assert any("No FRED API key is set" in c.value for c in at.caption)  # the tests run with no key
    at.selectbox(key="mkt_provider").set_value("yahoo").run()
    assert not any("No FRED API key is set" in c.value for c in at.caption)
    # European style: semicolons, day.month.year dates, decimal commas
    navs = [100 * 1.007**i * (1 + 0.02 * np.sin(i)) for i in range(48)]
    csv = "date;nav\n" + "\n".join(f"{d.strftime('%d.%m.%Y')};{format(v, '.2f').replace('.', ',')}"
                                     for d, v in zip(pd.date_range("2021-01-31", periods=48, freq="ME"), navs))
    at.text_area(key="own_paste_0").input(csv).run()
    _ok(at)
    assert "48 monthly values" in at.text[0].value
    at.text_input(key="own_key_0").input("EUFUND").run()
    at.text_input(key="own_ccy_0").input("EUR").run()
    assert at.selectbox(key="own_cat_0").value == ""  # follows the asset class unless chosen
    at.selectbox(key="own_class_0").set_value("fund").run()
    at.selectbox(key="own_cat_0").set_value("real_estate").run()
    _button(at, "Add to your assets").click().run()
    _ok(at)
    assert "Added EUFUND" in at.success[0].value
    assert at.text_area(key="own_paste_1").value == ""  # the form starts empty again
    assert at.selectbox(key="mkt_cat_0").options[0] == "From the asset class"
    at.switch_page(state.page_path("frontier")).run()
    assert at.multiselect(key="assets").value[-1] == "EUFUND"
    overview = next(d.value for d in at.dataframe if {"category", "yours"} <= set(d.value.columns))
    mine = overview[overview["asset"] == "EUFUND"].iloc[0]
    assert mine["category"] == "Real estate" and mine["type"] == "Your data" and bool(mine["yours"])
    at.selectbox(key="set_freq").set_value("auto").run()
    at.date_input(key="set_start").set_value(pd.Timestamp("2021-01-01").date()).run()
    at.date_input(key="set_end").set_value(pd.Timestamp("2024-12-31").date()).run()
    _button(at, "Compute frontier").click().run()
    _ok(at)
    assert any(m.label == "Returns used" and "monthly" in m.value for m in at.metric)
    at.switch_page(state.page_path("library")).run()
    _ok(at)
    assert at.dataframe[0].value["key"].tolist() == ["EUFUND"]


def test_upload_excel(app):
    pytest.importorskip("openpyxl")
    import io

    import efrontier.webapp.state as state

    at = app
    at.switch_page(state.page_path("add_assets")).run()
    buf = io.BytesIO()
    pd.DataFrame({"Date": pd.date_range("2021-01-31", periods=40, freq="ME"), "NAV": np.linspace(100, 140, 40)}).to_excel(
        buf, index=False)
    at.file_uploader(key="own_file_0").upload("nav.xlsx", buf.getvalue(),
                                              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet").run()
    _ok(at)
    assert "40 monthly values" in at.text[0].value


def test_guide_page(app):
    import efrontier.webapp.state as state

    at = app
    at.switch_page(state.page_path("guide")).run()
    _ok(at)
    text = " ".join(m.value for m in at.markdown)
    assert "Your own data: the file" in text and "Where the estimates mislead" in text


def test_glossary_page(app):
    import efrontier.webapp.state as state
    from efrontier.glossary import TOPICS, glossary

    at = app
    at.switch_page(state.page_path("glossary")).run()
    _ok(at)
    assert at.title[0].value == "Glossary" and f"{len(glossary())} terms" in at.caption[0].value
    first = at.markdown[0].value
    assert first.startswith("#### Efficient frontier") and first.count("#### ") > 40  # a whole topic, to read as a course
    for topic in TOPICS:
        at.selectbox(key="glossary_topic").set_value(topic).run()
        _ok(at)
        assert at.subheader[0].value == TOPICS[topic]
    at.text_input(key="glossary_query").set_value("wash sale").run()
    _ok(at)
    assert at.subheader[0].value == "1 result" and "Wash-sale rule" in at.markdown[0].value
    at.text_input(key="glossary_query").set_value("zzzz").run()
    assert any("Nothing found" in i.value for i in at.info)


def test_hover_cards_can_be_switched_off(app):
    """The cards come with every page while the switch is on, with the visitor's own assets among them."""
    import efrontier.webapp.state as state

    def cards(at):
        found = [e.proto for e in at.main if getattr(e, "type", "") == "bidi_component"
                 and e.proto.component_name == "efrontier_learn"]
        return json.loads(found[0].json) if found else None

    at = app
    assert at.toggle(key="learn_on").value is True
    data = cards(at)
    data = data.get("data", data) if isinstance(data, dict) else data
    assert "risk_free_rate" in json.dumps(data)
    at.toggle(key="learn_on").set_value(False).run()
    _ok(at)
    assert cards(at) is None
    at.switch_page(state.page_path("guide")).run()  # the choice holds on every page
    assert at.toggle(key="learn_on").value is False and cards(at) is None


def test_public_mode_never_uses_a_server_key(app, monkeypatch):
    import efrontier.webapp.state as state

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-server-key")
    at = app
    at.switch_page(state.page_path("add_assets")).run()
    at.text_input(key="llm_query").input("Tesla").run()
    _button(at, "Find it").click().run()
    assert not at.exception
    assert any("Paste an API key first" in w.value for w in at.warning)


def test_saved_configuration_runs_again(workspace):
    import yaml

    from efrontier.config import parse_config
    from efrontier.pipeline import run
    from efrontier.webapp.components import _config_yaml

    raw = {"name": "frontier", "assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.04,
           "period": {"start": "2021-01-01", "end": "2025-06-30"}, "frontier": {"points": 20},
           "constraints": {"short_selling": False, "bounds": {"GLD": [0.0, 0.3]}},
           "analysis": {"custom_portfolios": {"Mine": {"SPY": 0.6, "AGG": 0.4}}},
           "plot": {"png": False, "html": False, "title": "Efficient frontier: SPY, AGG, GLD"}}
    res = run(parse_config(raw), workspace=workspace, write_outputs=False)
    text = _config_yaml(res)
    assert text.startswith("# efrontier v")
    again = parse_config(yaml.safe_load(text))
    assert again.plot.png and again.plot.html  # file outputs are back on
    assert again.constraints.bounds == {"GLD": (0.0, 0.3)}
    assert again.analysis.custom_portfolios == {"Mine": {"SPY": 0.6, "AGG": 0.4}}


def test_share_link_offers_public_symbols_only(tmp_path):
    """The Your assets page links a market-data asset to a prefilled suggestion; own data stays private."""
    script = tmp_path / "share_app.py"
    script.write_text(f'''
import sys
from datetime import date
sys.path.insert(0, {str(ROOT / "src")!r})
sys.path.insert(0, {str(ROOT / "tests")!r})
import streamlit as st
from conftest import FakeYahoo
from efrontier.assets import BUILTIN, AssetSpec
from efrontier.webapp.components import share_link
today = date(2026, 12, 9)
series = FakeYahoo().fetch("TSLA")
tsla = AssetSpec(key="TSLA", name="Tesla, Inc.", provider="yahoo", symbol="TSLA", asset_class="equity")
st.caption(share_link(tsla, series, list(BUILTIN), today))
own = AssetSpec(key="FUND", name="My fund", provider="manual", symbol="FUND")
st.caption(share_link(own, series, list(BUILTIN), today))
twin = AssetSpec(key="MYSPY", name="S&P 500", provider="yahoo", symbol="SPY")
st.caption(share_link(twin, series, list(BUILTIN), today))
st.caption(share_link(tsla, series, list(BUILTIN), date(2027, 6, 1)))
''')
    at = AppTest.from_file(str(script), default_timeout=120).run()
    _ok(at)
    links = at.get("link_button")
    assert len(links) == 1
    assert "/issues/new?" in links[0].proto.url and "template=asset-suggestion.yml" in links[0].proto.url
    notes = [c.value for c in at.caption]
    assert notes[0].startswith("Opens a GitHub issue")
    assert "stay private" in notes[1]
    assert "as SPY" in notes[2]
    assert "at least" in notes[3]  # the synthetic prices end in 2026, too old by mid-2027


def test_entry_reimports_a_changed_package(tmp_path):
    """After a deployment pulls new code, the entry drops the old modules instead of mixing them in."""
    import subprocess
    import sys

    probe = tmp_path / "probe.py"
    probe.write_text(f'''
import sys
sys.path.insert(0, {str(ROOT / "src")!r})
import efrontier, efrontier.assets
old = sys.modules["efrontier.assets"]
entry = {str(ROOT / "streamlit_app.py")!r}
code = open(entry, encoding="utf-8").read().replace("\\nmain()\\n", "\\n")
exec(compile(code, entry, "exec"), {{"__file__": entry, "__name__": "entry"}})
same = sys.modules["efrontier.assets"] is old
efrontier.__dict__["_source_signature"] = "from an older checkout"
sys.modules["efrontier"]._source_signature = "from an older checkout"
exec(compile(code, entry, "exec"), {{"__file__": entry, "__name__": "entry"}})
print(same, sys.modules["efrontier.assets"] is old)
''')
    out = subprocess.run([sys.executable, str(probe)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["True", "False"], out.stdout  # kept when unchanged, replaced when changed


def test_pages_with_the_shipped_catalogue(monkeypatch, tmp_path):
    import efrontier.assets
    import efrontier.webapp.state as state

    shipped = ROOT / "src" / "efrontier" / "catalogue.json"
    monkeypatch.setattr(efrontier.assets, "CATALOGUE_FILE", shipped)
    monkeypatch.setattr(state, "SOURCE_FACTORY", lambda: {"yahoo": FakeYahoo()})
    monkeypatch.setattr(state, "PUBLIC", True)
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    at = AppTest.from_file(ENTRY, default_timeout=180).run()
    _ok(at)
    keys = [a["key"] for a in json.loads(shipped.read_text())["assets"]]
    offered = {o.split(" · ")[0] for o in at.multiselect(key="assets").options}  # shown as "KEY · Name"
    assert set(keys) <= offered
    at.switch_page(state.page_path("library")).run()
    _ok(at)
    shared = at.dataframe[-1].value
    assert set(keys) <= set(shared["key"]) and set(shared[shared["key"].isin(keys)]["from"]) == {"shared catalogue"}


def test_data_source_secrets_reach_the_environment(monkeypatch, tmp_path):
    """A FRED key saved in the app's secrets is used by the FRED source, and never shown."""
    import os

    import efrontier.webapp.state as state

    key = "0123456789abcdef0123456789abcdef"  # the shape of a FRED API key, not a real one
    monkeypatch.setattr(state, "SOURCE_FACTORY", lambda: {"yahoo": FakeYahoo()})
    monkeypatch.setattr(state, "PUBLIC", True)
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.setenv("FRED_API_KEY", "placeholder")
    monkeypatch.delenv("FRED_API_KEY")  # unset now, and unset again after the test
    at = AppTest.from_file(ENTRY, default_timeout=180)
    at.secrets["FRED_API_KEY"] = key
    at.run()
    _ok(at)
    assert os.environ.get("FRED_API_KEY") == key
    at.switch_page(state.page_path("add_assets")).run()
    at.selectbox(key="mkt_provider").set_value("fred").run()
    _ok(at)
    assert not any("No FRED API key is set" in c.value for c in at.caption)
    shown = " ".join(str(getattr(e, "value", "")) for e in [*at.markdown, *at.caption, *at.text])
    assert key not in shown



def test_asset_picker_by_category(app):
    at = app
    pills = at.get("button_group")
    categories = next(p for p in pills if p.label == "Categories") if pills else None
    assert categories is not None
    assert [o.content if hasattr(o, "content") else o for o in categories.options][:5] == [
        "Equities", "Bonds and cash", "Real estate", "Commodities", "Crypto"]
    picker = at.multiselect(key="assets")
    keys = [o.split(" · ")[0] for o in picker.options]
    assert keys[:5] == ["EEM", "EFA", "IWM", "QQQ", "SPY"] and keys[5:8] == ["AGG", "IEF", "TLT"]  # equities, then bonds
    overview = next(d.value for d in at.dataframe if "category" in d.value.columns and "type" in d.value.columns)
    assert list(overview["category"]).index("Bonds and cash") > list(overview["category"]).index("Equities")
    categories.set_value(["bonds"]).run()
    _ok(at)
    keys = [o.split(" · ")[0] for o in at.multiselect(key="assets").options]
    assert {"AGG", "IEF", "TLT"} <= set(keys) and "QQQ" not in keys
    assert {"SPY", "GLD", "BTC"} <= set(keys)  # already chosen, so still listed
    assert at.multiselect(key="assets").value == ["SPY", "AGG", "GLD", "BTC"]
    overview = next(d.value for d in at.dataframe if "category" in d.value.columns and "type" in d.value.columns)
    assert set(overview["category"]) == {"Bonds and cash"}


# --------------------------------------------------------------------------- the methods


@pytest.mark.parametrize("key", ["regimes", "taxloss", "costs", "dfl", "diversity", "signatures", "entropy", "conformal",
                                 "shrinkage", "hrp", "causal", "goals", "reference", "audit"])
def test_method_page(app, key):
    import efrontier.webapp.state as state
    from efrontier.methods import METHODS

    at = app
    at.switch_page(state.page_path(METHODS[key].page)).run()
    _ok(at)
    assert at.title[0].value == METHODS[key].title
    assert at.multiselect(key="assets").value == ["SPY", "AGG", "GLD", "BTC"]  # shared with the Frontier page
    assert any("Press Compute" in i.value or "press Compute" in i.value for i in at.info)
    at.slider(key=f"{key}_years").set_value(8)
    _button(at, "Compute").click().run()
    _ok(at)
    labels = [m.label for m in at.metric]
    second = {"taxloss": ["Before the final sale", "Losses harvested"],
              "goals": ["Goal planner's chance", "Best fixed mix's chance"],
              "audit": ["Probability of overfitting", "Strategies past the gate"]}
    assert labels[1:3] == second.get(key, ["More than luck?", "Information ratio"])
    assert "pts" in at.metric[0].value and ("a year" in at.metric[0].value) == (key != "goals")
    assert len(at.get("plotly_chart")) >= 1
    assert any(e.label == "How to read this, and the evidence" for e in at.expander)
    assert any("doi.org" in m.value or "thinkingaheadinstitute.org" in m.value for m in at.markdown)
    assert {b.label for b in at.get("download_button")} == {"Everything (JSON)", "Growth (CSV)"}


def test_methods_at_a_glance_and_reuse(app):
    import efrontier.webapp.state as state
    from efrontier.methods import METHODS, ORDER

    at = app
    _button(at, "Compute frontier").click().run()
    _ok(at)
    assert any(s.value == "Methods at a glance" for s in at.subheader)
    _button(at, "Run all 14").click().run()
    _ok(at)
    cards = [m for m in at.metric if m.value.endswith(("pts a year", " pts"))]
    assert len(cards) == 14
    assert any("as the base mix" in c.value for c in at.caption)
    links = [p for p in at.get("page_link") if p.proto.label == "Open"]
    assert len(links) == 14
    # each page shows the summary's result without computing again, with the frontier's mix offered as the base
    at.switch_page(state.page_path(METHODS["signatures"].page)).run()
    _ok(at)
    assert at.title[0].value == "Signature portfolios" and "pts a year" in at.metric[0].value
    assert at.radio(key="signatures_base").options == ["Your frontier run's best mix", "Equal weight"]
    at.switch_page(state.page_path(METHODS["costs"].page)).run()
    _ok(at)
    assert at.metric[0].label == "Net growth over cost-blind rebalancing"
    assert not any(r.key == "costs_base" for r in at.radio)  # the cost comparison needs no base mix
    assert len(ORDER) == 14
