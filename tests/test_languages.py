"""The four languages: nothing is left to translate, each keeps its own style, and pages, charts, reports and learning texts
speak the language of the visitor while files, commands and results stay English."""

import copy
import html
import importlib.util
import json
import pickle
import re
import shutil
import subprocess
import warnings
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from efrontier import __version__
from efrontier import glossary as g
from efrontier.atlas import atlas_html
from efrontier.config import parse_config
from efrontier.data.manual import parse_series, read_table
from efrontier.i18n import (
    GUIDES,
    LANGUAGES,
    LRM,
    PDI,
    RLI,
    RLM,
    best_language,
    catalogue,
    day,
    dotted,
    form,
    guide,
    isolated,
    language,
    listing,
    msg,
    number,
    plain,
    right_to_left,
    shown,
    speaking,
    steady,
    tr,
)
from efrontier.pipeline import run
from efrontier.report import PNG_CHARTS, build_report, csv_tables, html_page, png_bytes
from efrontier.typography import FONTS, chart_config, font_css, set_chart, wrapped
from efrontier.webapp.app import MENU_TITLES
from test_glossary import CASES, STUB

ROOT = Path(__file__).resolve().parents[1]
CODES = ("ar", "zh", "fa")
HAN = "\u3400-\u9fff"
LETTERS = {"ar": "[\u0600-\u06ff]", "fa": "[\u0600-\u06ff]", "zh": f"[{HAN}]"}


