"""Asset registry: what each asset key means and where its prices come from.

An ``AssetSpec`` binds a short key (used in configs, charts and reports) to a data provider and
a provider symbol. The registry layers user entries (``registry.json`` under ``EFRONTIER_HOME``)
over the shared catalogue (``catalogue.json``: public market symbols that visitors suggested and
the maintainer approved, see ``efrontier.catalogue``) and a small built-in set of liquid ETFs and
major crypto assets. Entries added by the LLM resolver keep an audit trail in ``resolution``.

Asset references accepted in configs and on the command line:

* ``"SPY"`` or ``"gold"``: a registry key or alias; if unknown, it becomes a free-text query for
  the LLM resolver;
* ``"yahoo:AAPL"``, ``"coingecko:bitcoin"``, ``"binance:ETHUSDT"``, ``"fred:DCOILBRENTEU"``,
  ``"csv:data/fund.csv#Close"``: an explicit provider and symbol, no lookup needed;
* ``"synthetic:compound:12%:2000-08-30:yahoo:GC=F"``: a fixed yearly growth on its own or on top
  of another asset's price, or ``"synthetic:note:6%:2y:2000-08-30"``: the same growth as a note
  valued against Treasury yields (see ``efrontier.data.synthetic``);
* a key of your own data (provider ``manual``), imported with ``efrontier assets import`` or the
  web app: refer to it by its key like any other asset;
* a mapping with ``provider`` and ``symbol`` (plus optional key, name, currency, asset_class,
  category);
* a mapping with ``query`` (free text for the resolver) and an optional ``key``.

Every asset has a **category**, what it is exposed to (equities, bonds and cash, real estate,
commodities, crypto, currencies, other), used to group assets in lists and in the asset picker.
An asset without one takes it from its asset class; ETFs and funds name theirs. Its **type** (stock,
ETF, futures, FRED series, synthetic, your data...) follows from the provider, symbol and class.
"""

from __future__ import annotations

import json
import os
import re
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .data import PROVIDERS
from .data.cache import _atomic_write
from .errors import InputError
from .i18n import N_, listing, msg, reason

ASSET_CLASSES = ("equity", "etf", "index", "fund", "bond", "commodity", "fx", "crypto", "real_estate", "other")
KEY_PATTERN = r"^[A-Za-z0-9^][A-Za-z0-9._\-=^+]{0,39}$"

Provider = Literal["yahoo", "coingecko", "binance", "fred", "synthetic", "csv", "manual"]
AssetClass = Literal["equity", "etf", "index", "fund", "bond", "commodity", "fx", "crypto", "real_estate", "other"]

#: What an asset is exposed to, in the order lists and the asset picker show them.
CATEGORIES = ("equities", "bonds", "real_estate", "commodities", "crypto", "currencies", "other")
Category = Literal["equities", "bonds", "real_estate", "commodities", "crypto", "currencies", "other"]
CATEGORY_LABELS = {
    "equities": N_("Equities"),
    "bonds": N_("Bonds and cash"),
    "real_estate": N_("Real estate"),
    "commodities": N_("Commodities"),
    "crypto": N_("Crypto"),
    "currencies": N_("Currencies"),
    "other": N_("Other"),
}
#: The category an asset class implies; ETFs, funds and indices can hold anything, so they name theirs.
CLASS_CATEGORY = {"equity": "equities", "bond": "bonds", "commodity": "commodities", "crypto": "crypto",
                  "fx": "currencies", "real_estate": "real_estate"}
TYPE_LABELS = {"equity": N_("Stock"), "etf": N_("ETF"), "fund": N_("Fund"), "index": N_("Index"), "bond": N_("Bond"),
               "commodity": N_("Commodity"), "fx": N_("Currency pair"), "crypto": N_("Crypto"), "real_estate": N_("Real estate"),
               "other": N_("Other")}


def category_for(asset_class: str) -> str:
    """The category an asset class implies (``other`` for ETFs, funds and indices)."""
    return CLASS_CATEGORY.get(asset_class, "other")


class AssetSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=KEY_PATTERN, description="Short identifier used in configs, charts and reports")
    name: str = Field(min_length=1)
    provider: Provider
    symbol: str = Field(min_length=1, description="Provider symbol: ticker, coin id, pair or CSV path")
    asset_class: AssetClass = "other"
    category: Category | None = Field(default=None, description="What the asset is exposed to; left out, the "
                                      "asset class decides (an ETF or fund without one is 'other')")
    currency: str | None = Field(default=None, description="Quote currency; None means take it from the provider")
    aliases: list[str] = Field(default_factory=list)
    notes: str | None = None
    origin: Literal["builtin", "catalogue", "user", "llm", "inline"] = "user"
    resolution: dict | None = None
    meta: dict | None = Field(default=None, description="Details of how the asset was added, such as an import summary")
    added_at: str | None = None

    @model_validator(mode="after")
    def _fill_category(self) -> "AssetSpec":
        if self.category is None:
            self.category = category_for(self.asset_class)  # type: ignore[assignment]
        return self

    @property
    def source_ref(self) -> str:
        return f"{self.provider}:{self.symbol}"

    @property
    def category_label(self) -> str:
        return CATEGORY_LABELS.get(self.category or "other", "Other")

    @property
    def instrument_type(self) -> str:
        """What kind of instrument this is: Stock, ETF, Futures, FRED series, Synthetic, Your data..."""
        if self.provider == "synthetic":
            return N_("Synthetic")
        if self.provider in ("csv", "manual"):
            return N_("Your data")
        if self.provider == "fred":
            return N_("FRED series")
        if self.asset_class == "crypto" or self.provider in ("coingecko", "binance"):
            return N_("Crypto")
        if self.provider == "yahoo" and self.symbol.upper().endswith("=F"):
            return N_("Futures")
        if self.provider == "yahoo" and self.symbol.startswith("^"):
            return N_("Index")
        return TYPE_LABELS.get(self.asset_class, "Other")

    @property
    def shared(self) -> bool:
        """Built in or from the shared catalogue: there for everyone, and not removable."""
        return self.origin in ("builtin", "catalogue")


def _builtin(key: str, name: str, symbol: str, cls: str, category: str, aliases: list[str],
             notes: str | None = None) -> AssetSpec:
    return AssetSpec(
        key=key, name=name, provider="yahoo", symbol=symbol, asset_class=cls, category=category,  # type: ignore[arg-type]
        currency="USD", aliases=aliases, notes=notes, origin="builtin",
    )


BUILTIN: tuple[AssetSpec, ...] = (
    _builtin("SPY", "SPDR S&P 500 ETF Trust", "SPY", "etf", "equities", ["S&P 500", "SP500", "US large caps"]),
    _builtin("QQQ", "Invesco QQQ Trust (Nasdaq-100)", "QQQ", "etf", "equities", ["Nasdaq 100", "NDX"]),
    _builtin("IWM", "iShares Russell 2000 ETF", "IWM", "etf", "equities", ["Russell 2000", "US small caps"]),
    _builtin("EFA", "iShares MSCI EAFE ETF", "EFA", "etf", "equities", ["developed markets ex-US", "EAFE"]),
    _builtin("EEM", "iShares MSCI Emerging Markets ETF", "EEM", "etf", "equities", ["emerging markets"]),
    _builtin("AGG", "iShares Core US Aggregate Bond ETF", "AGG", "etf", "bonds", ["US aggregate bonds", "US bonds"]),
    _builtin("IEF", "iShares 7-10 Year Treasury Bond ETF", "IEF", "etf", "bonds", ["7-10y treasuries"]),
    _builtin("TLT", "iShares 20+ Year Treasury Bond ETF", "TLT", "etf", "bonds", ["long treasuries", "20y treasuries"]),
    _builtin("GLD", "SPDR Gold Shares", "GLD", "etf", "commodities", ["gold"], "ETF proxy for the gold price"),
    _builtin("VNQ", "Vanguard Real Estate ETF", "VNQ", "etf", "real_estate", ["US REITs", "real estate"]),
    _builtin("DBC", "Invesco DB Commodity Index Tracking Fund", "DBC", "etf", "commodities", ["commodities"]),
    _builtin("BTC", "Bitcoin (USD)", "BTC-USD", "crypto", "crypto", ["bitcoin", "BTC-USD"]),
    _builtin("ETH", "Ethereum (USD)", "ETH-USD", "crypto", "crypto", ["ethereum", "ETH-USD"]),
    _builtin("SOL", "Solana (USD)", "SOL-USD", "crypto", "crypto", ["solana", "SOL-USD"]),
)


