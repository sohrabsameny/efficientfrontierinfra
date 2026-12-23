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

``terms/ar``, ``terms/zh`` and ``terms/fa`` hold the same entries in Arabic, Chinese and Persian, each with its heading, its
``id``, its ``terms`` and its paragraphs. The rest follows from the English entry: its links lead to the article in that
language (``wiki.json``) where there is one, and its labels are the translations of the English labels, taken from the
catalogue of the web app's texts.

``tip`` gives an entry as Markdown for a tooltip; ``find`` looks a phrase up; ``payload`` and ``script`` feed
``hover.js``, which explains whatever phrase the pointer rests on, in the web app and in the HTML pages. All of them
answer in the language in use.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote

from ..i18n import (
    CONTROLS,
    N_,
    catalogue,
    guide_headings,
    language,
    msg,
    sentences,
    shown,
    speaking,
    steady,
    tr,
)
from ..typography import font

if TYPE_CHECKING:
    from efrontier.assets import AssetSpec

FOLDER = Path(__file__).with_name("terms")
HOVER_JS = Path(__file__).with_name("hover.js")
WIKI_FILE = Path(__file__).with_name("wiki.json")
#: Topics in reading order: file stem and heading.
TOPICS = {
    "portfolio": N_("Portfolios and the frontier"),
    "risk": N_("Risk and return"),
    "estimation": N_("History and estimates"),
    "luck": N_("Skill, luck and overfitting"),
    "robust": N_("Robustness"),
    "time": N_("Through time"),
    "methods": N_("The fourteen methods"),
    "money": N_("Currencies and interest rates"),
    "data": N_("Assets and data"),
    "assets": N_("The shared assets"),
    "maths": N_("Mathematics and statistics"),
    "app": N_("Finding your way in the app"),
}
FIELDS = ("id", "wiki", "link", "labels", "terms")
#: What may stand right before and after a term inside a sentence, as regular expressions for ``hover.js``: a plural ending
#: in English and Persian, "and", "in", "the" and the like and a case ending in Arabic, and any character in Chinese,
#: which has no spaces.
EDGES = {
    "en": (r"(?<![\p{L}\p{N}_])", r"(?:s|es)?(?![\p{L}\p{N}_])"),
    "ar": (
        r"(?<![\p{L}\p{N}_])[وف]??(?:[بكل]??(?:ال)??|لل)",
        r"(?:\u064b\u0627|[\u064b-\u0652])?(?![\p{L}\p{N}_\u064b-\u0652])",
    ),
    "zh": (r"(?<!\w(?=\w))", r"(?!(?<=\w)\w)"),
    "fa": (r"(?<![\p{L}\p{N}_])", r"(?:\u200c?(?:ها|های|هایی|هایش|هایشان|هایتان|ی|ای|اش|شان|تان))?(?![\p{L}\p{N}_])"),
}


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
        return [_article(t) for t in self.wiki] + list(self.links)


@lru_cache(maxsize=1)
def _articles() -> dict[str, dict[str, list[str]]]:
    """English article titles to the title and the page of the same article in the other languages."""
    return json.loads(WIKI_FILE.read_text(encoding="utf-8")) if WIKI_FILE.is_file() else {}


def _article(title: str) -> tuple[str, str]:
    """The name and the address of a Wikipedia article: in the language in use, or in English where there is none."""
    code = language().code
    own = _articles().get(title, {}).get(code)
    if own:
        return tr("Wikipedia: {title}", title=own[0]), wikipedia(own[-1], code)
    return (tr("Wikipedia: {title}", title=title) if code == "en" else
            tr("Wikipedia in English: {title}", title=title)), wikipedia(title)


