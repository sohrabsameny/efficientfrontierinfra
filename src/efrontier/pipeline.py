"""End-to-end runs: resolve assets, fetch prices, estimate inputs, compute the frontier, write outputs.

``Workspace`` bundles the asset registry, your own data, the price cache and the data sources so
that the CLI, the REST service and the web app share one setup. ``run`` executes a ``RunConfig``.
"""

from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Mapping, Sequence

import numpy as np
import pandas as pd
from pydantic import ValidationError

from . import __version__
from .analytics import PortfolioAnalytics, analyse, asset_statistics
from .assets import (ASSET_CLASSES, CATEGORIES, KEY_PATTERN, AssetRegistry, AssetSpec, MemoryAssetRegistry,
                     efrontier_home, parse_reference)
from .config import LLMConfig, RunConfig
from .data import CurrencyConverter, DataSource, PriceCache, default_sources
from .data.base import normalise_prices
from .data.synthetic import SyntheticSource
from .data.manual import MAX_ROWS, ManualSource, ManualStore, MemoryManualStore, ParsedSeries, parse_series, read_table
from .dro import DROResult, DROSettings
from .dro import compute as compute_dro
from .dsr import DSRResult, DSRSettings
from .dsr import compute as compute_dsr
from .errors import EfrontierError, InputError, UnconfirmedAssetError, UnknownAssetError
from .estimation import EstimationResult, EstimationSettings, estimate_inputs
from .i18n import N_, listing, msg, number, reason
from .llm.providers import LLMProvider, make_provider
from .llm.resolver import AssetResolver, Resolution
from .model import Constraints, FrontierResult, GroupConstraint, MarketInputs, Portfolio
from .optimize import REFERENCE_LABELS, Reference, compute_frontier, random_portfolios, reference_portfolios

Progress = Callable[[str], None]
Confirm = Callable[[Resolution], bool]

BUNDLE_FORMAT = "efrontier-assets"
MAX_BUNDLE_ASSETS = 500


def _quiet(_: str) -> None:
    return None