CATALOGUE_FILE = Path(__file__).with_name("catalogue.json")


def load_catalogue(path: str | Path | None = None) -> tuple[AssetSpec, ...]:
    """Entries of the shared catalogue, read again whenever the file changes.

    A missing file means an empty catalogue. An entry that does not validate is skipped with a
    warning rather than breaking every registry lookup.
    """
    p = Path(path) if path else CATALOGUE_FILE
    try:
        stamp = p.stat().st_mtime_ns
    except OSError:
        return ()
    return _read_catalogue(str(p), stamp)


@lru_cache(maxsize=8)
def _read_catalogue(path: str, _stamp: int) -> tuple[AssetSpec, ...]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        warnings.warn(f"shared catalogue {path} cannot be read: {exc}", stacklevel=2)
        return ()
    builtin = {a.key.lower() for a in BUILTIN}
    out: list[AssetSpec] = []
    seen: set[str] = set()
    for item in raw.get("assets") or []:
        try:
            spec = AssetSpec.model_validate({**item, "origin": "catalogue"})
        except (ValidationError, TypeError) as exc:
            warnings.warn(f"skipping an invalid entry of the shared catalogue: {exc}", stacklevel=2)
            continue
        if spec.key.lower() in builtin or spec.key.lower() in seen:
            warnings.warn(f"skipping '{spec.key}' in the shared catalogue: the key is already taken", stacklevel=2)
            continue
        seen.add(spec.key.lower())
        out.append(spec)
    return tuple(out)


def efrontier_home() -> Path:
    """Folder for the registry and the price cache: ``$EFRONTIER_HOME`` or ``./.efrontier``."""
    return Path(os.environ.get("EFRONTIER_HOME", ".efrontier")).expanduser().resolve()


def make_key(text: str) -> str:
    """Turn a symbol or name into a valid asset key."""
    key = re.sub(r"[^A-Za-z0-9._\-=^+]+", "_", text.strip()).strip("_")
    if not key or not re.match(r"^[A-Za-z0-9^]", key):
        key = "A_" + key
    return key[:40]


