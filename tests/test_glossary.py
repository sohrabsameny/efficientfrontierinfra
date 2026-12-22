"""The glossary: at least two paragraphs and a source on every phrase, and the same answer from Python and hover.js.

That every phrase of the web app has its entry is checked where the pages are rendered: ``unexplained`` in conftest.py.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import efrontier.assets
from efrontier import glossary as g
from efrontier.assets import BUILTIN, AssetSpec

SHIPPED = Path(efrontier.assets.__file__).with_name("catalogue.json")


@pytest.fixture
def shipped(monkeypatch):
    """The glossary with the shared catalogue that comes with the package, as visitors get it."""
    monkeypatch.setattr(efrontier.assets, "CATALOGUE_FILE", SHIPPED)
    return g.glossary()


def test_every_entry_has_two_paragraphs_and_a_source(shipped):
    assert len(shipped) > 500
    for e in shipped.values():
        assert len(e.paragraphs) >= 2, e.id
        assert all(len(p.split()) >= 15 for p in e.paragraphs), f"{e.id}: a paragraph says too little"
        assert e.wiki, f"{e.id} has no Wikipedia article"
        text = " ".join((e.title, *e.paragraphs))
        assert "$" not in text and "<" not in text, f"{e.id}: Markdown or HTML would read this as code"
        assert e.markdown("A note").count("\n\n") >= 4  # title, note, two paragraphs, sources


def test_topics_and_files_match():
    assert {f.stem for f in g.FOLDER.glob("*.md")} == set(g.TOPICS)
    assert {e.topic for e in g.glossary().values()} == set(g.TOPICS)


def test_every_shared_asset_has_a_text_of_its_own(shipped):
    written = {e.id for e in g.parse((g.FOLDER / "assets.md").read_text(encoding="utf-8"), "assets")}
    keys = {a.key for a in BUILTIN} | {a["key"] for a in json.loads(SHIPPED.read_text(encoding="utf-8"))["assets"]}
    assert written <= keys, f"texts for assets that do not exist: {written - keys}"
    for key in keys:  # an asset approved later has the automatic text until somebody writes one
        assert g.find(key).id == key and len(shipped[key].paragraphs) >= 2
    assert g.find("SPY · SPDR S&P 500 ETF Trust").id == "SPY"


def test_labels_and_terms_belong_to_one_entry(shipped):
    owner = {}
    for e in shipped.values():
        for label in (e.title, *e.labels):
            assert owner.setdefault(g.norm(label), e.id) == e.id, f"'{label}' explains both {owner[g.norm(label)]} and {e.id}"
    ix = g.index()
    assert set(ix["quiet"]) <= set(ix["terms"]) and set(ix["terms"].values()) <= set(shipped)


CASES = [  # phrase, page, entry
    ("Risk-free rate (% a year)", "", "risk_free_rate"),
    ("  RISK-FREE   rate: ", "", "risk_free_rate"),
    ("SR₀ a year", "", "sr0"),
    ("Worst-case CVaR 95%", "", "worst_case_cvar"),
    ("With the cost term (x2.5)", "", "with_cost_term"),
    ("Diversity-weighted (p = -0.5) (Diversity weighting)", "method_audit", "diversity_weighted"),
    ("Base portfolio (Jump-model regimes)", "method_audit", "base_portfolio"),
    ("■ SPY 52%", "through_time", "SPY"),
    ("Inverse volatility ≈ Risk parity", "", "inverse_volatility"),
    ("Max Sharpe 0.50 = Max DSR 97.0%", "", "max_sharpe"),
    ("Now", "method_regimes", "regime_now"),
    ("Now", "method_reference", "weight_now"),
    ("2024-2026", "through_time", "window"),
    ("2025-12-31", "method_audit", "from_date"),
    ("❚❚", "through_time", "play"),
    ("Keep links with |t| above", "", "min_t"),
    ("nothing of the kind", "", None),
    ("0.18", "", None),
]


@pytest.mark.parametrize("phrase, page, entry", CASES)
def test_phrases_find_their_entry(phrase, page, entry):
    found = g.find(phrase, page)
    assert (found.id if found else None) == entry


def test_an_asset_without_a_text_gets_one():
    spec = AssetSpec(key="MYFUND", name="My *fund* [x]", provider="manual", symbol="MYFUND", asset_class="fund",
                     category="real_estate", currency="EUR")
    e = g.asset_entry(spec)
    assert len(e.paragraphs) == 2 and "in EUR" in e.paragraphs[0] and "real estate" in e.paragraphs[0]
    assert "[x]" not in e.markdown() and "*fund*" not in e.markdown()  # a name cannot smuggle in formatting
    data = g.payload([e])
    assert data["labels"]["myfund"] == "MYFUND" and data["entries"]["MYFUND"][1].count("<p>") == 2
    assert "MYFUND" not in g.payload()["entries"]  # one visitor's assets stay out of the shared texts


def test_a_name_in_the_catalogue_cannot_break_the_glossary(monkeypatch, tmp_path):
    path = tmp_path / "catalogue.json"
    path.write_text(json.dumps({"assets": [
        {"key": "TWIN", "name": "SPDR Gold Shares", "provider": "yahoo", "symbol": "IAU", "asset_class": "etf"},
        {"key": "ODD", "name": "Volatility", "provider": "yahoo", "symbol": "^VIX", "asset_class": "index"}]}))
    monkeypatch.setattr(efrontier.assets, "CATALOGUE_FILE", path)
    assert g.find("SPDR Gold Shares").id == "GLD" and g.find("Volatility").id == "volatility"
    assert g.find("TWIN").id == "TWIN" and "ODD" in g.glossary()


@pytest.mark.parametrize("text, message", [
    ("## A\nid: a\nwikipedia: X\n\nOne.\n\nTwo.", "not one of"),
    ("## A\nwiki: X\n\nOne.\n\nTwo.", "no id"),
])
def test_mistakes_in_the_texts_are_reported(text, message):
    with pytest.raises(ValueError, match=message):
        g.parse(text, "risk")


def test_search():
    assert [e.id for e in g.search("wash sale")] == ["wash_sale"]
    assert g.search("sharpe")[0].id == "sharpe_ratio"
    assert "nav" in [e.id for e in g.search("NAV")][:1]
    assert g.search("Deepwater Horizon")[0].id == "BP.L"  # found by its text
    assert g.search("") == [] and g.search("zzzz") == []


STUB = """
const node = () => ({ style: { setProperty() {} }, classList: {}, setAttribute() {}, append() {}, remove() {},
                      getContext: () => ({}), addEventListener() {}, removeEventListener() {}, querySelector: () => null });