@pytest.fixture(scope="module")
def translations():
    spec = importlib.util.spec_from_file_location("translations", ROOT / "scripts" / "translations.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --------------------------------------------------------------------------- the texts


@pytest.mark.parametrize("code", CODES)
def test_nothing_is_left_to_translate(translations, code):
    assert translations.problems(code) == []


#: What a text of a language never has: marks and letters of another one, and gaps where the language has none.
ODD = {
    "fa": {"an Arabic letter": "[يكىة٠-٩]", "a Latin mark": r"[\u0600-\u06ff\u200c)»][,;?]",
           "a gap inside a word": r"(?<![\u0600-\u06ff\u200c])ن?می (?=[\u0600-\u06ff])|[\u0600-\u06ff] ها(?:ی|یی)?(?![\u0600-\u06ff])",
           "Western digits": r"(?<![A-Za-z\d.,:/(\-])\d+(?:\.\d+)?%"},
    "ar": {"a Persian letter": "[یکگچپژ۰-۹٪]", "a Latin mark": r"[\u0600-\u06ff)»][,;?]"},
    "zh": {"a narrow mark": rf"[{HAN}][,;:?!]|[,;:?!][{HAN}]", "a gap at a mark": r"[，。；：？！（）、“”] (?!\|)|(?<!\|) [，。；：？！（）、]",
           "a gap between characters": rf"[{HAN}] [{HAN}]",
           "a traditional character": "[資產組權價風險數據費後為與這個時間實際買賣]", "corner quotes": "[「」『』]"},
}


def _texts(code: str) -> dict[str, str]:
    """Every text of a language, with an X for code, addresses and the places of values."""
    with speaking(code):
        out = {f"text {key[:60]!r}": text for key, text in catalogue(code).items()}
        out |= {f"entry {e.id}": "\n".join((e.title, *e.paragraphs)) for e in g.glossary().values()}
        out |= {f"guide {name}": guide(name) for name in GUIDES}
    front = (ROOT / f"README.{code}.md").read_text(encoding="utf-8")
    out["the front page"] = re.sub(r"\[[^\]]*\]\(README[^)]*\)", "", front)   # without the names of the other languages
    bare = re.compile(r"```.*?```|`[^`]*`|\]\([^)]*\)|https?://\S+|%?\{[^{}]*\}|\$[^$]*\$", re.S)
    return {where: re.sub(r"\n *", "\n", plain(bare.sub("X", text))) for where, text in out.items()}


@pytest.mark.parametrize("code", CODES)
def test_each_language_keeps_its_style(code):
    texts = _texts(code)
    assert len(texts) > 2000
    found = [f"{what} in {where}: …{text[max(m.start() - 25, 0): m.end() + 25]}…" for where, text in texts.items()
             for what, pattern in ODD[code].items() for m in [re.search(pattern, text)] if m]
    assert found == []


@pytest.mark.parametrize("code", CODES)
def test_learning_texts_in_each_language(code):
    english = g.glossary()
    with speaking(code):
        entries = g.glossary()
        assert set(entries) == set(english)
        for e in entries.values():
            assert len(e.paragraphs) >= 2 and all(re.search(LETTERS[code], p) for p in e.paragraphs), e.id
            assert e.wiki, f"{e.id} has no article to read on"
        # One word may stand for two English ones, such as 预期收益率 for a setting and for its result.
        other = [e.id for e in entries.values() if g.find(e.title).id != e.id]
        assert len(other) < 8, other
        own = [e.id for e in entries.values() if e.topic != "assets" and not re.search(LETTERS[code], e.title)]
        assert len(own) < 25, f"titles that stayed English: {own}"  # names such as USD, FRED and Excel


def test_the_front_pages_of_the_project():
    names = {"en": "README.md", **{c: f"README.{c}.md" for c in CODES}}
    for code, name in names.items():
        text = (ROOT / name).read_text(encoding="utf-8")
        assert f"efrontier v{__version__}" in text.split("\n## ")[0], name
        links = re.findall(r"\]\(([^)#\s]+)\)", text)
        assert set(names.values()) - {name} <= set(links), name
        assert [u for u in links if "://" not in u and not (ROOT / u).exists()] == [], name
        if code != "en":     # the pages of the menu, under the names they have in the app
            menu = ("Frontier", "Through time", "Direct inputs", "Methods", "Add assets", "Your assets", "Exchange rates", "Guide", "Glossary")
            with speaking(code):
                assert [t for t in (*menu, *MENU_TITLES.values()) if tr(t) not in text] == [], name


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
@pytest.mark.parametrize("code", CODES)
def test_the_browser_finds_the_same_entries(code, tmp_path):
    """hover.js and ``find`` look phrases up in the language of the page, numbers in its digits included."""
    with speaking(code):
        phrases = [(shown(p), page) for p, page, _ in CASES if shown(p) != p or not re.search("[a-z]{3}", p)]
        phrases += [(re.sub(r"\*", "SPY", label.split(" @ ")[0]).replace("####", "2024").replace("#", plain(tr(number(12.5)))),
                     (label.split(" @ ") + [""])[1].strip())
                    for e in g.glossary().values() for label in (e.title, *e.labels)]
        phrases += [(f"SPY {tr(number(0.52, '.0%'))}", "through_time"), (tr("Max Sharpe ratio"), ""),
                    (tr(day(date(2025, 12, 31))), "method_audit")]
        assert g.find(*phrases[-1]).id == "from_date" and g.find("❚❚").id == "play"
        data = g.payload()
        ours = [(f.id if (f := g.find(p, page)) else None) for p, page in phrases]
    script = tmp_path / "lookup.js"
    script.write_text(STUB + g.HOVER_JS.read_text(encoding="utf-8") + f"""
const data = {json.dumps(data)};
console.log(JSON.stringify({json.dumps(phrases)}.map(([p, page]) => efrontierHover({{ ...data, page: page || "report" }}, null).find(p))));
""", encoding="utf-8")
    out = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=240)
    assert out.returncode == 0, out.stderr[-2000:]
    assert [x for x in zip(phrases, ours, json.loads(out.stdout)) if x[1] != x[2]] == []


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_script_of_the_page_is_valid(tmp_path):
    pytest.importorskip("streamlit")
    from efrontier.webapp.languages import _JS

    path = tmp_path / "page.mjs"
    path.write_text(_JS, encoding="utf-8")
    out = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]


