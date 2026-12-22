"""The learning glossary: at least two paragraphs on every phrase the app, the report and the charts show.

The text lives in ``terms/*.md``, one file per topic, so that it can be read and corrected without
touching code. Each entry is a heading, a few ``name: value`` lines, a blank line and its paragraphs::

    ## Risk-free rate
    id: risk_free_rate
    wiki: Risk-free rate
    labels: Risk-free rate (% a year) | Risk-free
    terms: risk-free rate

    What it is.

    How to use it here.

* ``wiki``: titles of Wikipedia articles (English), separated by ``|``.
* ``link``: another source, as ``[text](address)``.
* ``labels``: the exact phrases on the screen that the entry explains, besides its title. ``*`` stands for any
  text, ``#`` for a number and ``####`` for a year; ``phrase @ page`` limits a phrase to one page
  (``@ method_goals``).
* ``terms``: the phrases it explains inside running text. Without this line: the title and the labels of two
  words or more. A single ``-`` means none. ``~word`` is an everyday word: explained, but not underlined.

In ``assets.md`` the heading is the asset's key; the registry gives its name, and assets without a text of
their own get one from ``asset_entry``.

``tip`` gives an entry as Markdown for a tooltip; ``find`` looks a phrase up; ``payload`` and ``script`` feed
``hover.js``, which explains whatever phrase the pointer rests on, in the web app and in the HTML pages.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote

if TYPE_CHECKING:
    from efrontier.assets import AssetSpec

FOLDER = Path(__file__).with_name("terms")
HOVER_JS = Path(__file__).with_name("hover.js")
#: Topics in reading order: file stem and heading.
TOPICS = {
    "portfolio": "Portfolios and the frontier",
    "risk": "Risk and return",
    "estimation": "History and estimates",
    "luck": "Skill, luck and overfitting",
    "robust": "Robustness",
    "time": "Through time",
    "methods": "The fourteen methods",
    "money": "Currencies and interest rates",
    "data": "Assets and data",
    "assets": "The shared assets",
    "maths": "Mathematics and statistics",
    "app": "Finding your way in the app",
}
FIELDS = ("id", "wiki", "link", "labels", "terms")


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    topic: str
    paragraphs: tuple[str, ...]
    wiki: tuple[str, ...] = ()
    links: tuple[tuple[str, str], ...] = ()
    labels: tuple[str, ...] = ()
    terms: tuple[str, ...] = field(default=())

    def markdown(self, note: str = "", title: bool = True) -> str:
        """The entry as Markdown. ``note`` is a line of its own at the top, about the numbers or the choice at hand."""
        parts = [f"**{self.title}**"] if title else []
        if note:
            parts.append(f"*{' '.join(note.split())}*")
        parts += self.paragraphs
        parts.append(" · ".join(f"[{t}]({u})" for t, u in self.sources()))
        return "\n\n".join(p for p in parts if p)

    def sources(self) -> list[tuple[str, str]]:
        return [(f"Wikipedia: {t}", wikipedia(t)) for t in self.wiki] + list(self.links)


def wikipedia(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="/:,'!*").replace("(", "%28").replace(")", "%29")


def _split(value: str) -> tuple[str, ...]:
    r"""The parts of a line separated by ``|``. ``\|`` is a bar that belongs to the phrase, as in ``\|t\|``."""
    return tuple(x.strip().replace("\\|", "|") for x in re.split(r"(?<!\\)\|", value) if x.strip())


def parse(text: str, topic: str) -> list[Entry]:
    """The entries of one Markdown file."""
    out = []
    for block in re.split(r"(?m)^## +", text)[1:]:
        title, _, body = block.partition("\n")
        meta: dict[str, str] = {}
        lines = body.split("\n")
        while lines and lines[0].strip():
            name, sep, value = lines.pop(0).partition(":")
            if not sep or name.strip() not in FIELDS:
                raise ValueError(f"{topic}: '{title.strip()}' has a line that is not one of {', '.join(FIELDS)}: {name[:60]}")
            meta[name.strip()] = value.strip()
        paragraphs = tuple(" ".join(p.split()) for p in re.split(r"\n\s*\n", "\n".join(lines)) if p.strip())
        labels = _split(meta.get("labels", ""))
        if "terms" in meta or topic == "assets":
            terms = tuple(t for t in _split(meta.get("terms", "")) if t != "-")
        else:
            terms = tuple(t for t in (title.strip(), *labels) if " " in t and not re.search(r"[*#@()%|]", t))
        links = tuple((a, b) for a, b in re.findall(r"\[([^\]]+)\]\(([^)\s]+)\)", meta.get("link", "")))
        if "id" not in meta and topic != "assets":
            raise ValueError(f"{topic}: '{title.strip()}' has no id")
        out.append(Entry(meta.get("id") or title.strip(), title.strip(), topic, paragraphs, _split(meta.get("wiki", "")),
                         links, labels, terms))
    return out


# --------------------------------------------------------------------------- assets

#: What an asset of each type is, and the article about it.
KINDS = {
    "Stock": ("a share of a single company", "Stock"),
    "ETF": ("an exchange-traded fund: a basket of securities that trades like a single share", "Exchange-traded fund"),
    "Fund": ("a fund that invests the money of many people together", "Investment fund"),
    "Index": ("an index: a number that sums up a market and cannot be bought as such", "Stock market index"),
    "Bond": ("a bond: a loan that pays interest and is paid back on a set date", "Bond (finance)"),
    "Commodity": ("a raw material", "Commodity"),
    "Currency pair": ("the price of one currency in another", "Currency pair"),
    "Crypto": ("a cryptocurrency", "Cryptocurrency"),
    "Futures": ("a series of futures contracts, each replaced by the next before it ends", "Futures contract"),
    "FRED series": ("a series from FRED, the database of the Federal Reserve Bank of St. Louis", "Federal Reserve Economic Data"),
    "Synthetic": ("an invented asset whose price follows a formula", "Compound interest"),
    "Your data": ("an asset made from data that you added yourself", "Time series"),
    "Real estate": ("a real estate investment", "Real estate"),
    "Other": ("an asset without a type of its own", "Asset"),
}
#: How the assets of each category tend to behave.
BEHAVIOUR = {
    "equities": "Shares and share funds have earned more than bonds over long periods and have lost half of their value or "
                "more in bad times. Single companies swing far more than broad funds and can lose everything.",
    "bonds": "Bonds are calmer than shares. Their prices fall when interest rates rise, and more so the longer they run. "
             "Look at 2022 to see how much that can be.",
    "real_estate": "Listed property swings like shares and reacts to interest rates. Values that are estimated once a "
                   "month or quarter look much calmer than they are, so limit their weight.",
    "commodities": "Raw materials pay no interest and no dividends, and they can lose for a decade. They sometimes help "
                   "when inflation surprises and shares and bonds fall together.",
    "crypto": "Cryptocurrencies swing several times as much as shares and have repeatedly lost more than 80%. A small "
              "weight can supply a large part of the risk, so set a low maximum weight.",
    "currencies": "The price of a currency leaves out the interest you would earn on it, so the return is incomplete. "
                  "The rates between large currencies swing by about 8% to 10% a year, and nobody can predict them reliably.",
    "other": "The app does not know what stands behind this asset. If you know, give it a category, and look at its "
             "volatility and its correlation with the others before you use it.",
}
SOURCES = {"yahoo": "Yahoo Finance", "coingecko": "CoinGecko", "binance": "Binance", "fred": "FRED",
           "synthetic": "a formula", "manual": "your file", "csv": "a file on this computer"}


def _asset_labels(spec: AssetSpec) -> tuple[str, ...]:
    return (spec.key, spec.name, f"{spec.key} · {spec.name}")


def asset_entry(spec: AssetSpec) -> Entry:
    """An entry for an asset that has no text of its own in ``assets.md``, made from what the registry knows."""
    kind, wiki = KINDS.get(spec.instrument_type, KINDS["Other"])
    name = " ".join(re.sub(r"[\\`*_\[\]<>$]", " ", spec.name).split()) or spec.key
    first = (f"{name} is {kind}. It is listed under {spec.category_label.lower()}, and its prices are in "
             f"{spec.currency or 'the currency of its source'}. They come from {SOURCES.get(spec.provider, spec.provider)}"
             + (f" ({spec.symbol})." if spec.provider in ("yahoo", "coingecko", "binance", "fred", "synthetic") else "."))
    second = (BEHAVIOUR.get(spec.category or "other", BEHAVIOUR["other"])
              + " Before you give it a weight, check in the data notes how far its prices go back, because the "
                "shortest history among your assets limits the whole calculation.")
    return Entry(spec.key, f"{spec.key} · {name}" if name != spec.key else spec.key, "assets",
                 (first, second), (wiki,), labels=_asset_labels(spec))


_built: tuple | None = None  # the shared catalogue it was built for, the entries, the index and the payload


def _build() -> tuple[tuple, dict[str, Entry], dict, dict]:
    """Everything made from the texts, once: again only when the shared catalogue has changed."""
    global _built
    from efrontier.assets import load_catalogue

    shared = load_catalogue()  # the same object as long as the file has not changed
    if _built is None or _built[0] is not shared:
        entries = _entries(shared)
        ix = _index(entries)
        _built = (shared, entries, ix, {**ix, "entries": {k: entry_payload(e) for k, e in entries.items()}})
    return _built


def glossary() -> dict[str, Entry]:
    """Every entry by id, in reading order."""
    return _build()[1]


def _entries(catalogue: Iterable[AssetSpec]) -> dict[str, Entry]:
    from efrontier.assets import BUILTIN

    shared = {a.key: a for a in (*BUILTIN, *catalogue)}
    out: dict[str, Entry] = {}
    for topic in TOPICS:
        for e in parse((FOLDER / f"{topic}.md").read_text(encoding="utf-8"), topic):
            if e.id in out:
                raise ValueError(f"two glossary entries share the id '{e.id}'")
            if topic == "assets":
                spec = shared.pop(e.id, None)
                names = _asset_labels(spec) if spec else (e.id,)
                e = replace(e, title=names[-1], labels=(*names, *(x for x in e.labels if x not in names)))
            out[e.id] = e
        if topic == "assets":
            out.update({key: asset_entry(spec) for key, spec in shared.items() if key not in out})
    return out


def tip(key: str, note: str = "") -> str:
    """The tooltip of entry ``key``, as Markdown. An unknown key is an error: every phrase has an entry."""
    return glossary()[key].markdown(note)


# --------------------------------------------------------------------------- looking a phrase up


def norm(text: str) -> str:
    """A phrase as it is compared: one space between words, lower case, no marks around it. Same as in ``hover.js``."""
    text = " ".join(text.split())
    return (re.sub(r"^[\s■▶❚●○:.]+|[\s:.]+$", "", text) or text).lower()


def _pattern(label: str) -> str:
    """A label with ``*``, ``#`` or ``####`` as a regular expression that JavaScript reads the same way."""
    out = re.escape(norm(label)).replace(r"\*", ".+").replace(r"\#", "#").replace("####", r"(?:19|20)\d\d")
    out = out.replace("#", r"[-+−]?[\d.,]+")
    return "^" + re.sub(r"\\([ \-%&~#'\"<>=:,/!])", r"\1", out) + "$"