def wikipedia(title: str, code: str = "en") -> str:
    folder = "zh-cn" if code == "zh" else "wiki"  # the Chinese Wikipedia writes in the variant of its address
    page = quote(title.replace(" ", "_"), safe="/:,'!*").replace("(", "%28").replace(")", "%29")
    return f"https://{code}.wikipedia.org/{folder}/{page}"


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
    "Stock": (msg("a share of a single company"), "Stock"),
    "ETF": (msg("an exchange-traded fund: a basket of securities that trades like a single share"), "Exchange-traded fund"),
    "Fund": (msg("a fund that invests the money of many people together"), "Investment fund"),
    "Index": (msg("an index: a number that sums up a market and cannot be bought as such"), "Stock market index"),
    "Bond": (msg("a bond: a loan that pays interest and is paid back on a set date"), "Bond (finance)"),
    "Commodity": (msg("a raw material"), "Commodity"),
    "Currency pair": (msg("the price of one currency in another"), "Currency pair"),
    "Crypto": (msg("a cryptocurrency"), "Cryptocurrency"),
    "Futures": (msg("a series of futures contracts, each replaced by the next before it ends"), "Futures contract"),
    "FRED series": (msg("a series from FRED, the database of the Federal Reserve Bank of St. Louis"),
                    "Federal Reserve Economic Data"),
    "Synthetic": (msg("an invented asset whose price follows a formula"), "Compound interest"),
    "Your data": (msg("an asset made from data that you added yourself"), "Time series"),
    "Real estate": (msg("a real estate investment"), "Real estate"),
    "Other": (msg("an asset without a type of its own"), "Asset"),
}
#: How the assets of each category tend to behave.
BEHAVIOUR = {
    "equities": msg("Shares and share funds have earned more than bonds over long periods and have lost half of "
                    "their value or more in bad times. Single companies swing far more than broad funds and can lose "
                    "everything."),
    "bonds": msg("Bonds are calmer than shares. Their prices fall when interest rates rise, and more so the longer "
                 "they run. Look at 2022 to see how much that can be."),
    "real_estate": msg("Listed property swings like shares and reacts to interest rates. Values that are estimated "
                       "once a month or quarter look much calmer than they are, so limit their weight."),
    "commodities": msg("Raw materials pay no interest and no dividends, and they can lose for a decade. They "
                       "sometimes help when inflation surprises and shares and bonds fall together."),
    "crypto": msg("Cryptocurrencies swing several times as much as shares and have repeatedly lost more than 80%. A "
                  "small weight can supply a large part of the risk, so set a low maximum weight."),
    "currencies": msg("The price of a currency leaves out the interest you would earn on it, so the return is "
                      "incomplete. The rates between large currencies swing by about 8% to 10% a year, and nobody "
                      "can predict them reliably."),
    "other": msg("The app does not know what stands behind this asset. If you know, give it a category, and look at "
                 "its volatility and its correlation with the others before you use it."),
}
SOURCES = {"yahoo": "Yahoo Finance", "coingecko": "CoinGecko", "binance": "Binance", "fred": "FRED",
           "synthetic": msg("a formula"), "manual": msg("your file"), "csv": msg("a file on this computer")}
#: The categories inside a sentence.
LISTED = {"equities": msg("equities"), "bonds": msg("bonds and cash"), "real_estate": msg("real estate"),
          "commodities": msg("commodities"), "crypto": msg("crypto"), "currencies": msg("currencies"), "other": msg("other")}


def _asset_labels(spec: AssetSpec) -> tuple[str, ...]:
    name = shown(spec.name)
    return tuple(dict.fromkeys((spec.key, spec.name, name, f"{spec.key} · {name}")))


def asset_entry(spec: AssetSpec) -> Entry:
    """An entry for an asset that has no text of its own in ``assets.md``, made from what the registry knows."""
    kind, wiki = KINDS.get(spec.instrument_type, KINDS["Other"])
    name = " ".join(re.sub(r"[\\`*_\[\]<>$]", " ", shown(spec.name)).split()) or spec.key
    source = SOURCES.get(spec.provider, spec.provider)
    if spec.provider in ("yahoo", "coingecko", "binance", "fred", "synthetic"):
        source = msg("{source} ({details})", source=source, details=spec.symbol)
    first = tr("{name} is {kind}. It is listed under {category}, and its prices are in {currency}. They come from "
               "{source}.", name=name, kind=kind, category=LISTED[spec.category or "other"], source=source,
               currency=spec.currency or msg("the currency of its source"))
    second = sentences(tr(BEHAVIOUR.get(spec.category or "other", BEHAVIOUR["other"])),
                       tr("Before you give it a weight, check in the data notes how far its prices go back, because "
                          "the shortest history among your assets limits the whole calculation."))
    return Entry(spec.key, f"{spec.key} · {name}" if name != spec.key else spec.key, "assets",
                 (first, second), (wiki,), labels=_asset_labels(spec))


#: By language: the shared catalogue it was built for, the entries, the index and the payload.
_built: dict[str, tuple] = {}