PAGE_STUB = """
const style = {}, marks = new Set(), nothing = () => {}, buttons = { offsetWidth: 0 };
let nodes = [];
const root = { clientWidth: 1280, style: { setProperty: (name, value) => { style[name] = value; } },
               toggleAttribute: (name, on) => { on ? marks.add(name) : marks.delete(name); } };
class Watch { constructor(f) { this.f = f; } observe() { this.f([]); } disconnect() {} }
class Navigator { get language() { return "en-US"; } }
Object.defineProperty(globalThis, "navigator", { value: new Navigator(), configurable: true });
Object.assign(globalThis, { window: globalThis, Navigator, ResizeObserver: Watch, MutationObserver: Watch, NodeFilter: {}, dispatchEvent: nothing,
  CanvasRenderingContext2D: class { fillText() {} },
  document: { documentElement: root, body: { nodeType: 1, matches: () => false, getAttribute: () => null }, head: { append: nothing },
    createElement: () => ({}), getElementById: () => null, addEventListener: nothing, removeEventListener: nothing, querySelectorAll: () => [],
    querySelector: s => s === "[data-testid=stToolbarActions]" ? buttons : null,
    createTreeWalker: () => { let i = -1; return { nextNode: () => ++i < nodes.length, get currentNode() { return nodes[i]; } }; } } });
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
@pytest.mark.parametrize("code, shown_", [
    ("fa", ["ضبط صفحه", "۱۹ صفحه دیگر", "Learn more", "برای اعمال، Enter را بزنید", "اشتراک‌گذاری"]),
    ("zh", ["录制屏幕", "另外 19 页", "Learn more", "按回车键应用", "分享"]),
])
def test_streamlits_own_words_and_the_room_in_the_header(code, shown_, monkeypatch, tmp_path):
    """The words of Streamlit and of Community Cloud are translated, and the list of languages keeps clear of their buttons."""
    st = pytest.importorskip("streamlit")
    from efrontier.webapp import languages

    sent = []
    monkeypatch.setattr(st.components.v2, "component", lambda name, **parts: lambda key, data, **calls: sent.append(data))
    with speaking(code):
        languages.dress_page()
    path = tmp_path / "page.js"
    path.write_text(PAGE_STUB + languages.PAGE_JS.read_text(encoding="utf-8") + f"""
nodes = ["Record screen", "19 more", "Learn more", "Press Enter to apply", "Share"].map(text =>
  ({{ nodeType: 3, nodeValue: text, parentElement: {{ matches: () => false, closest: () => null }} }}));
const seen = [];
for (const [wide, taken] of [[1280, 0], [320, 82], [390, 162], [375, 162]]) {{
  root.clientWidth = wide; buttons.offsetWidth = taken;
  const undo = efrontierPage({json.dumps(sent[0])});
  seen.push([style["--efrontier-buttons"], marks.has("data-efrontier-narrow"), nodes.map(n => n.nodeValue)]);
  undo();
}}
console.log(JSON.stringify([seen, nodes.map(n => n.nodeValue)]));
""", encoding="utf-8")
    out = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    seen, after = json.loads(out.stdout)
    assert [plain(t) for t in seen[0][2]] == shown_ and after == ["Record screen", "19 more", "Learn more", "Press Enter to apply", "Share"]
    assert [s[:2] for s in seen] == [["0px", False], ["82px", False], ["162px", False], ["162px", True]]
    css = languages.PAGE_CSS.read_text(encoding="utf-8")
    assert "var(--efrontier-buttons" in css and "html[data-efrontier-narrow] .st-key-efrontier_language" in css


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_page_hands_over_the_choice_of_an_earlier_visit(tmp_path):
    pytest.importorskip("streamlit")
    from efrontier.webapp.languages import _JS

    path = tmp_path / "page.mjs"
    path.write_text(PAGE_STUB + _JS + """