class AssetRegistry:
    """User entries in a JSON file, layered over the shared catalogue and the built-in assets."""

    FILE_VERSION = 1

    def __init__(self, path: str | Path | None = None, include_builtin: bool = True):
        self.path = Path(path) if path else efrontier_home() / "registry.json"
        self.include_builtin = include_builtin

    # ---- persistence

    def _read_user(self) -> dict[str, AssetSpec]:
        if not self.path.exists():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise InputError(msg("cannot read asset registry {path}: {reason}", path=self.path,
                                 reason=reason(exc))) from exc
        out: dict[str, AssetSpec] = {}
        for key, item in (raw.get("assets") or {}).items():
            try:
                out[key] = AssetSpec.model_validate(item)
            except ValidationError as exc:
                raise InputError(msg("invalid registry entry '{key}' in {path}: {reason}", key=key, path=self.path,
                                     reason=reason(exc))) from exc
        return out

    def _write_user(self, assets: dict[str, AssetSpec]) -> None:
        payload = {
            "version": self.FILE_VERSION,
            "assets": {k: v.model_dump(mode="json", exclude_none=True) for k, v in sorted(assets.items())},
        }
        _atomic_write(self.path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")

    # ---- queries

    def entries(self, include_builtin: bool | None = None) -> list[AssetSpec]:
        include = self.include_builtin if include_builtin is None else include_builtin
        merged: dict[str, AssetSpec] = {}
        if include:
            merged.update({a.key: a for a in BUILTIN})
            merged.update({a.key: a for a in load_catalogue()})
        merged.update(self._read_user())
        return sorted(merged.values(), key=lambda a: a.key.lower())

    def keys(self) -> list[str]:
        return [a.key for a in self.entries()]

    def get(self, ref: str) -> AssetSpec | None:
        """Find by exact key, then case-insensitive key, then case-insensitive alias."""
        entries = self.entries()
        for a in entries:
            if a.key == ref:
                return a
        low = ref.strip().lower()
        for a in entries:
            if a.key.lower() == low:
                return a
        for a in entries:
            if any(al.strip().lower() == low for al in a.aliases):
                return a
        return None

    # ---- changes

    def by_key(self, key: str) -> AssetSpec | None:
        """Case-insensitive key match only (no aliases)."""
        low = key.strip().lower()
        return next((a for a in self.entries() if a.key.lower() == low), None)

    def add(self, spec: AssetSpec, overwrite: bool = False) -> AssetSpec:
        user = self._read_user()
        existing = self.by_key(spec.key)
        if existing is not None and not overwrite and not existing.shared:
            if existing.provider == spec.provider and existing.symbol == spec.symbol:
                return existing
            raise InputError(
                msg("asset key '{key}' already exists ({source}); choose another key or overwrite", key=spec.key,
                    source=existing.source_ref)
            )
        stamped = spec.model_copy(update={"added_at": spec.added_at or datetime.now(timezone.utc).isoformat()})
        if stamped.origin in ("builtin", "catalogue", "inline"):
            stamped = stamped.model_copy(update={"origin": "user"})
        if existing is not None and existing.key in user:
            del user[existing.key]  # replaces a key that differs only in letter case
        user[stamped.key] = stamped
        self._write_user(user)
        return stamped

    def remove(self, key: str) -> bool:
        user = self._read_user()
        if key not in user:
            return False
        del user[key]
        self._write_user(user)
        return True


class MemoryAssetRegistry(AssetRegistry):
    """Registry kept in memory: one per web-app session, nothing written to disk."""

    def __init__(self, include_builtin: bool = True):
        super().__init__(Path("<memory>"), include_builtin)
        self._user: dict[str, AssetSpec] = {}

    def _read_user(self) -> dict[str, AssetSpec]:
        return dict(self._user)

    def _write_user(self, assets: dict[str, AssetSpec]) -> None:
        self._user = dict(assets)


# --------------------------------------------------------------------------- references


@dataclass(frozen=True)
class AssetReference:
    raw: Any
    kind: Literal["explicit", "lookup", "query"]
    text: str | None = None
    spec: AssetSpec | None = None
    key: str | None = None

    @property
    def label(self) -> str:
        if self.spec is not None:
            return self.spec.key
        return str(self.text)


def parse_reference(ref: Any) -> AssetReference:
    if isinstance(ref, AssetSpec):
        return AssetReference(ref, "explicit", spec=ref)
    if isinstance(ref, str):
        text = ref.strip()
        if not text:
            raise InputError(msg("empty asset reference"))
        prefix, sep, rest = text.partition(":")
        if sep and prefix.lower() in PROVIDERS and rest:
            provider = prefix.lower()
            key = make_key(Path(rest.split("#")[0]).stem if provider == "csv" else rest)
            spec = AssetSpec(key=key, name=rest, provider=provider, symbol=rest, origin="inline")  # type: ignore[arg-type]
            return AssetReference(ref, "explicit", spec=spec)
        return AssetReference(ref, "lookup", text=text)
    if isinstance(ref, dict):
        if "provider" in ref:
            data = dict(ref)
            data.setdefault("key", make_key(str(data.get("symbol", ""))))
            data.setdefault("name", str(data.get("symbol", data["key"])))
            data.setdefault("origin", "inline")
            try:
                return AssetReference(ref, "explicit", spec=AssetSpec.model_validate(data))
            except ValidationError as exc:
                raise InputError(msg("invalid asset definition {ref}: {reason}", ref=repr(ref),
                                     reason=reason(exc))) from exc
        if "query" in ref:
            extra = set(ref) - {"query", "key"}
            if extra:
                raise InputError(msg("unexpected fields in query reference: {names}", names=listing(sorted(extra))))
            key = ref.get("key")
            if key is not None and not re.match(KEY_PATTERN, str(key)):
                raise InputError(msg("invalid asset key '{key}'", key=key))
            return AssetReference(ref, "query", text=str(ref["query"]), key=key)
        if "ref" in ref:
            return AssetReference(ref, "lookup", text=str(ref["ref"]))
    raise InputError(msg("cannot interpret asset reference {ref}", ref=repr(ref)))