def index() -> dict:
    """Labels, page-bound labels, patterns and prose terms, each pointing to an entry id; and the quiet terms."""
    return _build()[2]


def _index(entries: dict[str, Entry]) -> dict:
    labels: dict[str, str] = {}
    pages: dict[str, dict[str, str]] = {}
    patterns: list[list[str]] = []
    terms: dict[str, str] = {}
    quiet: list[str] = []
    titles: dict[str, str] = {}
    assets: dict[str, str] = {}  # names from the shared catalogue: they must not override a term or stop the app
    for e in entries.values():
        if e.topic == "assets":
            for name in (e.title, *e.labels):
                assets.setdefault(norm(name), e.id)
        else:
            titles.setdefault(norm(e.title), e.id)
        for raw in e.labels if e.topic != "assets" else ():
            text, sep, page = raw.partition(" @ ")
            if "*" in text or "#" in text:
                patterns.append([_pattern(text), e.id, page.strip()])
            elif sep:
                pages.setdefault(page.strip(), {})[norm(text)] = e.id
            elif labels.setdefault(norm(text), e.id) != e.id:
                raise ValueError(f"'{text}' is a label of both '{labels[norm(text)]}' and '{e.id}'")
        for raw in e.terms:
            t = norm(raw.removeprefix("~"))
            if terms.setdefault(t, e.id) != e.id:
                raise ValueError(f"'{t}' is a term of both '{terms[t]}' and '{e.id}'")
            if raw.startswith("~"):
                quiet.append(t)
    return {"labels": {**assets, **titles, **labels}, "pages": pages, "patterns": patterns, "terms": terms, "quiet": quiet}