class Workspace:
    """Registry, your own data, price cache and data sources.

    The default workspace lives in one folder (``EFRONTIER_HOME``, default ``./.efrontier``):
    ``registry.json``, ``manual/`` (your own series) and ``cache/`` (market data).
    ``Workspace.ephemeral()`` keeps the registry and your own data in memory, for one web-app
    session on a public host; only public market data is cached on disk there, and the ``csv``
    source (which reads files from the server) is switched off.
    """

    def __init__(
        self,
        home: str | Path | None = None,
        *,
        sources: Mapping[str, DataSource] | None = None,
        base_dir: str | Path | None = None,
        cache_ttl_hours: float = 12.0,
        registry: AssetRegistry | None = None,
        manual_store: ManualStore | MemoryManualStore | None = None,
        cache: PriceCache | None = None,
    ):
        self.home = Path(home).expanduser().resolve() if home else efrontier_home()
        self.registry = registry or AssetRegistry(self.home / "registry.json")
        self.cache = cache or PriceCache(self.home / "cache", ttl_hours=cache_ttl_hours)
        self.manual_store = manual_store if manual_store is not None else ManualStore(self.home / "manual")
        self.sources: dict[str, DataSource] = dict(sources) if sources is not None else default_sources(base_dir)
        self.sources.setdefault("manual", ManualSource(self.manual_store))
        # Synthetic series read their underlying from this workspace's own sources, through its cache.
        current = self.sources.get("synthetic")
        if current is None or isinstance(current, SyntheticSource):
            self.sources["synthetic"] = SyntheticSource(self.sources, self.cache)
        self.persistent = not isinstance(self.registry, MemoryAssetRegistry)

    @classmethod
    def ephemeral(
        cls,
        cache_dir: str | Path | None = None,
        *,
        sources: Mapping[str, DataSource] | None = None,
        cache_ttl_hours: float = 12.0,
    ) -> Workspace:
        cache_dir = Path(cache_dir) if cache_dir else Path(tempfile.gettempdir()) / "efrontier-cache"
        srcs = dict(sources) if sources is not None else default_sources()
        srcs.pop("csv", None)
        return cls(
            cache_dir.parent,
            sources=srcs,
            registry=MemoryAssetRegistry(),
            manual_store=MemoryManualStore(),
            cache=PriceCache(cache_dir, ttl_hours=cache_ttl_hours),
        )

    def source(self, provider: str) -> DataSource:
        try:
            return self.sources[provider]
        except KeyError:
            raise InputError(msg("data source '{provider}' is not available here; available: {names}",
                                 provider=provider, names=listing(self.sources))) from None

    def resolver(self, llm: LLMProvider, max_turns: int = 12) -> AssetResolver:
        return AssetResolver(llm, self.sources, self.cache, self.registry, max_turns=max_turns)

    # ---- your own data

    def add_manual_asset(
        self,
        key: str,
        data,
        *,
        name: str | None = None,
        filename: str | None = None,
        kind: str = "prices",
        currency: str | None = None,
        asset_class: str = "other",
        category: str | None = None,
        date_column: str | None = None,
        value_column: str | None = None,
        dayfirst: bool | None = None,
        sheet: str | int | None = None,
        aliases: Sequence[str] = (),
        overwrite: bool = False,
    ) -> tuple[AssetSpec, ParsedSeries]:
        """Parse your own price or return series and add it as an asset (provider ``manual``)."""
        key = (key or "").strip()
        if not re.match(KEY_PATTERN, key):
            raise InputError(msg("invalid asset key '{key}': use letters, digits and . _ - = ^ + (up to 40 "
                                 "characters)", key=key))
        existing = self.registry.by_key(key)
        if existing is not None and not overwrite:
            raise InputError(
                msg("'{key}' is a built-in or shared asset; choose another key, or replace it",
                    key=key) if existing.shared else
                msg("'{key}' is already used for {source}; choose another key, or replace it", key=key,
                    source=existing.source_ref))
        if asset_class not in ASSET_CLASSES:
            raise InputError(msg("unknown asset class '{asset_class}'; use one of {names}", asset_class=asset_class,
                                 names=listing(ASSET_CLASSES)))
        if category and category not in CATEGORIES:
            raise InputError(msg("unknown category '{category}'; use one of {names}", category=category,
                                 names=listing(CATEGORIES)))
        parsed = parse_series(
            read_table(data, filename, sheet),
            date_column=date_column, value_column=value_column, kind=kind, dayfirst=dayfirst,
        )
        ccy = currency.strip().upper() if currency and currency.strip() else None
        self.manual_store.save(key, parsed.prices)
        summary = parsed.summary()
        spec = AssetSpec(
            key=key,
            name=(name or key).strip() or key,
            provider="manual",
            symbol=key,
            asset_class=asset_class,  # type: ignore[arg-type]
            category=category or None,  # type: ignore[arg-type]
            currency=ccy,
            aliases=[a for a in aliases if a],
            origin="user",
            meta={
                "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "source_file": filename,
                "input": kind,
                "summary": {k: summary[k] for k in ("first_date", "last_date", "observations", "frequency")},
                "warnings": parsed.warnings,
            },
        )
        stored = self.registry.add(spec, overwrite=True)
        return stored, parsed

    def remove_asset(self, key: str) -> bool:
        """Remove one of your assets (and its stored data); built-in and shared assets cannot be removed."""
        spec = self.registry.by_key(key)
        if spec is None:
            return False
        if spec.shared:
            raise InputError(msg("'{key}' is a built-in or shared asset and cannot be removed", key=spec.key))
        removed = self.registry.remove(spec.key)
        if spec.provider == "manual":
            self.manual_store.delete(spec.symbol)
        return removed

    def series_of(self, key: str):
        """Price series of a registry asset (cached), for previews."""
        spec = self.registry.get(key)
        if spec is None:
            raise UnknownAssetError(msg("no asset '{key}'", key=key))
        return spec, self.cache.get(self.source(spec.provider), spec.symbol)

    # ---- bundles: your assets and data in one JSON file

    def export_bundle(self, keys: Sequence[str] | None = None) -> dict:
        specs = [s for s in self.registry.entries(include_builtin=False) if keys is None or s.key in keys]
        series = {}
        for s in specs:
            if s.provider == "manual":
                values = self.manual_store.load(s.symbol)
                series[s.key] = [[d.date().isoformat(), float(v)] for d, v in values.items()]
        return {
            "format": BUNDLE_FORMAT,
            "version": 1,
            "tool_version": __version__,
            "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "assets": [s.model_dump(mode="json", exclude_none=True) for s in specs],
            "series": series,
        }

    def import_bundle(self, bundle: dict | str | bytes, overwrite: bool = False) -> list[str]:
        """Add the assets (and your own data) from an exported bundle; returns the keys added."""
        try:
            data = json.loads(bundle) if isinstance(bundle, (str, bytes)) else dict(bundle)
        except ValueError as exc:
            raise InputError(msg("the bundle is not valid JSON: {reason}", reason=reason(exc))) from None
        if data.get("format") != BUNDLE_FORMAT:
            raise InputError(msg("not an efrontier asset bundle (missing format: efrontier-assets)"))
        items = data.get("assets") or []
        if len(items) > MAX_BUNDLE_ASSETS:
            raise InputError(msg("a bundle may hold at most {n} assets", n=MAX_BUNDLE_ASSETS))
        series = data.get("series") or {}
        # Check everything first, so a bad entry leaves the workspace unchanged.
        staged: list[tuple[AssetSpec, pd.Series | None]] = []
        seen: set[str] = set()
        for item in items:
            try:
                spec = AssetSpec.model_validate(item)
            except ValidationError as exc:
                raise InputError(msg("invalid asset in bundle: {reason}", reason=exc.errors()[0].get('msg'))) from None
            if spec.key.upper() in seen:
                raise InputError(msg("the bundle lists '{key}' twice", key=spec.key))
            seen.add(spec.key.upper())
            if spec.provider not in self.sources:
                raise InputError(msg("'{key}' uses the {provider} source, which is not available here", key=spec.key,
                                     provider=spec.provider))
            existing = self.registry.by_key(spec.key)
            if existing is not None and existing.shared:
                raise InputError(msg("'{key}' is a built-in or shared asset; rename it in the bundle", key=spec.key))
            if existing is not None and not overwrite and (existing.provider, existing.symbol) != (spec.provider, spec.symbol):
                raise InputError(msg("'{key}' already exists; import with overwrite to replace it", key=spec.key))
            values = None
            if spec.provider == "manual":
                rows = series.get(spec.key)
                if not rows:
                    raise InputError(msg("the bundle has no data for '{key}'", key=spec.key))
                if len(rows) > MAX_ROWS:
                    raise InputError(msg("'{key}' has more than {n} rows", key=spec.key, n=MAX_ROWS))
                try:
                    values = pd.Series([float(v) for _, v in rows], index=pd.to_datetime([d for d, _ in rows]))
                except (TypeError, ValueError) as exc:
                    raise InputError(msg("'{key}' has unreadable rows in the bundle: {reason}", key=spec.key,
                                         reason=reason(exc))) from None
                if not np.isfinite(values.to_numpy()).all() or (values <= 0).any():
                    raise InputError(msg("'{key}' has missing or non-positive values in the bundle", key=spec.key))
                values = normalise_prices(values)
            staged.append((spec.model_copy(update={"origin": "user"}), values))
        for spec, values in staged:
            if values is not None:
                self.manual_store.save(spec.symbol, values)
            self.registry.add(spec, overwrite=True)
        return [spec.key for spec, _ in staged]


