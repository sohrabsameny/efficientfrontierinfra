"""Languages: English, Arabic, Chinese (simplified) and Persian.

The English text in the code is the key of its translation in ``locale/<language>.json``::

    tr("{n} windows of {length}", n=24, length=tr("2 years"))    # in the language in use, now
    msg("'{key}' already exists; choose another key", key=key)  # English, translated when it is shown

``tr`` is for the code that shows something: the web app, the charts, the HTML pages. The rest of the package
speaks English through ``msg``, whose result is an ordinary English string that remembers its key and values. A
result can therefore be computed in one language and read in another: ``tr`` translates such a string, wherever it
ended up, together with the numbers (``number``), dates (``day``) and lists (``listing``) inside it. Commands, logs, JSON,
CSV and YAML keep the English text.

* ``{name}`` in a text stands for a value. ``{name|month|months}`` picks a word by number: two forms in English
  (one, other) and five in Arabic (one, two, few, many, other), with ``#`` for the number itself. Persian and
  Chinese need none. The ``%{y}`` of a chart's hover text is left alone.
* ``N_`` marks a text that is translated later, such as the title of a page in a table of titles.
* ``tr("From@@cause")``: one English word with several translations. What follows ``@@`` is never shown.

``python scripts/translations.py`` lists what is missing; the tests fail while anything is.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache, wraps
from pathlib import Path
from typing import TypeVar

FOLDER = Path(__file__).with_name("locale")
DOCS = Path(__file__).with_name("docs")
GUIDES = ("adding_assets", "method")
LRM = "\u200e"  # keeps a sign on the left of its number where the text runs from right to left
RLM = "\u200f"  # keeps a number on the left of the name in Latin letters before it
FSI, RLI, PDI = "\u2068", "\u2067", "\u2069"  # around a part of such a text that stays in one piece; RLI: from right to left
#: Characters that only steer the direction of a text.
CONTROLS = "\u200e\u200f\u2066\u2067\u2068\u2069"


@dataclass(frozen=True)
class Language:
    code: str
    name: str  # as its speakers write it
    english: str
    rtl: bool = False
    digits: str = "0123456789"
    decimal: str = "."
    group: str = ","
    percent: str = "%"
    comma: str = ", "  # between the items of a list
    semicolon: str = "; "
    space: str = " "  # between two sentences
    dot: str = " · "  # between the short parts of one line; a Persian zero looks like a dot
    months: tuple[str, ...] = ()
    full_date: str = "{d} {month} {y}"
    month_date: str = "{month} {y}"

    @property
    def native_digits(self) -> bool:
        return self.digits != "0123456789"


LANGUAGES = {x.code: x for x in (
    Language("en", "English", "English"),
    Language("ar", "العربية", "Arabic", rtl=True, comma="، ", semicolon="؛ ",
             months=("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر",
                     "ديسمبر")),
    Language("zh", "简体中文", "Simplified Chinese", comma="、", semicolon="；", space="", months=tuple(str(i) for i in range(1, 13)),
             full_date="{y}年{month}月{d}日", month_date="{y}年{month}月"),
    Language("fa", "فارسی", "Persian", rtl=True, digits="۰۱۲۳۴۵۶۷۸۹", decimal="٫", group="٬", percent="٪", comma="، ", semicolon="؛ ", dot="؛ ",
             months=("ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن", "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر")),
)}
_current: ContextVar[str] = ContextVar("efrontier_language", default="en")


def language() -> Language:
    """The language in use here."""
    return LANGUAGES[_current.get()]


def set_language(code: str) -> None:
    """Use a language from here on, in this thread or task."""
    if code not in LANGUAGES:
        raise ValueError(f"no language '{code}'; choose one of {', '.join(LANGUAGES)}")
    _current.set(code)


@contextmanager
def speaking(code: str) -> Iterator[Language]:
    """Use a language for the duration of a ``with`` block."""
    before = _current.get()
    set_language(code)
    try:
        yield LANGUAGES[code]
    finally:
        _current.set(before)


T = TypeVar("T")


def same_language(function: Callable[[], T]) -> Callable[[], T]:
    """``function`` for later, perhaps in another thread, in the language in use now: a download, for example."""
    code = _current.get()

    def run() -> T:
        with speaking(code):
            return function()

    return run


def in_english(function: Callable) -> Callable:
    """Makes ``function`` speak English whatever language is in use: for files that programs read."""

    @wraps(function)
    def run(*args, **kwargs):
        with speaking("en"):
            return function(*args, **kwargs)

    return run


def best_language(tag: str | None) -> str:
    """The language for a browser's setting such as ``fa-IR``; English when there is none for it."""
    code = (tag or "").replace("_", "-").split("-")[0].lower()
    return code if code in LANGUAGES else "en"