def explain(phrase: str, note: str = "", page: str = "") -> str | None:
    """The tooltip of a phrase that is only known at run time; without an entry, just the note."""
    e = find(phrase, page)
    return e.markdown(note) if e else note or None


def find(phrase: str, page: str = "") -> Entry | None:
    """The entry that explains a whole phrase on the screen, as ``hover.js`` finds it.

    A phrase without an entry is tried again without what stands in brackets at its end, "Base portfolio (Trading
    costs)", without a number there, "SPY 52%", and by the first of several joined names, "Risk parity ≈ GMV".
    """
    ix, p = index(), norm(phrase)
    for text in (p, re.sub(r" \([^()]*\)$", "", p), re.sub(r" [-+−]?[\d.,]+ ?%?$", "", p), re.split(r" [=≈] ", p)[0]):
        key = ix["pages"].get(page, {}).get(text) or ix["labels"].get(text)
        for scoped in (True, False):
            key = key or next((k for rx, k, pg in ix["patterns"] if (pg == page if scoped else not pg) and re.search(rx, text)), None)
        if key:
            return glossary()[key]
    return None


def search(query: str, limit: int = 40) -> list[Entry]:
    """Entries for a reader's words: an exact name first, then by title, by the phrases explained and by the text."""
    words = norm(query).split()

    def rank(e: Entry) -> int | None:
        names = [norm(x.removeprefix("~")) for x in (e.title, *e.labels, *e.terms)]
        if norm(query) in names:
            return -1
        title, phrases = names[0], " ".join(names)
        for place, text in enumerate((title, f"{title} {phrases}", f"{title} {phrases} {norm(' '.join(e.paragraphs))}")):
            if all(w in text for w in words):
                return place * 2 + (0 if title.startswith(words[0]) else 1)
        return None

    found = [(r, i, e) for i, e in enumerate(glossary().values()) if words and (r := rank(e)) is not None]
    return [e for _, _, e in sorted(found, key=lambda x: x[:2])[:limit]]