@dataclass
class ResolvedAsset:
    spec: AssetSpec
    reference: str
    how: str  # "registry", "explicit" or "llm"
    resolution: Resolution | None = None

    def to_dict(self) -> dict:
        d = {
            "key": self.spec.key,
            "reference": self.reference,
            "resolved_via": self.how,
            "name": self.spec.name,
            "provider": self.spec.provider,
            "symbol": self.spec.symbol,
            "asset_class": self.spec.asset_class,
            "category": self.spec.category,
            "type": self.spec.instrument_type,
            "currency": self.spec.currency,
        }
        if self.spec.resolution:
            r = self.spec.resolution
            d["llm_resolution"] = {k: r.get(k) for k in ("llm_provider", "llm_model", "confidence", "rationale", "caveats", "resolved_at")}
        return d


@dataclass
class RunResult:
    config: RunConfig
    assets: list[ResolvedAsset]
    inputs: MarketInputs
    frontier: FrontierResult
    unconstrained: FrontierResult | None
    random_cloud: np.ndarray
    estimation: EstimationResult | None
    data_notes: dict[str, list[str]]
    warnings: list[str]
    references: dict[str, Reference] = field(default_factory=dict)
    customs: dict[str, Portfolio] = field(default_factory=dict)
    dsr: DSRResult | None = None
    dsr_note: str | None = None  # why there is no deflated Sharpe ratio, when there is none
    dro: DROResult | None = None
    dro_note: str | None = None  # why there is no worst-case portfolio, when there is none
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    outputs: dict[str, Path] = field(default_factory=dict)
    version: str = __version__

    @property
    def returns(self) -> pd.DataFrame | None:
        return None if self.estimation is None else self.estimation.returns

    @property
    def periods_per_year(self) -> float | None:
        return None if self.estimation is None else self.estimation.periods_per_year

    def asset_label(self, key: str) -> str:
        for a in self.assets:
            if a.spec.key == key:
                return a.spec.name
        return key

    def key_portfolios(self) -> dict[str, Portfolio]:
        """GMV, maximum Sharpe, maximum DSR, worst-case (DRO), highest return, reference and custom portfolios."""
        f = self.frontier
        out = {N_("Min variance (GMV)"): f.gmv}
        if f.tangency is not None:
            out[N_("Max Sharpe")] = f.tangency
        if self.dsr is not None:
            out[self.dsr.best.label or N_("Max DSR")] = self.dsr.best
        if self.dro is not None:
            out[self.dro.portfolio.label or N_("Wasserstein DRO")] = self.dro.portfolio
        if f.max_return is not None:
            out[N_("Highest return")] = f.max_return
        for ref in self.references.values():
            out[ref.portfolio.label or ref.key] = ref.portfolio
        for name, p in self.customs.items():
            out[name] = p
        return out

    def analyse(self, portfolio: Portfolio, label: str | None = None) -> PortfolioAnalytics:
        return analyse(
            portfolio, self.inputs, label=label, constraints=self.frontier.constraints, returns=self.returns,
            periods_per_year=self.periods_per_year, rf=self.frontier.risk_free_rate, dsr=self.dsr, dro=self.dro,
        )

    def analytics(self) -> list[PortfolioAnalytics]:
        return [self.analyse(p, label) for label, p in self.key_portfolios().items()]

    def asset_stats(self) -> pd.DataFrame:
        return asset_statistics(self.inputs, self.returns, self.periods_per_year, self.frontier.risk_free_rate)

    def report(self) -> dict:
        from .report import build_report

        return build_report(self)