const told = [], tell = guess => (name, value) => told.push([guess, name, value]);
for (const [cookie, guess] of [["", "en"], ["a=1; efrontier_language=fa", "en"], ["efrontier_language=fa", "fa"], ["efrontier_language=fa; b=2", ""]]) {
  document.cookie = cookie;
  mounted({ data: { guess, code: "en", css: "", cookie: "", digits: [], words: {}, patterns: [] }, setTriggerValue: tell(guess) });
}
console.log(JSON.stringify(told));
""", encoding="utf-8")
    out = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    assert json.loads(out.stdout) == [["en", "kept", "fa"]]


def test_an_earlier_choice_replaces_a_guess_only(monkeypatch):
    """Community Cloud withholds the cookie from the app, and the page hands it over."""
    pytest.importorskip("streamlit")
    from efrontier.webapp import languages

    def visit(kept, cookies={}, address={}):
        state = {}
        monkeypatch.setattr(languages, "st", SimpleNamespace(
            session_state=state, query_params=address, context=SimpleNamespace(cookies=cookies, locale="de-DE")))
        languages.choose_language()
        first, state["page_language"] = language().code, {"kept": kept}
        languages._kept()
        languages.choose_language()
        return first, language().code

    with speaking("en"):
        assert visit("fa") == ("en", "fa")
        assert visit("xx") == ("en", "en")
        assert visit("fa", cookies={languages.COOKIE: "zh"}) == ("zh", "zh")
        assert visit("fa", address={"lang": "ar"}) == ("ar", "ar")


# --------------------------------------------------------------------------- how a text is shown


@pytest.mark.parametrize("code, percent, big, full, month, items", [
    ("en", "-5.2%", "1,234,567.5", "2024-01-31", "Jan 2024", "SPY, AGG"),
    ("ar", "-5.2%", "1,234,567.5", "31 يناير 2024", "يناير 2024", "SPY، AGG"),
    ("zh", "-5.2%", "1,234,567.5", "2024年1月31日", "2024年1月", "SPY、AGG"),
    ("fa", "−۵٫۲٪", "۱٬۲۳۴٬۵۶۷٫۵", "۳۱ ژانویه ۲۰۲۴", "ژانویه ۲۰۲۴", "SPY، AGG"),
])
def test_numbers_dates_and_lists(code, percent, big, full, month, items):
    d = date(2024, 1, 31)
    with speaking(code):
        got = [plain(tr(x)) for x in (number(-0.052, ".1%"), number(1234567.5, ",.1f"), day(d), day(d, "%b %Y"),
                                      listing(["SPY", "AGG"]))]
    assert got == [percent, big, full, month, items]


def test_a_message_is_english_until_it_is_shown():
    text = msg("{assets}: {n} prices to {end}", assets=listing(["SPY", "AGG"]), n=number(1200, ","), end=day(date(2024, 1, 31)))
    assert text == "SPY, AGG: 1,200 prices to 2024-01-31" and json.loads(json.dumps([text])) == [str(text)]
    known = msg("choose at least two assets")
    for same in (known, pickle.loads(pickle.dumps(known)), copy.deepcopy(known)):
        assert same == "choose at least two assets"
        shown_ = {}
        for code in LANGUAGES:
            with speaking(code):
                assert language().code == code
                shown_[code] = tr(same)
        assert shown_["en"] == known and len(set(shown_.values())) == 4
    assert language().code == "en"  # every visitor's thread starts in English


def test_words_that_depend_on_a_number_or_a_context(monkeypatch):
    monkeypatch.setitem(catalogue("ar"), "{n} {n|month|months}", "{n|شهر واحد|شهران|# أشهر|# شهرًا|# شهر}")
    monkeypatch.setitem(catalogue("ar"), "Open@@test", "افتح")
    assert [tr("{n} {n|month|months}", n=n) for n in (1, 2)] == ["1 month", "2 months"] and tr("Open@@test") == "Open"
    with speaking("ar"):
        assert [tr("{n} {n|month|months}", n=n) for n in (1, 2, 5, 11, 100)] == [
            "شهر واحد", "شهران", "5 أشهر", "11 شهرًا", "100 شهر"]
        assert tr("Open@@test") == "افتح"


def test_names_with_a_value_are_translated_after_a_round_trip():
    name = form("Schur (dial {dial})")(dial=0.5)
    assert name == "Schur (dial 0.5)"
    for code in CODES:
        with speaking(code):
            assert re.search(LETTERS[code], shown(json.loads(json.dumps(name))))
            assert shown("My own fund") == "My own fund"  # a visitor's name stays as it was typed


def test_marks_keep_the_order_in_lines_from_right_to_left():
    with speaking("ar"):
        assert steady("أقل من -5%") == f"أقل من {LRM}-5%"
        assert steady("SPY، AGG") == f"SPY،{RLM} AGG"
        line = right_to_left("SPY 52%")
        assert line.startswith(RLI) and line.endswith(PDI) and isolated(line) and right_to_left(line) == line
        assert plain(line) == "SPY 52%" and dotted(["SPY", "AGG"]).count(RLI) == 2
    with speaking("zh"):
        assert dotted(["SPY", "AGG"]) == "SPY · AGG"


@pytest.mark.parametrize("tag, code", [("fa-IR", "fa"), ("ar_AE", "ar"), ("zh-CN", "zh"), ("en-GB", "en"), ("de-DE", "en"),
                                       ("", "en"), (None, "en")])
def test_the_language_of_a_browser(tag, code):
    assert best_language(tag) == code


# --------------------------------------------------------------------------- your own data


@pytest.mark.parametrize("text, first, last", [
    ("تاریخ,قیمت\n۲۰۲۴-۰۱-۳۱,۱٬۰۱۲٫۵\n۲۰۲۴-۰۲-۲۹,۱٬۰۲۰٫۰\n۲۰۲۴-۰۳-۳۱,۱٬۰۱۸٫۲۵\n", 1012.5, 1018.25),
    ("التاريخ;السعر\n٢٠٢٤-٠١-٣١;١٬٠١٢٫٥\n٢٠٢٤-٠٢-٢٩;١٬٠٢٠٫٠\n٢٠٢٤-٠٣-٣١;١٬٠١٨٫٢٥\n", 1012.5, 1018.25),
    ("日期,收盘价\n2024年1月31日,1012.5\n2024年2月29日,1020\n2024年3月31日,１０１８.２５\n", 1012.5, 1018.25),
])
def test_own_data_in_the_digits_and_words_of_a_language(text, first, last):
    parsed = parse_series(read_table(text))
    assert list(parsed.prices.index.strftime("%Y-%m-%d")) == ["2024-01-31", "2024-02-29", "2024-03-31"]
    assert parsed.prices.iloc[0] == first and parsed.prices.iloc[-1] == last


# --------------------------------------------------------------------------- charts and pages to keep


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    from conftest import FakeYahoo
    from efrontier.pipeline import Workspace

    config = parse_config({"assets": ["SPY", "AGG", "GLD", "BTC"], "risk_free_rate": 0.03, "frontier": {"points": 30},
                           "period": {"start": "2021-01-01", "end": "2025-12-31"}, "analysis": {"dsr": {"simulations": 60}}})
    return run(config, workspace=Workspace(tmp_path_factory.mktemp("home"), sources={"yahoo": FakeYahoo()}), write_outputs=False)


def _seen(page: str) -> str:
    """What a reader sees of an HTML page."""
    body = re.sub(r"<(script|style)\b.*?</\1>", " ", page[page.index("<body"):], flags=re.S)
    return plain(html.unescape(re.sub(r"<[^>]+>", " ", body)))


@pytest.fixture(scope="module")
def windows(tmp_path_factory):
    from conftest import FakeYahoo
    from efrontier.pipeline import Workspace
    from efrontier.rolling import RollingSettings, rolling_dsr

    config = parse_config({"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.03, "estimation": {"frequency": "weekly"},
                           "analysis": {"dsr": {"simulations": 40}, "dro": {"enabled": False}}})
    return rolling_dsr(config, workspace=Workspace(tmp_path_factory.mktemp("home"), sources={"yahoo": FakeYahoo()}),
                       end=date(2026, 11, 30), settings=RollingSettings(years=1, step=1, depth=3, rf="fixed"))


@pytest.mark.parametrize("code", CODES)
def test_pages_to_keep_speak_the_language(result, windows, translations, code):
    """The report of a run and the page of the windows through time."""
    with speaking(code):
        pages = {tr("Key portfolios"): html_page(result, plotlyjs="cdn"),
                 tr("Maximum-DSR portfolio through time"): atlas_html(windows, plotlyjs="cdn")}
    assert len(pages) == 2
    for title, page in pages.items():
        head, text = page[:200], _seen(page)
        assert ('dir="rtl"' in head) == LANGUAGES[code].rtl and f'lang="{"zh-Hans" if code == "zh" else code}"' in head
        assert title in text and "efrontierHover(" in page and ("@font-face" in page) == LANGUAGES[code].rtl
        assert [t for t in translations.texts() if len(t) > 12 and " " in t and "{" not in t and t in text
                and catalogue(code).get(t) != t] == []


def test_results_and_tables_stay_english(result):
    plain_report, plain_tables = json.dumps(build_report(result)), csv_tables(result)
    for code in CODES:
        with speaking(code):
            assert json.dumps(build_report(result)) == plain_report and csv_tables(result) == plain_tables


@pytest.mark.parametrize("code", CODES)
def test_png_charts_have_every_letter(result, code):
    """No box in place of a letter, in titles, labels and on the axes, whatever fonts the computer has."""
    with speaking(code), warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for chart in PNG_CHARTS:
            assert png_bytes(result, chart)[:4] == b"\x89PNG", chart
    assert [str(w.message) for w in caught if "lyph" in str(w.message)] == []


def test_the_chinese_font_has_every_character_in_use():
    from matplotlib.ft2font import FT2Font

    used = {c for text in catalogue("zh").values() for c in text if re.match(rf"[{HAN}，。；：？！（）、“”·]", c)}
    for style in ("Regular", "Bold"):
        have = FT2Font(str(FONTS / f"NotoSansSC-{style}.otf")).get_charmap()
        assert {c for c in used if ord(c) not in have} == set(), "new characters: run scripts/fonts.py"


def test_the_fonts_travel_with_their_licence():
    licence = (FONTS / "OFL.txt").read_text(encoding="utf-8")
    assert "SIL OPEN FONT LICENSE Version 1.1" in licence
    for owner in ("Vazirmatn", "Noto", "Adobe"):
        assert owner in licence
    for code in ("ar", "fa"):
        with speaking(code):
            assert font_css().count("font/woff2;base64,") == (2 if code == "fa" else 1)
    assert font_css() == ""  # English pages need none


def test_long_chart_lines_break_where_the_language_allows_it():
    with speaking("zh"):
        lines = wrapped("最大夏普比率（年化）：低于95%置信度，按此夏普比率约需13.6年数据。" * 3, 40).split("\n")
        assert len(lines) > 3 and all(line[0] not in "，。：）" for line in lines)
        assert "".join(lines) == "最大夏普比率（年化）：低于95%置信度，按此夏普比率约需13.6年数据。" * 3
    assert wrapped("one two three", 8) == "one two\nthree"


def test_charts_in_each_language():
    import plotly.graph_objects as go

    def figure():
        fig = go.Figure([go.Scatter(x=[1, 2], y=[1, 2], name="SPY"), go.Scatter(x=[1, 2], y=[2, 1], name="USD6")])
        return fig.update_layout(title="Growth", legend=dict(orientation="h", x=0), margin_t=40)

    assert set_chart(figure()) == figure() and chart_config({"displaylogo": False}) == {"displaylogo": False}
    for code in CODES:
        with speaking(code):
            fig, config = set_chart(figure()), chart_config({"displaylogo": False})
            rtl = language().rtl
        assert (fig.layout.legend.x, fig.layout.title.x) == ((1, 1) if rtl else (0, None))
        assert fig.layout.margin.t == 46 and fig.layout.font.family.startswith("efrontier digits" if code == "fa" else '"Source Sans"')
        assert (RLI in fig.data[0].name) == rtl and plain(fig.data[0].name) == "SPY"
        assert ("<span" in fig.data[1].name) == (code == "fa")  # the 6 of USD6 is not drawn as a Persian digit
        assert config["locale"] == code and len(config["locales"][code]["format"]["months"]) == 12
        words = config["locales"][code]["dictionary"]
        assert all(re.search(LETTERS[code], w) for w in words.values() if w)


# --------------------------------------------------------------------------- the web app

PAGES = ("through_time", "inputs", "add_assets", "library", "currencies", "guide", "glossary", "method_hrp", "method_goals")


def _button(at, label):
    return next(b for b in at.button if b.label == label)


def _words(at) -> list[str]:
    """Every text that the elements of a page carry, without the titles of articles in other languages."""
    out = []
    for node in at.main:
        proto = getattr(node, "proto", None)
        if not hasattr(proto, "DESCRIPTOR"):
            continue
        for field in proto.DESCRIPTOR.fields:
            if field.name in ("label", "body", "placeholder", "help", "options", "caption"):
                value = getattr(proto, field.name)
                out += [value] if isinstance(value, str) else [v if isinstance(v, str) else getattr(v, "content", "") for v in value]
    return [plain(re.sub(r"\[[^\]]*\]\(https?:[^)]*\)", "", t)) for t in out if t]


@pytest.mark.parametrize("code", CODES)
def test_every_page_speaks_the_language(code, translations, monkeypatch, tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    import efrontier.webapp.state as state
    from conftest import FakeYahoo, unexplained

    monkeypatch.setattr(state, "SOURCE_FACTORY", lambda: {"yahoo": FakeYahoo()})
    monkeypatch.setattr(state, "PUBLIC", True)
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    english = [t for t in translations.texts() if len(t) > 12 and " " in t and "{" not in t and catalogue(code).get(t) != t]
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=180)
    at.query_params["lang"] = code

    def look(name: str) -> None:
        assert not at.exception, (name, [e.value for e in at.exception])
        assert not at.error, (name, [e.value for e in at.error])
        text = "\n".join(_words(at))
        assert [t for t in english if t in text] == [], name
        assert re.search(LETTERS[code], at.title[0].value), name
        assert unexplained(at) == [], name  # the learning cards know every phrase in this language too

    with speaking(code):
        at.run()
        assert at.title[0].value == tr("Efficient frontier") and at.selectbox(key="language").value == code
        _button(at, tr("Compute frontier")).click().run()
        look("frontier")
        for page in PAGES:
            at.switch_page(state.page_path(page)).run()
            if page.startswith("method_"):
                _button(at, tr("Compute")).click().run()
            look(page)


def test_a_change_of_language_keeps_every_choice(monkeypatch, tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    import efrontier.webapp.state as state
    from conftest import FakeYahoo

    monkeypatch.setattr(state, "SOURCE_FACTORY", lambda: {"yahoo": FakeYahoo()})
    monkeypatch.setattr(state, "PUBLIC", True)
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=180).run()
    assert at.selectbox(key="language").value == "en"
    at.multiselect(key="assets").set_value(["SPY", "GLD"]).run()
    at.selectbox(key="set_ccy").set_value("USD").run()
    _button(at, "Compute frontier").click().run()

    def choices() -> dict:
        return {x.key: x.value for x in (*at.multiselect, *at.selectbox, *at.slider, *at.number_input, *at.checkbox, *at.radio)
                if x.key and x.key != "language"}

    before, metrics, last = choices(), [m.value for m in at.metric], "en"
    assert before["assets"] == ["SPY", "GLD"] and len(before) > 15
    for code in ("fa", "zh", "ar", "en"):
        with speaking(last):  # the page sends its choices in the language it was shown in
            at.selectbox(key="language").set_value(code).run()
        with speaking(code):
            assert not at.exception and at.title[0].value == tr("Efficient frontier")
            assert choices() == before
        assert len(at.metric) == len(metrics)  # the results are still there
        last = code
    assert [m.value for m in at.metric] == metrics


@pytest.mark.parametrize("code", ("ar", "fa"))
def test_tables_from_right_to_left(code, monkeypatch):
    st = pytest.importorskip("streamlit")
    from efrontier.webapp import display

    pages = []
    monkeypatch.setattr(display.st, "html", pages.append)
    frame = pd.DataFrame({"asset": ["SPY", "<b>A</b>"], "weight": [0.525, -1e-9], "since": [date(2024, 1, 31), None],
                          "passes": [True, False], "gain": [np.nan, -1234.5]})
    with speaking(code):
        note = g.tip("weight", "of the money")
    config = {"asset": st.column_config.TextColumn("Asset", help=note), "weight": st.column_config.NumberColumn("Weight", format="percent"),
              "since": st.column_config.DateColumn("Since"), "passes": st.column_config.CheckboxColumn("Passes"),
              "gain": st.column_config.NumberColumn("Gain", format="localized")}
    with speaking(code):
        display.show_table(frame, column_config=config, alt="A table")
    text = plain(pages[0])
    percent, zero, gain = ("۵۲٫۵۰٪", "۰٫۰۰٪", "−۱٬۲۳۴٫۵") if code == "fa" else ("52.50%", "0.00%", "-1,234.5")
    assert percent in text and zero in text and gain in text and f"-{zero}" not in text and f"−{zero}" not in text
    assert "<b>A</b>" not in text and "&lt;b&gt;A" in text  # a name is never read as HTML
    assert 'data-v="0.525"' in text and "✓" in text and text.count("<th ") == 5
    assert '<th scope="col" data-entry="weight" data-note="of the money">Asset</th>' in text  # for the learning card