# --------------------------------------------------------------------------- texts that can be translated later


class Text(str):
    """An English text that remembers its key and its values."""

    key: str
    values: dict

    def __new__(cls, key: str, values: Mapping | None = None):
        self = super().__new__(cls, _fill(key, values or {}, LANGUAGES["en"]))
        self.key, self.values = key, dict(values or {})
        return self

    def __getnewargs__(self):
        return self.key, self.values


class Number(str):
    """A number written the English way, such as ``-5.2%``."""


class Day(str):
    """A date written the English way."""

    date: date
    style: str

    def __new__(cls, value: date, style: str = "iso"):
        value = value.date() if isinstance(value, datetime) else value
        self = super().__new__(cls, value.isoformat() if style == "iso" else value.strftime(style))
        self.date, self.style = value, style
        return self

    def __getnewargs__(self):
        return self.date, self.style


class Name(str):
    """A name inside a message, translated the way ``shown`` does it. A text that can be translated already stays itself."""

    def __new__(cls, value: str):
        return value if isinstance(value, (Text, Number, Day, Listing)) else super().__new__(cls, value)


class Listing(str):
    """Several items written the English way, such as ``SPY, AGG``."""

    items: tuple

    def __new__(cls, items: Iterable, separator: str | None = None):
        items = tuple(items)
        self = super().__new__(cls, (separator or ", ").join(str(i) for i in items))
        self.items, self.separator = items, separator
        return self

    def __getnewargs__(self):
        return self.items, self.separator


def N_(text: str) -> str:  # noqa: N802 - the usual name for this mark
    """Marks an English text that ``tr`` translates where it is shown."""
    return text


def msg(text: str, /, **values) -> Text:
    """An English message for ``tr`` to translate where it is shown."""
    return Text(text, values)


def number(value, spec: str = "") -> Number:
    """A number in one of Python's formats, such as ``number(0.052, ".1%")``."""
    return Number(format(value, spec))


def day(value: date | str, style: str = "iso") -> Day:
    """A date: ``iso`` (2024-01-31), or a ``strftime`` style for English such as ``%b %Y``."""
    return Day(date.fromisoformat(value) if isinstance(value, str) else value, style)


def listing(items: Iterable, separator: str | None = None) -> Listing:
    return Listing(items, separator)


def reason(error: BaseException) -> str:
    """The message of an error, still translatable. ``str(error)`` would give the bare English text."""
    return error.args[0] if error.args and isinstance(error.args[0], str) else str(error)


# --------------------------------------------------------------------------- showing


@lru_cache(maxsize=None)
def catalogue(code: str) -> dict[str, str]:
    """English text to translation."""
    path = FOLDER / f"{code}.json"
    texts = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return {key: steady(x) if _ARABIC_SCRIPT.search(x) else x for key, x in texts.items()} if LANGUAGES[code].rtl else texts


#: Code, addresses and values: what ``steady`` leaves alone in a text.
_KEPT = re.compile(r"(```.*?```|`[^`]*`|\]\([^)]*\)|https?://\S+|%?\{[^{}]*\}|\$[^$]*\$)", re.S)
#: What would be torn apart in a line from right to left: a signed number, 95% (in Arabic; ۹۵٪ is right as it comes), a word that
#: begins with a sign such as ``.xlsx`` or ``^GSPC``, a date such as 2024-01-31 and a formula that begins with a number, such as
#: ``1/(T-1)``, 10⁻³ or ``1 EUR = 1.10 USD``.
_TORN = re.compile(rf"(?:(?<![-\w%٪.,:/+−±=^€$£¥~{CONTROLS}])|(?<=(?<!\w)و))(?=[-+−±.=^€$£¥~]+[\dA-Za-z]|\d{{4}}-\d\d-\d\d|\d[\d.,]*(?:%|[/^.]\(?[A-Za-z]|[⁰¹²³⁴-⁹⁻])|\d[\d.,]*(?: [A-Z]{{3}})? [=×÷] )")
#: A comma between two names in Latin letters. Without a mark after it the names would run from left to right, last one first.
_BETWEEN = re.compile(r"(?<=[\w)\]%])(?<![\u0600-\u06ff])([،؛])(?=\s?[(A-Za-z])")
#: The place between a name in Latin letters and its value, such as ``SPY 52%`` or ``DSR 0.9``. Without a mark there the two
#: would run from left to right, the value first. ``S&P 500`` is one name: its number has other digits or no percent sign.
_VALUE = re.compile(rf"(?:(?<=[\w)] )(?<![\u0600-\u06ff] )|(?<=</b> )|(?<=</span> ))(?={LRM}?(?:[۰-۹]|\d[\d.,]*%))")
_ARABIC_SCRIPT = re.compile("[\u0600-\u06ff]")