# --------------------------------------------------------------------------- asset resolution


def _decide(resolution: Resolution, llm_cfg: LLMConfig, confirm: Confirm | None) -> bool:
    if llm_cfg.auto_accept and resolution.confidence >= llm_cfg.min_confidence:
        return True
    if confirm is not None:
        return bool(confirm(resolution))
    return False


def resolve_assets(
    refs: Sequence[object],
    workspace: Workspace,
    *,
    llm: LLMProvider | None = None,
    llm_cfg: LLMConfig | None = None,
    confirm: Confirm | None = None,
    progress: Progress = _quiet,
) -> list[ResolvedAsset]:
    """Turn configuration references into asset specs, calling the LLM resolver for unknown ones."""
    llm_cfg = llm_cfg or LLMConfig()
    parsed = [parse_reference(r) for r in refs]
    labels = [p.label for p in parsed]
    out: list[ResolvedAsset] = []
    for i, ref in enumerate(parsed):
        if ref.kind == "explicit":
            assert ref.spec is not None
            out.append(ResolvedAsset(ref.spec, str(ref.raw), "explicit"))
            continue
        text = str(ref.text)
        if ref.kind == "lookup":
            found = workspace.registry.get(text)
            if found is not None:
                out.append(ResolvedAsset(found, text, "registry"))
                continue
        if llm is None:
            raise UnknownAssetError(
                msg("'{text}' is not in the asset registry and no LLM key is available to resolve it; add it with "
                    "'efrontier assets add \"{text}\"', give an explicit provider:symbol, or set an API key", text=text)
            )
        others = [lab for j, lab in enumerate(labels) if j != i]
        context = f"Other assets in the same portfolio: {', '.join(others)}." if others else None
        progress(f"resolving '{text}' with {llm.name}/{llm.model} ...")
        resolution = workspace.resolver(llm, llm_cfg.max_turns).resolve(text, key_hint=ref.key, context=context)
        if not _decide(resolution, llm_cfg, confirm):
            raise UnconfirmedAssetError(
                msg("the proposal for '{text}' ({source}, confidence {confidence}) was not accepted", text=text,
                    source=resolution.spec.source_ref, confidence=number(resolution.confidence, ".2f")),
                proposal=resolution,
            )
        stored = workspace.registry.add(resolution.spec)
        progress(f"added {stored.key} = {stored.source_ref} to the registry")
        out.append(ResolvedAsset(stored, text, "llm", resolution))
    keys = [a.spec.key for a in out]
    dupes = sorted({k for k in keys if keys.count(k) > 1})
    if dupes:
        raise InputError(msg("several references resolve to the same asset key: {dupes}", dupes=listing(dupes)))
    return out