def _build(code: str | None = None) -> tuple[tuple, dict[str, Entry], dict, dict]:
    """Everything made from the texts of a language, once: again only when the shared catalogue has changed."""
    from efrontier.assets import load_catalogue

    code = code or language().code
    shared = load_catalogue()  # the same object as long as the file has not changed
    if code not in _built or _built[code][0] is not shared:
        with speaking(code) as lang:
            if code == "en":
                entries = _entries(shared)
                ix = _index(entries)
            else:
                english = _build("en")
                entries = _translated(english[1], shared)
                ix = _translated_index(english[1], english[2], entries)
            data = {**ix, "entries": {k: entry_payload(e) for k, e in entries.items()}, "edges": EDGES[code], "rtl": lang.rtl}
            if code != "en":
                data["font"] = font(digits=False)
        _built[code] = (shared, entries, ix, data)
    return _built[code]


def glossary() -> dict[str, Entry]:
    """Every entry by id, in reading order, in the language in use."""
    return _build()[1]


def _entries(shared_assets: Iterable[AssetSpec]) -> dict[str, Entry]:
    from efrontier.assets import BUILTIN

    shared = {a.key: a for a in (*BUILTIN, *shared_assets)}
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


def _translated(english: dict[str, Entry], shared_assets: Iterable[AssetSpec]) -> dict[str, Entry]:
    """The entries in the language in use. One that has no translation yet stays in English."""
    from efrontier.assets import BUILTIN

    texts: dict[str, Entry] = {}
    for topic in TOPICS:
        path = FOLDER / language().code / f"{topic}.md"
        if path.is_file():
            for e in parse(path.read_text(encoding="utf-8"), topic):
                texts[e.id] = (replace(e, title=steady(e.title), paragraphs=tuple(steady(p) for p in e.paragraphs))
                               if language().rtl else e)
    shared = {a.key: a for a in (*BUILTIN, *shared_assets)}
    out = {}
    for key, e in english.items():
        own = texts.get(key)
        if e.topic == "assets" and key in shared:
            names = _asset_labels(shared[key])
            out[key] = (replace(e, title=names[-1], paragraphs=own.paragraphs, labels=names, terms=own.terms) if own else
                        asset_entry(shared[key]))
        else:
            out[key] = replace(e, title=own.title, paragraphs=own.paragraphs, labels=(), terms=own.terms) if own else e
    return out


def tip(key: str, note: str = "") -> str:
    """The tooltip of entry ``key``, as Markdown. An unknown key is an error: every phrase has an entry."""
    return glossary()[key].markdown(note)


# --------------------------------------------------------------------------- looking a phrase up


_WESTERN = {**str.maketrans("۰۱۲۳۴۵۶۷۸۹٫٬٪", "0123456789.,%"), **dict.fromkeys(map(ord, CONTROLS))}


def norm(text: str) -> str:
    """A phrase as it is compared: one space between words, lower case, digits 0 to 9, no marks around it or for its
    direction. Same as in ``hover.js``."""
    text = " ".join(text.translate(_WESTERN).split())
    return (re.sub(r"^[\s■▶❚●○:.：。]+|[\s:.：。]+$", "", text) or text).lower()


def _pattern(label: str) -> str:
    """A label with ``*``, ``#`` or ``####`` as a regular expression that JavaScript reads the same way."""
    out = re.escape(norm(label)).replace(r"\*", ".+").replace(r"\#", "#").replace("####", r"(?:19|20)\d\d")
    out = out.replace("#", r"[-+−]?[\d.,]+")
    return "^" + re.sub(r"\\([ \-%&~#'\"<>=:,/!])", r"\1", out) + "$"


def index() -> dict:
    """Labels, page-bound labels, patterns and prose terms, each pointing to an entry id; and the quiet terms."""
    return _build()[2]


_PLACE = re.compile(r"(?<!%)\{\w+(?:\|[^{}]*)?\}")
#: What may stand in a place of a text, with the sign for it in a label: any text, a number, a year or a month.
_SAMPLES = {"x y": "*", "1": "#", "2024": "####", "Jun 2026": "* ####"}