def steady(text: str) -> str:
    """A translated text that runs from right to left, with the numbers, names and formulas in it kept in order."""
    return "".join(x if i % 2 else _VALUE.sub(RLM, _BETWEEN.sub("\\1" + RLM, _TORN.sub(LRM, x)))
                   for i, x in enumerate(_KEPT.split(text)))


def guide(name: str) -> str:
    """One of the ``GUIDES`` in ``docs``, as Markdown."""
    lang = language()
    path = DOCS / f"{name}.{lang.code}.md"
    text = (path if path.is_file() else DOCS / f"{name}.md").read_text(encoding="utf-8")
    return steady(text) if lang.rtl else text


def guide_headings(code: str) -> list[str]:
    """The headings of the guides in a language, in the same order in each."""
    with speaking(code):
        text = "\n".join(re.sub(r"(?s)```.*?```", "", guide(name)) for name in GUIDES)
    return re.findall(r"(?m)^#+ +(.+)$", text)


#: Texts that were asked for in a language that lacks them, for the tests.
missing: set[tuple[str, str]] = set()


def tr(text, /, **values) -> str:
    """``text`` in the language in use: an English text of the catalogue, or anything that ``msg``, ``number``, ``day`` or
    ``listing`` made, or an error raised with such a message."""
    lang = language()
    return _show(reason(text) if isinstance(text, BaseException) else text, lang, values)


def _show(value, lang: Language, values: Mapping | None = None) -> str:
    if value is None:
        return ""
    if isinstance(value, Number):
        return _number(value, lang)
    if isinstance(value, Name):
        return shown(str(value))
    if isinstance(value, Day):
        return _date(value, lang)
    if isinstance(value, Listing):
        between = lang.comma if value.separator is None else lang.semicolon if value.separator == "; " else value.separator
        return between.join(_part(i, lang) for i in value.items)
    if isinstance(value, Text):
        key, values = value.key, value.values
    elif isinstance(value, str):
        key = value
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        return _number(str(value), lang)
    else:
        return str(value)
    if lang.code == "en":
        return _fill(key, values or {}, lang)
    found = catalogue(lang.code).get(key)
    if found is None and _WORDS.search(_PLACE.sub("", key)):
        missing.add((lang.code, key))
    return _fill(key if found is None else found, values or {}, lang)


_PLACE = re.compile(r"(?<!%)\{(\w+)((?:\|[^{}|]*)+)?\}")
#: Chinese has a space beside a number or a Latin word, but none between two Chinese characters: after a value was put in.
_HAN_GAP = re.compile("(?<=[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]) (?=[\u3000-\u303f\u3400-\u9fff\uff00-\uffef])")
_LATIN = re.compile(r"[A-Za-z]")
_WORDS = re.compile(r"[A-Za-z]{2,}")


def _part(value, lang: Language) -> str:
    """A value inside a text. A name with Latin letters is kept together where the text runs from right to left."""
    if isinstance(value, Name):
        value = shown(str(value))
    elif isinstance(value, (Text, Number, Day, Listing)) or not isinstance(value, str):
        return _show(value, lang)
    if not lang.rtl or not _LATIN.search(value):
        return str(value)
    return f"{RLI if _ARABIC_SCRIPT.search(value) else FSI}{value}{PDI}"  # "DRO" and a word of the language: right to left


#: A name in Latin letters and a space: a number after them would run on from left to right and so come first in a line from
#: right to left. ``DSR 73.6%`` is a name and its value, unlike ``S&P 500``.
_AFTER_NAME = re.compile(r"(?:[A-Za-z]\d*|[₀-₉)]) $")


def _after_name(text: str) -> bool:
    """Whether a number that follows ``text`` needs a mark to keep its place in a line from right to left."""
    return bool(_AFTER_NAME.search(text)) and text.count("`") % 2 == 0