# --------------------------------------------------------------------------- prices


def fetch_prices(
    assets: Sequence[ResolvedAsset],
    workspace: Workspace,
    start: date,
    end: date,
    *,
    base_currency: str | None = "USD",
    refresh: bool = False,
    progress: Progress = _quiet,
) -> tuple[dict[str, pd.Series], dict[str, list[str]], dict[str, str | None], dict[str, str]]:
    """Prices per asset key (converted to ``base_currency`` when set), notes, quote currencies and display names."""
    converter = None
    if base_currency:
        converter = CurrencyConverter(base_currency, workspace.sources.get("yahoo"), workspace.cache)
    prices: dict[str, pd.Series] = {}
    notes: dict[str, list[str]] = {}
    currencies: dict[str, str | None] = {}
    names: dict[str, str] = {}
    for a in assets:
        spec = a.spec
        progress(f"prices for {spec.key} from {spec.source_ref} ...")
        series = workspace.cache.get(workspace.source(spec.provider), spec.symbol, start, end, refresh=refresh)
        asset_notes: list[str] = []
        currency = series.currency or spec.currency
        if series.currency and spec.currency and series.currency.upper() != spec.currency.upper():
            asset_notes.append(msg("source reports {reported} while the registry says {currency}; using {reported}",
                                   reported=series.currency, currency=spec.currency))
        if series.meta.get("history_truncated_to_365_days"):
            asset_notes.append(msg("CoinGecko free tier: only the last 365 days are available"))
        values = series.prices
        if converter is not None:
            values, _, conv_notes = converter.to_base(values, currency, start, end)
            asset_notes += conv_notes
        prices[spec.key] = values
        notes[spec.key] = asset_notes
        currencies[spec.key] = currency
        long_name = series.meta.get("longName") or series.meta.get("shortName")
        names[spec.key] = long_name if (spec.origin == "inline" and long_name) else spec.name
    return prices, notes, currencies, names


# --------------------------------------------------------------------------- constraints