def _translated_index(originals: dict[str, Entry], english: dict, entries: dict[str, Entry]) -> dict:
    """The index of the language in use: a text of the web app or a heading of a guide belongs to the entry of its English
    original."""
    base = _index({k: replace(e, labels=e.labels if e.topic == "assets" else ()) for k, e in entries.items()})
    labels: dict[str, str] = {}
    pages: dict[str, dict[str, str]] = {}
    patterns: list[list[str]] = []
    texts = catalogue(language().code)

    def put(label: str, key: str, page: str = "") -> None:
        if "*" in label or "#" in label:
            patterns.append([_pattern(label), key, page])
        else:
            (pages.setdefault(page, {}) if page else labels).setdefault(norm(label), key)

    scoped = {*english["pages"], *(p for _, _, p in english["patterns"] if p)}
    for text, translation in texts.items():
        if len(text) > 180:
            continue
        samples = {norm(_PLACE.sub(x, text.partition("@@")[0])): sign for x, sign in _SAMPLES.items()}
        for page in ("", *scoped):
            key, sign = next(((k, sign) for x, sign in samples.items() if (k := _whole(english, x, page, page != ""))), ("", ""))
            if key in entries:
                put(_PLACE.sub(sign, translation), key, page)
    for text, translation in zip(guide_headings("en"), guide_headings(language().code)):
        key = _whole(english, norm(text))
        if key in entries:
            put(translation, key)
    # Labels that the app puts together or shows as they are: "USD · US dollar", "CNY", ❚❚, yahoo:SPY and dates.
    for key, e in originals.items():
        for raw in e.labels if e.topic != "assets" and key in entries else ():
            text, _, page = raw.partition(" @ ")
            parts = [texts.get(p) or (p if re.fullmatch(r"[a-z]+:\*", p) or not re.search("[a-z]{3}", p) else "")
                     for p in text.split(" · ")]
            if text not in texts and all(parts):
                put(" · ".join(parts), key, page)
            if text == "####-#-#":  # the same day as people write it
                put(language().full_date.format(d="#", month="*", y="####"), key, page)
    return {**base, "labels": {**base["labels"], **labels}, "pages": pages, "patterns": patterns}


def _forms(term: str) -> tuple[str, ...]:
    """The spellings of a term. In Arabic one with its article means that word only with the article, "the frontier", which
    melts into the preposition "to" before it; one without it is found with and without, through ``EDGES``."""
    return (term, f"لل{term[2:]}") if language().code == "ar" and term.startswith("ال") else (term,)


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
            for t in _forms(norm(raw.removeprefix("~"))):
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
    """The entry that explains a whole phrase on the screen, as ``hover.js`` finds it: a phrase in the language in use, or an
    English one from the code.

    A phrase without an entry is tried again without what stands in brackets at its end, "Base portfolio (Trading
    costs)", without a number there, "SPY 52%", and by the first of several joined names, "Risk parity ≈ GMV".
    """
    key = _find(index(), phrase, page) or (None if language().code == "en" else _find(_build("en")[2], phrase, page))
    return glossary()[key] if key else None


def _find(ix: dict, phrase: str, page: str = "") -> str | None:
    p = norm(phrase)
    for text in (p, re.sub(r" \([^()]*\)$|（[^（）]*）$", "", p), re.sub(r" [-+−]?[\d.,]+ ?%?$", "", p),
                 re.split(r" [=≈] ", p)[0]):
        key = _whole(ix, text, page)
        if key:
            return key
    return None


def _whole(ix: dict, text: str, page: str = "", only_page: bool = False) -> str | None:
    """The entry of a phrase as it stands: the page's own labels first, then the rest unless ``only_page``."""
    own = ix["pages"].get(page, {}).get(text) if page else None
    key = own or (None if only_page else ix["labels"].get(text))
    for scoped in (True, False) if not only_page else (True,):
        key = key or next((k for rx, k, pg in ix["patterns"]
                           if (pg and pg == page if scoped else not pg) and re.search(rx, text)), None)
    return key


def search(query: str, limit: int = 40) -> list[Entry]:
    """Entries for a reader's words: an exact name first, then by title, by the phrases explained and by the text."""
    words = norm(query).split()
    english = _build("en")[1] if language().code != "en" else {}

    def rank(e: Entry) -> int | None:
        also = english.get(e.id, e) if english else None  # an English name finds the entry in every language
        names = [norm(x.removeprefix("~")) for x in (e.title, *e.labels, *e.terms,
                                                     *((also.title, *also.labels, *also.terms) if also else ()))]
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