globalThis.document = Object.assign(node(), { createElement: node, head: node(), body: node(), documentElement: node(),
                                              querySelectorAll: () => [] });
globalThis.window = globalThis;
globalThis.MutationObserver = class { observe() {} disconnect() {} };
globalThis.location = { pathname: "/" };
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_hover_script_finds_the_same_entries(shipped, tmp_path):
    """hover.js looks phrases up on its own in the browser; it must agree with ``find``."""
    phrases = [(p, page) for p, page, _ in CASES]
    phrases += [(re.sub(r"\*", "SPY", label.split(" @ ")[0]).replace("####", "2024").replace("#", "12.5"),
                 (label.split(" @ ") + [""])[1].strip()) for e in shipped.values() for label in (e.title, *e.labels)]
    script = tmp_path / "lookup.js"
    script.write_text(STUB + g.HOVER_JS.read_text(encoding="utf-8") + f"""
const data = {json.dumps(g.payload())};
console.log(JSON.stringify({json.dumps(phrases)}.map(([p, page]) => efrontierHover({{ ...data, page: page || "report" }}, null).find(p))));
""", encoding="utf-8")
    out = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    theirs = json.loads(out.stdout)
    ours = [(f.id if (f := g.find(p, page)) else None) for p, page in phrases]
    assert [x for x in zip(phrases, ours, theirs) if x[1] != x[2]] == []


def test_the_script_for_stand_alone_pages():
    from efrontier.assets import AssetSpec

    evil = AssetSpec(key="EVIL", name="Fund <!--<script>alert(1)</script> & co", provider="manual", symbol="EVIL")
    text = g.script([g.asset_entry(evil)], page="through_time")
    assert text.startswith("<script>") and text.count("</script>") == 1  # nothing in a name or a text ends it early
    assert text.count("<script") == 1 and "<!--" not in text
    data = json.loads(re.search(r"\nefrontierHover\((.*), document\.body\);\n</script>$", text, re.S)[1])
    assert data["page"] == "through_time" and len(data["entries"]) == len(g.glossary()) + 1
    title, body, _ = data["entries"]["EVIL"]
    assert "<" not in title and "<script" not in body


@pytest.mark.live
def test_wikipedia_has_every_article(shipped):
    import time

    import requests

    titles = sorted({t for e in shipped.values() for t in e.wiki})
    missing = []
    for i in range(0, len(titles), 50):
        for attempt in range(6):
            r = requests.get("https://en.wikipedia.org/w/api.php", timeout=60, headers={"User-Agent": "efrontier link check"},
                             params={"action": "query", "format": "json", "formatversion": 2, "redirects": 1,
                                     "prop": "pageprops", "ppprop": "disambiguation", "titles": "|".join(titles[i:i + 50])})
            if r.status_code != 429:
                break
            time.sleep(int(r.headers.get("retry-after", 20)) + 1)
        r.raise_for_status()
        missing += [p["title"] for p in r.json()["query"]["pages"] if p.get("missing") or "disambiguation" in p.get("pageprops", {})]
        time.sleep(3)
    assert missing == []