def _name_map(assets: Sequence[ResolvedAsset], keys: Sequence[str]) -> Callable[[str], str]:
    table: dict[str, str] = {}
    for k in keys:
        table[k.lower()] = k
    for a in assets:
        table.setdefault(a.reference.lower(), a.spec.key)
        for alias in a.spec.aliases:
            table.setdefault(alias.lower(), a.spec.key)

    def key_of(name: str) -> str:
        if name in keys:
            return name
        hit = table.get(str(name).strip().lower())
        if hit is None:
            raise InputError(msg("'{name}' does not match any asset in this run; known keys: {keys}", name=name,
                                 keys=listing(keys)))
        return hit

    return key_of


def build_constraints(config: RunConfig, keys: Sequence[str], key_of: Callable[[str], str]) -> Constraints:
    c = config.constraints
    groups = [GroupConstraint(g.name, tuple(key_of(m) for m in g.assets), g.min, g.max) for g in c.groups]
    bounds = {key_of(k): v for k, v in c.bounds.items()}
    return Constraints.build(
        keys, short_selling=c.short_selling, default_bounds=c.default_bounds, bounds=bounds, groups=groups
    )


# --------------------------------------------------------------------------- run


def _direct_input_warnings(inputs: MarketInputs) -> list[str]:
    """Typed-in inputs can describe a riskless mix of assets; say so instead of plotting it silently."""
    out = []
    names, vol, corr = inputs.assets, inputs.vol, inputs.corr
    for i, name in enumerate(names):
        if vol[i] == 0:
            out.append(msg("{name} has zero volatility: the optimiser treats it as a riskless asset", name=name))
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if vol[i] == 0 or vol[j] == 0:
                continue
            c = corr[i, j]
            if c > 0.995:
                out.append(msg("{first} and {second} have a correlation of {correlation}: the optimiser treats them "
                               "as near substitutes", first=names[i], second=names[j], correlation=number(c, ".4f")))
            elif c < -0.995:
                out.append(msg("{first} and {second} have a correlation of {correlation}: a mix of the two is almost "
                               "riskless", first=names[i], second=names[j], correlation=number(c, ".4f")))
    eig = np.linalg.eigvalsh(inputs.cov)
    if eig[0] <= 1e-10 * max(eig[-1], 1e-300):
        out.append(msg("the covariance matrix is singular: some mix of these assets has (almost) no risk, so the "
                       "minimum-variance and maximum-Sharpe portfolios can be extreme; check the volatilities and "
                       "correlations"))
    return out