def _fill(text: str, values: Mapping, lang: Language) -> str:
    text = text.partition("@@")[0]  # "From@@cause": what follows tells apart texts that are the same in English
    if not values:
        return text

    def put(m: re.Match) -> str:
        name, forms = m.group(1), m.group(2)
        if name not in values:
            return m.group(0)
        if text[: m.start()].endswith("]("):
            return str(values[name])  # the address of a link
        shown = _part(values[name], lang)
        if lang.rtl and isinstance(values[name], (Number, int, float)) and _after_name(text[: m.start()]):
            shown = RLM + shown
        if not forms:
            return shown
        words = forms[1:].split("|")
        return words[min(_form(values[name], lang.code), len(words) - 1)].replace("#", shown)

    out = _PLACE.sub(put, text)
    return _HAN_GAP.sub("", out) if lang.code == "zh" else out


def _form(value, code: str) -> int:
    """Which form of a word goes with a number: 0 for the first form, and so on."""
    x = float(str(value).replace(",", ""))
    if code == "ar":
        whole = int(x) if x == int(x) else None
        if whole is None:
            return 4
        return 0 if whole == 1 else 1 if whole == 2 else 2 if 3 <= whole % 100 <= 10 else 3 if whole % 100 >= 11 else 4
    return 0 if x == 1 else 1


def _number(text: str, lang: Language) -> str:
    """A number written the English way, in the digits and signs of the language."""
    text = str(text)
    if lang.native_digits:
        signs = {".": lang.decimal, ",": lang.group, "%": lang.percent, "-": "−"}
        text = "".join(signs.get(c) or (lang.digits[int(c)] if c in "0123456789" else c) for c in text)
    return LRM + text if lang.rtl and (text[:1] in "-+−±" or text[-1:] == "%") else text


def _date(value: Day, lang: Language) -> str:
    if lang.code == "en":
        return str(value)
    form = lang.full_date if value.style == "iso" or "%d" in value.style else lang.month_date
    d = value.date
    return form.format(d=_number(str(d.day), lang), month=lang.months[d.month - 1], y=_number(str(d.year), lang))


_forms: dict[str, tuple[re.Pattern, bool]] = {}
_NUMERAL = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?%?")


def form(text: str, anything: bool = False) -> Callable[..., str]:
    """A name with values inside, such as ``form("Schur (dial {dial})")``.

    The result makes plain English names. ``shown`` still translates them after they were columns of a table or keys in
    a JSON file, where a string loses what ``msg`` remembers. The values are numbers or names that have a translation, or
    ``anything``, such as the key of an asset.
    """
    places = _PLACE.split(text)  # text, name, None, text, ...
    pattern = "".join(f"(?P<{x}>.+)" if i % 3 == 1 else re.escape(x or "") for i, x in enumerate(places))
    _forms[text] = re.compile(pattern), anything
    return lambda **values: _fill(text, values, LANGUAGES["en"])


def shown(name) -> str:
    """A name in the language in use where there is a translation, and otherwise as it is: a visitor may have typed it."""
    if type(name) is not str:
        return tr(name)
    lang = language()
    if lang.code == "en":
        return name
    known = _known(name, lang)
    return name if known is None else known


def _known(name: str, lang: Language) -> str | None:
    """The translation of a name that the package made, or None."""
    found = catalogue(lang.code).get(name)
    if found is not None:
        return found
    for text, (pattern, anything) in _forms.items():
        m = pattern.fullmatch(name)
        values = {k: Number(v) if _NUMERAL.fullmatch(v) else _known(v, lang) or (v if anything else None)
                  for k, v in m.groupdict().items()} if m else {}
        if values and None not in values.values():
            return _show(Text(text, values), lang)
    return None


def sentences(*texts: str) -> str:
    """Whole sentences, already in the language in use, one after another."""
    return language().space.join(x for x in texts if x)


def dotted(texts: Iterable[str]) -> str:
    """Short parts of one line, already in the language in use."""
    lang = language()
    return lang.dot.join(right_to_left(x) if lang.rtl else x for x in texts)


def right_to_left(text: str) -> str:
    """A line or a part of one that runs from right to left and stays in one piece, whatever it begins with."""
    if isolated(text):
        return text
    return f"{RLI}{RLM}{_VALUE.sub(RLM, text)}{PDI}"  # the first mark keeps the first digit with the others in Chrome


def isolated(text: str) -> bool:
    """Whether ``right_to_left`` has been around the whole text."""
    depth = 0
    for i, c in enumerate(text):
        depth += (c in f"\u2066{RLI}{FSI}") - (c == PDI)
        if depth <= 0:
            return i > 0 and i == len(text) - 1 and text[0] == RLI
    return False


def plain(text: str) -> str:
    """``text`` without the invisible marks for its direction."""
    return re.sub(f"[{CONTROLS}]", "", text)
