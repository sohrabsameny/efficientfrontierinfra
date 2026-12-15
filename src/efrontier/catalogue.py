"""Shared asset catalogue: public market symbols that anyone can suggest and the maintainer approves.

The catalogue ships with the package as ``catalogue.json`` and sits between the built-in assets
and each user's own (see ``efrontier.assets.load_catalogue``), so every visitor of the public
app sees its entries. Only public data can enter it, never anyone's own: market symbols (Yahoo
Finance, Binance, CoinGecko), FRED series, and synthetic assets built on them (a fixed yearly
growth, see ``efrontier.data.synthetic``).

How an asset gets in:

1. A visitor selects one of their assets on the *Your assets* page and opens a prefilled GitHub
   issue (``suggestion_url``). A GitHub account is needed.
2. The ``catalogue`` workflow reads the issue (``parse_issue_form``), checks the definition
   (``validate_suggestion``) and that the symbol returns recent prices (``check_prices``), and
   comments with the result.
3. The maintainer adds the ``approved`` label. The workflow checks again, writes the entry into
   ``catalogue.json`` (``add_entry``), commits it to ``main`` and closes the issue. The hosted
   app redeploys from that commit.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import urlencode

from pydantic import ValidationError

from .assets import (ASSET_CLASSES, BUILTIN, CATALOGUE_FILE, CATEGORIES, CATEGORY_LABELS, KEY_PATTERN, AssetSpec,
                     load_catalogue)
from .data import MARKET_PROVIDERS, CurrencyConverter, PriceCache, normalise_currency
from .data.base import DataSource
from .data.currency import MINOR_UNITS
from .data.synthetic import SYMBOLS as SYNTHETIC_SYMBOL
from .data.synthetic import parse_symbol
from .errors import EfrontierError, InputError
from .frequency import PUBLICATION_LAG_DAYS, detect_frequency

REPOSITORY = "sohrabsameny/efficientfrontierinfra"
REPO_URL = f"https://github.com/{REPOSITORY}"
ISSUE_TEMPLATE = "asset-suggestion.yml"
TITLE_PREFIX = "Asset suggestion: "
SUGGESTIONS_URL = f"{REPO_URL}/issues?q=label%3Aasset-suggestion"
#: Providers whose symbols can be shared: public data, and fixed growth built on it.
SHAREABLE_PROVIDERS = (*MARKET_PROVIDERS, "synthetic")
#: A symbol must return at least this many prices, the last one no older than ``MAX_AGE_DAYS``
#: (longer for series published monthly or quarterly, which arrive weeks after the period ends).
MIN_OBSERVATIONS = 30
MAX_AGE_DAYS = 30
MAX_AGE_BY_FREQUENCY = PUBLICATION_LAG_DAYS
MAX_ALIASES = 8

_SYMBOLS = {
    "yahoo": re.compile(r"^\^?[A-Za-z0-9][A-Za-z0-9.\-=]{0,29}$"),
    "binance": re.compile(r"^[A-Z0-9]{5,20}$"),
    "coingecko": re.compile(r"^[a-z0-9][a-z0-9\-]{0,59}$"),
    "fred": re.compile(r"^[A-Z0-9_]{1,40}$"),
    "synthetic": SYNTHETIC_SYMBOL,
}
# Plain text only: letters of any script, digits, spaces, light punctuation and ticker signs
# (GC=F, ^GSPC); no markdown or HTML. Links are what markdown would make clickable.
_TEXT = re.compile(r"^[\w^][\w .,&()'/+\-:=^%]*$")
_NOTE = re.compile(r"^[\w^][\w .,&()'/+\-:;%=^]*$")
_CURRENCY = re.compile(r"^[A-Za-z]{3,5}$")
_LINK = re.compile(r"https?:|www\.|://", re.IGNORECASE)
_EMPTY = {"", "_no response_", "none", "n/a", "-"}


# --------------------------------------------------------------------------- suggesting


def shareable(spec: AssetSpec) -> bool:
    """True for an asset defined by a public market symbol: one that could join the catalogue."""
    return spec.provider in SHAREABLE_PROVIDERS


def in_catalogue(spec: AssetSpec, shared: Iterable[AssetSpec] | None = None) -> AssetSpec | None:
    """The built-in or catalogue entry with the same key or the same provider symbol, if any."""
    pool = list(shared) if shared is not None else [*BUILTIN, *load_catalogue()]
    for entry in pool:
        if entry.key.lower() == spec.key.lower() or (entry.provider, entry.symbol) == (spec.provider, spec.symbol):
            return entry
    return None


def _clean(text: str | None, pattern: re.Pattern, limit: int) -> str:
    text = " ".join(str(text or "").split())[:limit]
    return text if text and pattern.match(text) and not _LINK.search(text) else ""


def evidence_text(evidence: Mapping[str, Any]) -> str:
    return (f"{evidence.get('observations')} prices from {evidence.get('first_date')} to {evidence.get('last_date')}"
            + (f", quoted in {evidence['currency']}" if evidence.get("currency") else "")
            + (f" (checked on {evidence['checked_on']})" if evidence.get("checked_on") else ""))


def suggestion_url(spec: AssetSpec, evidence: Mapping[str, Any] | None = None) -> str:
    """Address of a new GitHub issue with the suggestion form filled in for ``spec``.

    Free text that would not pass the check (a link, markdown, an over-long note) is left out, so
    the visitor sees an empty field to fill rather than a form that is bound to be refused.
    """
    if not shareable(spec):
        raise InputError(f"'{spec.key}' uses your own data ({spec.provider}); only public market symbols can be shared")
    aliases = [a for a in (_clean(a, _TEXT, 40) for a in spec.aliases) if a][:MAX_ALIASES]
    params = {
        "template": ISSUE_TEMPLATE,
        "title": TITLE_PREFIX + spec.key,
        "key": spec.key,
        "provider": spec.provider,
        "symbol": spec.symbol,
        "name": _clean(spec.name, _TEXT, 80),
        "asset_class": spec.asset_class,
        "category": spec.category or "",
        "currency": spec.currency or "",
        "aliases": ", ".join(aliases),
        "notes": _clean(spec.notes, _NOTE, 300),
        "evidence": evidence_text(evidence) if evidence else "",
    }
    return f"{REPO_URL}/issues/new?{urlencode({k: v for k, v in params.items() if v})}"


# --------------------------------------------------------------------------- reading an issue


def form_labels(form: Mapping[str, Any]) -> dict[str, str]:
    """Map each field label of an issue form to its id, in the order of the form."""
    out = {}
    for element in form.get("body") or []:
        if element.get("type") in ("input", "textarea", "dropdown", "checkboxes") and element.get("id"):
            out[str(element["attributes"]["label"]).strip()] = str(element["id"])
    return out


def parse_issue_form(body: str, form: Mapping[str, Any]) -> dict[str, str]:
    """Field values of an issue created from ``form``, keyed by field id.

    GitHub writes every field, in the form's order, as a ``### Label`` heading followed by the
    answer (``_No response_`` when empty). A heading counts only when it is the next field in
    that order, so a ``### Label`` line typed inside an answer cannot replace an earlier field.
    """
    order = list(form_labels(form).items())
    values: dict[str, str] = {}
    current: str | None = None
    lines: list[str] = []
    position = 0

    def flush() -> None:
        if current is not None:
            text = "\n".join(lines).strip()
            values[current] = "" if text.lower() in _EMPTY else text

    for line in (body or "").replace("\r\n", "\n").split("\n"):
        heading = line[4:].strip() if line.startswith("### ") else None
        nxt = next((i for i in range(position, len(order)) if order[i][0] == heading), None) if heading else None
        if nxt is not None:
            flush()
            current, lines, position = order[nxt][1], [], nxt + 1
        elif current is not None:
            lines.append(line)
    flush()
    return values


# --------------------------------------------------------------------------- checking


def validate_suggestion(fields: Mapping[str, str], shared: Sequence[AssetSpec] | None = None) -> tuple[AssetSpec | None, list[str]]:
    """Check a suggested definition and return it as an ``AssetSpec``, with every problem found.

    ``shared`` holds the built-in and catalogue entries it must not duplicate (by default, the
    packaged ones).
    """
    pool = list(shared) if shared is not None else [*BUILTIN, *load_catalogue()]
    problems: list[str] = []

    def get(name: str) -> str:
        value = " ".join(str(fields.get(name) or "").split())
        return "" if value.lower() in _EMPTY else value

    key, provider, symbol = get("key"), get("provider").lower(), get("symbol")
    name, cls, currency = get("name"), get("asset_class").lower(), get("currency")
    category_raw = get("category").lower()
    categories = {**{c: c for c in CATEGORIES}, **{label.lower(): c for c, label in CATEGORY_LABELS.items()}}
    category = categories.get(category_raw.replace(" ", "_"), categories.get(category_raw)) if category_raw else None
    aliases_raw, notes = get("aliases"), get("notes")

    if not re.match(KEY_PATTERN, key):
        problems.append("the asset key must start with a letter or digit and use only letters, digits and . _ - = ^ + "
                        "(up to 40 characters)")
    if provider not in SHAREABLE_PROVIDERS:
        problems.append(f"the data provider must be one of {', '.join(SHAREABLE_PROVIDERS)}; your own data cannot be "
                        "shared")
    elif not _SYMBOLS[provider].match(symbol):
        problems.append(f"'{symbol[:60]}' does not look like a {provider} symbol")
    elif provider == "synthetic":
        try:
            spec_ = parse_symbol(symbol)
        except InputError as exc:
            problems.append(str(exc))
        else:
            if spec_.provider is not None and not _SYMBOLS[spec_.provider].match(spec_.symbol or ""):
                problems.append(f"'{spec_.symbol}' does not look like a {spec_.provider} symbol")
    if not name or len(name) > 80 or not _TEXT.match(name) or _LINK.search(name):
        problems.append("the name must be plain text of up to 80 characters, without links")
    if cls not in ASSET_CLASSES:
        problems.append(f"the asset class must be one of {', '.join(ASSET_CLASSES)}")
    if category_raw and category is None:
        problems.append(f"the category must be one of {', '.join(CATEGORIES)}, or empty to follow the asset class")
    if currency and not _CURRENCY.match(currency):
        problems.append("the quote currency must be a currency code such as USD, or empty")
    aliases = [a.strip() for a in aliases_raw.split(",") if a.strip()] if aliases_raw else []
    if len(aliases) > MAX_ALIASES:
        problems.append(f"give at most {MAX_ALIASES} other names")
    for alias in aliases:
        if len(alias) > 40 or not _TEXT.match(alias) or _LINK.search(alias):
            problems.append(f"the other name '{alias[:40]}' must be plain text of up to 40 characters, without links")
    if notes and (len(notes) > 300 or not _NOTE.match(notes) or _LINK.search(notes)):
        problems.append("the notes must be plain text of up to 300 characters, without links")

    taken = {e.key.lower(): e for e in pool}
    names = {a.lower(): e for e in pool for a in [e.key, *e.aliases]}
    if key.lower() in taken:
        problems.append(f"the key '{key}' is already in the catalogue ({taken[key.lower()].source_ref})")
    same = next((e for e in pool if (e.provider, e.symbol) == (provider, symbol)), None)
    if same is not None:
        problems.append(f"{provider}:{symbol} is already in the catalogue as {same.key}")
    for alias in aliases:
        if alias.lower() in names and alias.lower() != key.lower():
            problems.append(f"the other name '{alias}' already refers to {names[alias.lower()].key}")
    if problems:
        return None, problems
    try:
        spec = AssetSpec(key=key, name=name, provider=provider, symbol=symbol, asset_class=cls,  # type: ignore[arg-type]
                         category=category,  # type: ignore[arg-type]
                         currency=(currency if currency in MINOR_UNITS else currency.upper()) if currency else None,
                         aliases=aliases, notes=notes or None, origin="catalogue")
    except ValidationError as exc:
        return None, [f"invalid definition: {exc.errors()[0].get('msg')}"]
    return spec, []


def check_prices(spec: AssetSpec, source: DataSource, fx_source: DataSource | None = None,
                 today: date | None = None, cache_dir: Path | None = None) -> dict[str, Any]:
    """Fetch the symbol's prices and confirm they are usable; return what was found.

    Raises ``InputError`` when the symbol returns no data, too little, data that stopped more than
    ``MAX_AGE_DAYS`` ago, a currency other than the one declared, or a currency with no FX rate
    into USD.
    """
    today = today or datetime.now(timezone.utc).date()
    try:
        series = source.fetch(spec.symbol)
    except EfrontierError as exc:
        raise InputError(f"{spec.source_ref} returned no prices: {exc}") from exc
    prices = series.prices.dropna()
    if len(prices) < MIN_OBSERVATIONS:
        raise InputError(f"{spec.source_ref} returned {len(prices)} prices; at least {MIN_OBSERVATIONS} are needed")
    last = prices.index[-1].date()
    frequency = detect_frequency(prices.index)
    if (today - last).days > MAX_AGE_BY_FREQUENCY.get(frequency, MAX_AGE_DAYS):
        raise InputError(f"the last price of {spec.source_ref} is from {last}; it looks delisted or stale")
    reported = series.currency
    if spec.currency and reported and normalise_currency(spec.currency)[:2] != normalise_currency(reported)[:2]:
        raise InputError(f"{spec.source_ref} is quoted in {reported}, not {spec.currency}; leave the currency empty "
                         f"or use {reported}")
    currency = spec.currency or reported
    if currency and fx_source is not None:
        converter = CurrencyConverter("USD", fx_source, PriceCache(cache_dir) if cache_dir else None)
        try:
            converter.to_base(prices, currency)
        except EfrontierError as exc:
            raise InputError(f"prices in {currency} cannot be converted to USD: {exc}") from exc
    return {
        "observations": int(len(prices)),
        "first_date": prices.index[0].date().isoformat(),
        "last_date": last.isoformat(),
        "frequency": frequency,
        "currency": currency,
        "checked_on": today.isoformat(),
    }


# --------------------------------------------------------------------------- the file


def read_file(path: str | Path | None = None) -> dict:
    p = Path(path) if path else CATALOGUE_FILE
    if not p.exists():
        return {"version": 1, "assets": []}
    return json.loads(p.read_text(encoding="utf-8"))


def add_entry(spec: AssetSpec, evidence: Mapping[str, Any], suggested_in: str | None = None,
              path: str | Path | None = None, today: date | None = None) -> dict:
    """Write ``spec`` into the catalogue file, sorted by key; refuse a key or symbol already there."""
    p = Path(path) if path else CATALOGUE_FILE
    data = read_file(p)
    entries = data.setdefault("assets", [])
    for item in entries:
        if str(item.get("key", "")).lower() == spec.key.lower():
            raise InputError(f"'{spec.key}' is already in the catalogue")
        if (item.get("provider"), item.get("symbol")) == (spec.provider, spec.symbol):
            raise InputError(f"{spec.source_ref} is already in the catalogue as {item.get('key')}")
    if any(b.key.lower() == spec.key.lower() for b in BUILTIN):
        raise InputError(f"'{spec.key}' is a built-in asset")
    entry = spec.model_dump(mode="json", exclude_none=True, exclude={"origin", "resolution", "added_at", "meta"})
    if not entry.get("aliases"):
        entry.pop("aliases", None)
    entry["added_at"] = (today or datetime.now(timezone.utc).date()).isoformat()
    entry["meta"] = {"checked": dict(evidence), **({"suggested_in": suggested_in} if suggested_in else {})}
    entries.append(entry)
    entries.sort(key=lambda e: str(e["key"]).lower())
    data["version"] = 1
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return entry