def run(
    config: RunConfig,
    *,
    workspace: Workspace | None = None,
    llm: LLMProvider | None = None,
    llm_key: str | None = None,
    confirm: Confirm | None = None,
    progress: Progress = _quiet,
    write_outputs: bool = True,
    out_dir: str | Path | None = None,
    base_dir: str | Path | None = None,
    use_env_llm_key: bool = True,
) -> RunResult:
    """Execute a configuration end to end and, unless disabled, write charts and reports.

    ``base_dir`` anchors relative CSV paths (the config file's folder when run from a file).
    Outputs go to ``out_dir`` or, by default, to ``output.dir`` under the working directory.
    With ``use_env_llm_key=False`` an LLM key is never taken from the environment (the public web
    app uses only keys that visitors paste themselves).
    """
    workspace = workspace or Workspace(base_dir=base_dir, cache_ttl_hours=config.data.cache_ttl_hours)
    warnings: list[str] = []
    estimation: EstimationResult | None = None
    data_notes: dict[str, list[str]] = {}
    assets: list[ResolvedAsset] = []

    if config.moments is not None:
        m = config.moments
        if m.covariance is not None:
            inputs = MarketInputs(tuple(m.assets), np.asarray(m.expected_returns), np.asarray(m.covariance))
        else:
            inputs = MarketInputs.from_vol_corr(m.assets, m.expected_returns, m.volatilities or [], m.correlation)
        keys = list(inputs.assets)
        warnings.extend(_direct_input_warnings(inputs))

        def key_of(name: str) -> str:
            if name not in keys:
                raise InputError(msg("'{name}' is not one of the assets: {keys}", name=name, keys=listing(keys)))
            return name
    else:
        if llm is None and (llm_key or use_env_llm_key):
            llm = make_provider(
                config.llm.provider,
                llm_key,
                config.llm.model,
                api_key_env=config.llm.api_key_env,
                required=False,
                max_tokens=config.llm.max_tokens,
                extra=config.llm.extra,
            )
        assets = resolve_assets(config.assets, workspace, llm=llm, llm_cfg=config.llm, confirm=confirm, progress=progress)
        keys = [a.spec.key for a in assets]
        key_of = _name_map(assets, keys)
        start, end = config.period.window()
        prices, data_notes, quote_ccy, names = fetch_prices(
            assets, workspace, start, end,
            base_currency=config.data.base_currency, refresh=config.data.refresh, progress=progress,
        )
        for a in assets:  # record what the sources reported, for reports and charts
            a.spec = a.spec.model_copy(update={"currency": quote_ccy.get(a.spec.key), "name": names.get(a.spec.key, a.spec.name)})
        e = config.estimation
        settings = EstimationSettings(
            frequency=e.frequency,
            mean=e.mean,
            covariance=e.covariance,
            halflife=e.halflife,
            periods_per_year=e.periods_per_year,
            expected_returns={key_of(k): v for k, v in e.expected_returns.items()},
            min_observations=e.min_observations,
        )
        progress("estimating expected returns and covariance ...")
        estimation = estimate_inputs(prices, settings, start=start, end=end)
        inputs = estimation.inputs
        warnings += estimation.warnings
        if not config.data.base_currency:
            currencies = {a.spec.key: (a.spec.currency or "?") for a in assets}
            if len(set(currencies.values())) > 1:
                warnings.append(
                    msg("assets are quoted in different currencies and base_currency is null, so returns mix "
                        "currencies: {assets}", assets=listing(f"{k} {v}" for k, v in currencies.items()))
                )

    constraints = build_constraints(config, keys, key_of)
    progress("computing the frontier ...")
    frontier = compute_frontier(
        inputs,
        constraints,
        risk_free_rate=config.risk_free_rate,
        n_points=config.frontier.points,
        engine=config.frontier.engine,
        include_inefficient=config.frontier.include_inefficient,
        solver=config.frontier.solver,
    )
    warnings += frontier.warnings
    unconstrained = None
    if config.frontier.compare_unconstrained and not constraints.is_budget_only:
        free = Constraints.unconstrained(inputs.assets)
        try:
            unconstrained = compute_frontier(
                inputs, free, risk_free_rate=config.risk_free_rate, n_points=config.frontier.points,
                engine="analytic", include_inefficient=False,
            )
        except EfrontierError:
            try:
                unconstrained = compute_frontier(
                    inputs, free, risk_free_rate=config.risk_free_rate, n_points=config.frontier.points,
                    engine="qp", include_inefficient=False,
                )
            except EfrontierError as exc:
                warnings.append(msg("unconstrained comparison frontier skipped: {reason}", reason=reason(exc)))
    cloud = random_portfolios(inputs, constraints, n=config.plot.random_portfolios)
    references: dict[str, Reference] = {}
    if config.analysis.reference_portfolios:
        skipped: dict[str, str] = {}
        try:
            references = reference_portfolios(
                inputs, constraints, config.risk_free_rate, tuple(config.analysis.reference_portfolios),
                skipped=skipped,
            )
        except EfrontierError as exc:
            warnings.append(msg("reference portfolios skipped: {reason}", reason=reason(exc)))
        warnings += [msg("{portfolio} reference portfolio skipped: {reason}", portfolio=msg(REFERENCE_LABELS[key]),
                         reason=why)
                     for key, why in skipped.items()]
    customs = {
        name: build_custom(name, weights, inputs, key_of, config.risk_free_rate, config.analysis.normalise_custom)
        for name, weights in config.analysis.custom_portfolios.items()
    }
    dsr, dsr_note = _deflated_sharpe(config, inputs, frontier, estimation, progress)
    if dsr is None and dsr_note and config.analysis.dsr.enabled and estimation is not None:
        warnings.append(msg("deflated Sharpe ratio skipped: {reason}", reason=dsr_note))
    dro, dro_note = _robust(config, inputs, frontier, estimation, progress)
    if dro is None and dro_note and config.analysis.dro.enabled and estimation is not None:
        warnings.append(msg("Wasserstein DRO skipped: {reason}", reason=dro_note))
    result = RunResult(
        config=config,
        assets=assets,
        inputs=inputs,
        frontier=frontier,
        unconstrained=unconstrained,
        random_cloud=cloud,
        estimation=estimation,
        data_notes=data_notes,
        warnings=_dedupe(warnings),
        references=references,
        customs=customs,
        dsr=dsr,
        dsr_note=dsr_note,
        dro=dro,
        dro_note=dro_note,
    )
    if write_outputs:
        from .report import write_outputs as _write

        target = Path(out_dir) if out_dir else Path(config.output.dir)  # relative to the working directory
        result.outputs = _write(result, target, timestamped=config.output.timestamped)
        progress(f"outputs written to {next(iter(result.outputs.values())).parent}")
    return result