# --------------------------------------------------------------------------- the hover layer


def _html(paragraph: str) -> str:
    out = html.escape(paragraph, quote=False)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"\*(.+?)\*", r"<em>\1</em>", out)
    out = re.sub(r"`(.+?)`", r"<code>\1</code>", out)
    return re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', out)


def entry_payload(e: Entry) -> list:
    """An entry as ``hover.js`` takes it: title, HTML of the paragraphs, and its sources."""
    return [e.title, "".join(f"<p>{_html(p)}</p>" for p in e.paragraphs), e.sources()]


def payload(extra: Iterable[Entry] = ()) -> dict:
    """Everything ``hover.js`` needs. ``extra`` adds entries made at run time, such as a visitor's own assets."""
    base, extra = _build()[3], list(extra)
    if not extra:
        return base
    out = {**base, "entries": dict(base["entries"]), "labels": dict(base["labels"])}
    for e in extra:
        out["entries"].setdefault(e.id, entry_payload(e))
        for label in (e.title, *e.labels):
            out["labels"].setdefault(norm(label), e.id)
    return out


def script(extra: Iterable[Entry] = (), page: str = "") -> str:
    """A ``<script>`` element that explains the phrases of a stand-alone HTML page, offline.

    ``page`` is the app page whose own labels apply, such as ``through_time``.
    """
    data = json.dumps({**payload(extra), "page": page or "report"}, ensure_ascii=False, separators=(",", ":"))
    data = data.replace("<", "\\u003c")  # nothing in a name can end the element or open another
    return f"<script>\n{HOVER_JS.read_text(encoding='utf-8')}\nefrontierHover({data}, document.body);\n</script>"