def _deflated_sharpe(config: RunConfig, inputs: MarketInputs, frontier: FrontierResult,
                     estimation: EstimationResult | None, progress: Progress) -> tuple[DSRResult | None, str | None]:
    """The maximum-DSR portfolio, or None with the reason."""
    c = config.analysis.dsr
    if not c.enabled:
        return None, msg("switched off in the settings")
    if estimation is None:
        return None, msg("it needs price history (returns over time); direct inputs have none")
    if not frontier.efficient:
        return None, msg("the frontier has no efficient portfolios")
    progress("scoring the deflated Sharpe ratio ...")
    try:
        settings = DSRSettings(sr0_from=c.sr0_from, trials=c.trials, trials_variance=c.trials_variance,
                               confidence=c.confidence, search=c.search, simulations=c.simulations)
        return compute_dsr(estimation.returns, inputs, frontier, estimation.periods_per_year,
                           config.risk_free_rate, settings), None
    except EfrontierError as exc:
        return None, reason(exc)


def _robust(config: RunConfig, inputs: MarketInputs, frontier: FrontierResult,
            estimation: EstimationResult | None, progress: Progress) -> tuple[DROResult | None, str | None]:
    """The worst-case (Wasserstein DRO) portfolio and robust frontier, or None with the reason."""
    c = config.analysis.dro
    if not c.enabled:
        return None, msg("switched off in the settings")
    if estimation is None:
        return None, msg("it needs price history (returns over time); direct inputs have none")
    progress("solving the Wasserstein DRO portfolio ...")
    try:
        settings = DROSettings(radius=c.radius, radius_unit=c.radius_unit, risk_aversion=c.risk_aversion,
                               cvar_level=c.cvar_level, folds=c.folds, robust_frontier=c.robust_frontier)
        return compute_dro(estimation.returns, inputs, frontier, estimation.periods_per_year,
                           config.risk_free_rate, settings), None
    except EfrontierError as exc:
        return None, reason(exc)


def build_custom(
    name: str,
    weights: Mapping[str, float],
    inputs: MarketInputs,
    key_of: Callable[[str], str] | None = None,
    rf: float | None = None,
    normalise: bool = True,
) -> Portfolio:
    """A portfolio from your own weights (by asset key or name); missing assets get zero weight."""
    w = np.zeros(inputs.n)
    for asset, value in weights.items():
        k = key_of(asset) if key_of else asset
        w[inputs.index_of(k)] += float(value)
    total = float(w.sum())
    if abs(total - 1.0) > 1e-6:
        if not normalise or abs(total) < 1e-12:
            raise InputError(msg("weights of '{name}' sum to {total}, not 1", name=name, total=number(total, ".6g")))
        w = w / total
    return Portfolio.from_weights(w, inputs, rf, name)


def _dedupe(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for it in items:
        if it not in seen:
            seen.add(it)
            out.append(it)
    return out
