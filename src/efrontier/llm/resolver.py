"""LLM agent that turns a free-text asset reference into a validated ``AssetSpec``.

The model identifies the instrument and picks a data source by calling tools that query the real
market-data APIs (search, then a price-history probe). It never supplies prices: once it submits
a proposal, the proposal is checked deterministically (the symbol must return enough daily
prices from the chosen source) before it is returned. Every tool call is recorded, so the
registry entry carries an audit trail of how the asset was identified.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from pydantic import ValidationError

from ..assets import ASSET_CLASSES, CATEGORIES, TYPE_LABELS, AssetRegistry, AssetSpec
from ..data.base import DataSource, PriceSeries, utc_today
from ..data.cache import PriceCache
from ..errors import EfrontierError, ResolutionError
from ..i18n import Name, day, language, listing, msg, number
from .providers import AssistantTurn, LLMProvider, ToolCall, ToolResult, ToolSpec

AGENT_PROVIDERS = ("yahoo", "binance", "coingecko")
MIN_OBSERVATIONS = 30
STALE_DAYS = 14
MAX_TOOL_OUTPUT = 6000

SYSTEM_PROMPT = """You onboard assets for an efficient-frontier tool. The user names an asset in free text: a company, ticker, fund, index, commodity, currency pair or crypto token. Identify the exact instrument they mean and a market-data source that provides its daily price history. The tool computes returns from those prices, so the series must track the asset's value in its quote currency.

Sources:
- yahoo: equities (AAPL, SAP.DE, 7203.T, EMAAR.AE), ETFs, mutual funds, indices (^GSPC), FX pairs (EURUSD=X), futures (GC=F) and major crypto pairs (BTC-USD). Prices are adjusted for splits and dividends.
- binance: crypto spot pairs such as ETHUSDT, with long daily history for listed coins.
- coingecko: crypto by CoinGecko coin id (for example "bitcoin"); covers long-tail tokens, but only the last 365 days on the free tier.

Rules:
1. Search before choosing a symbol. Never rely on a remembered ticker without checking it with the tools.
2. Probe the chosen symbol with probe_price_history and check that the name, exchange, currency, price level and length of history fit the asset the user means. If they do not, try another candidate.
3. Prefer the primary listing in the asset's home market and currency unless the user indicates another market. For crypto prefer binance (a USDT pair) when the coin is listed there, then yahoo (XXX-USD), then coingecko.
4. For things that are not directly tradable (an index, a commodity, "US bonds"), choose a liquid, widely used tracker such as an ETF and state the proxy in caveats. Price indices such as ^GSPC exclude dividends; prefer a total-return tracker when the user wants investment returns.
5. If the request is ambiguous, choose the most likely meaning, lower the confidence and list the other readings in alternatives.
6. Report only facts that the tools returned. Do not state prices or dates from memory.
7. Choose a short key: the usual ticker, or a short name for crypto such as BTC. Use letters, digits and . _ - = ^ + only.
8. Finish by calling submit_asset once. If no source covers the asset, do not call submit_asset; reply with a short explanation instead."""

TOOLS = [
    ToolSpec(
        name="search_instruments",
        description=(
            "Search market-data sources for instruments matching a free-text query (a name, ticker or "
            "description). Returns candidate symbols per source: for yahoo the ticker, name, exchange and "
            "instrument type; for binance spot pairs with base and quote asset; for coingecko coin ids with "
            "ticker and market-cap rank. Use it before choosing any symbol. It does not return prices; call "
            "probe_price_history for that. Searching several phrasings (company name, ticker) can help."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Free text, for example 'Tesla', 'Emaar Properties' or 'arbitrum'."},
                "sources": {
                    "type": "array",
                    "items": {"type": "string", "enum": list(AGENT_PROVIDERS)},
                    "description": "Sources to search; all three when omitted.",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 10, "description": "Candidates per source (default 6)."},
            },
            "required": ["query"],
        },
    ),
    ToolSpec(
        name="probe_price_history",
        description=(
            "Fetch the daily price history of one symbol from one source and return a summary: first and "
            "last date, number of observations, quote currency, last, minimum and maximum close, the five most "
            "recent closes, an annualised volatility estimate and provider metadata (name, exchange, "
            "instrument type, or base and quote asset for binance). Use it to confirm that a candidate is the "
            "intended asset and that its history is long and current enough. Returns an error when the "
            "symbol is unknown to the source."
        ),
        parameters={
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": list(AGENT_PROVIDERS)},
                "symbol": {
                    "type": "string",
                    "description": "Yahoo ticker (AAPL, BTC-USD, EURUSD=X), Binance pair (ETHUSDT) or CoinGecko coin id (bitcoin).",
                },
            },
            "required": ["provider", "symbol"],
        },
    ),
    ToolSpec(
        name="submit_asset",
        description=(
            "Submit the final identification. Call it once, after probing the chosen symbol. The system "
            "re-checks that the symbol returns enough daily prices; if the check fails you receive an error "
            "and may submit a corrected proposal. Confidence is your probability (0 to 1) that this is the "
            "instrument the user means and that the source tracks it correctly."
        ),
        parameters={
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Short asset key, for example TSLA or ARB."},
                "name": {"type": "string", "description": "Full instrument name as reported by the source."},
                "asset_class": {"type": "string", "enum": list(ASSET_CLASSES)},
                "category": {"type": "string", "enum": list(CATEGORIES),
                             "description": "What the asset is exposed to; for an ETF or fund, what it holds "
                                            "(a Treasury ETF is bonds, a REIT ETF real_estate)."},
                "provider": {"type": "string", "enum": list(AGENT_PROVIDERS)},
                "symbol": {"type": "string"},
                "currency": {"type": "string", "description": "Quote currency reported by the probe, for example USD, EUR or USDT."},
                "aliases": {"type": "array", "items": {"type": "string"}, "description": "Other names the user might type."},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "rationale": {"type": "string", "description": "Short explanation citing what the tools returned."},
                "caveats": {"type": "array", "items": {"type": "string"}, "description": "Proxies, short history, currency or dividend issues."},
                "alternatives": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "provider": {"type": "string"},
                            "symbol": {"type": "string"},
                            "name": {"type": "string"},
                            "reason": {"type": "string"},
                        },
                        "required": ["provider", "symbol"],
                    },
                    "description": "Other plausible instruments or readings of the request.",
                },
            },
            "required": ["key", "name", "asset_class", "provider", "symbol", "confidence", "rationale"],
        },
    ),
]


@dataclass
class Resolution:
    """A validated proposal for a new asset, with the evidence behind it."""

    query: str
    spec: AssetSpec
    confidence: float
    rationale: str
    caveats: list[str]
    alternatives: list[dict]
    probe: dict
    llm_provider: str
    llm_model: str
    tool_trace: list[dict] = field(default_factory=list)
    usage: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "spec": self.spec.model_dump(mode="json", exclude_none=True),
            "confidence": self.confidence,
            "rationale": self.rationale,
            "caveats": self.caveats,
            "alternatives": self.alternatives,
            "probe": self.probe,
            "llm": {"provider": self.llm_provider, "model": self.llm_model},
            "tool_trace": self.tool_trace,
            "usage": self.usage,
        }

    def rows(self) -> list[tuple[str, str]]:
        """What the proposal says, as labels and values for the web app."""
        p, spec = self.probe, self.spec
        out = [
            (msg("Asset"), msg("{key}: {name}", key=spec.key, name=spec.name)),
            (msg("Source"), msg("{source} ({details})", source=spec.source_ref, details=listing(
                [Name(TYPE_LABELS[spec.asset_class]), spec.currency or msg("currency unknown")]))),
            (msg("History"), msg("{start} to {end}, {n} daily closes, last close {price}", start=day(p["first_date"]),
                                 end=day(p["last_date"]), n=number(p["observations"], ","),
                                 price=number(p["last_close"], ",g"))
             if p.get("first_date") else msg("no prices")),
            (msg("Confidence"), msg("{confidence} (self-reported by {model})",
                                    confidence=number(self.confidence, ".2f"),
                                    model=f"{self.llm_provider}/{self.llm_model}")),
            (msg("Rationale"), self.rationale),
        ]
        out += [(msg("Caveat"), c) for c in self.caveats]
        for a in self.alternatives:
            named = msg("{source} {name}", source=f"{a.get('provider')}:{a.get('symbol')}", name=a.get("name") or "")
            out.append((msg("Alternative"), listing([named, a["reason"]], ": ") if a.get("reason") else named))
        return out

    def describe(self) -> str:
        """The proposal in English, for the command line."""
        p = self.probe
        lines = [
            f"'{self.query}' -> {self.spec.key}: {self.spec.name}",
            f"  source      {self.spec.provider}:{self.spec.symbol} ({self.spec.asset_class}, {self.spec.currency or 'currency n/a'})",
            f"  history     {p.get('first_date')} to {p.get('last_date')}, {p.get('observations')} daily closes, last close {p.get('last_close')}",
            f"  confidence  {self.confidence:.2f} (self-reported by {self.llm_provider}/{self.llm_model})",
            f"  rationale   {self.rationale}",
        ]
        lines += [f"  caveat      {c}" for c in self.caveats]
        lines += [
            f"  alternative {a.get('provider')}:{a.get('symbol')} {a.get('name') or ''} {('- ' + a['reason']) if a.get('reason') else ''}".rstrip()
            for a in self.alternatives
        ]
        return "\n".join(lines)


class AssetResolver:
    def __init__(
        self,
        llm: LLMProvider,
        sources: Mapping[str, DataSource],
        cache: PriceCache | None = None,
        registry: AssetRegistry | None = None,
        *,
        max_turns: int = 12,
    ):
        self.llm = llm
        self.sources = {k: v for k, v in sources.items() if k in AGENT_PROVIDERS}
        if not self.sources:
            raise ResolutionError(msg("the resolver needs at least one of the yahoo, binance or coingecko sources"))
        self.cache = cache
        self.registry = registry
        self.max_turns = max_turns

    # ---- tools

    def _fetch(self, provider: str, symbol: str) -> PriceSeries:
        source = self.sources.get(provider)
        if source is None:
            raise ResolutionError(f"source '{provider}' is not available; use one of {', '.join(self.sources)}")
        start = utc_today() - timedelta(days=365 * 10)
        if self.cache is not None:
            return self.cache.get(source, symbol, start, None)
        return source.fetch(symbol, start, None)

    def _tool_search(self, args: dict) -> dict:
        query = str(args.get("query", "")).strip()
        if not query:
            raise ResolutionError("query must not be empty")
        wanted = args.get("sources") or list(self.sources)
        limit = int(args.get("limit") or 6)
        out: dict[str, Any] = {}
        for name in wanted:
            src = self.sources.get(name)
            if src is None:
                out[name] = {"error": "source not available"}
                continue
            try:
                out[name] = src.search(query, limit)
            except EfrontierError as exc:
                out[name] = {"error": str(exc)}
        return out

    def _tool_probe(self, args: dict) -> dict:
        provider = str(args.get("provider", ""))
        symbol = str(args.get("symbol", "")).strip()
        series = self._fetch(provider, symbol)
        summary = series.summary()
        meta = {k: v for k, v in series.meta.items() if k not in ("from_cache",)}
        return {"provider": provider, "symbol": symbol, **summary, "metadata": meta}

    def _validate_submission(self, args: dict, query: str) -> tuple[AssetSpec, dict, list[str]]:
        caveats = [str(c) for c in (args.get("caveats") or [])]
        data = {
            "key": args.get("key"),
            "name": args.get("name"),
            "provider": args.get("provider"),
            "symbol": str(args.get("symbol", "")).strip(),
            "asset_class": args.get("asset_class", "other"),
            "category": args.get("category") if args.get("category") in CATEGORIES else None,
            "currency": args.get("currency") or None,
            "aliases": [str(a) for a in (args.get("aliases") or [])],
            "origin": "llm",
        }
        if data["provider"] not in self.sources:
            raise ResolutionError(f"provider must be one of {', '.join(self.sources)}")
        try:
            spec = AssetSpec.model_validate(data)
        except ValidationError as exc:
            raise ResolutionError(f"invalid submission: {exc.errors()[0].get('msg')} ({exc.errors()[0].get('loc')})") from None
        if self.registry is not None:
            taken = self.registry.by_key(spec.key)
            if taken is not None and (taken.provider, taken.symbol) != (spec.provider, spec.symbol):
                raise ResolutionError(
                    f"key '{spec.key}' is already used for {taken.source_ref} ({taken.name}); choose another key"
                )
        series = self._fetch(spec.provider, spec.symbol)
        summary = series.summary()
        if summary.get("observations", 0) < MIN_OBSERVATIONS:
            raise ResolutionError(
                f"{spec.source_ref} returned only {summary.get('observations', 0)} daily prices; at least "
                f"{MIN_OBSERVATIONS} are needed"
            )
        last = summary.get("last_date")
        if last and (utc_today() - datetime.fromisoformat(last).date()).days > STALE_DAYS:
            caveats.append(msg("price history ends on {date}; the instrument may be delisted or inactive",
                               date=day(last)))
        if series.currency and spec.currency and series.currency.upper() != spec.currency.upper():
            caveats.append(msg("source reports currency {reported}, not {currency}; the source value is used",
                               reported=series.currency, currency=spec.currency))
        spec = spec.model_copy(update={"currency": series.currency or spec.currency})
        if query.strip().lower() not in {spec.key.lower(), *(a.lower() for a in spec.aliases)}:
            spec = spec.model_copy(update={"aliases": [*spec.aliases, query.strip()]})
        return spec, summary, caveats

    # ---- loop

    def resolve(self, query: str, key_hint: str | None = None, context: str | None = None) -> Resolution:
        query = query.strip()
        if not query:
            raise ResolutionError(msg("empty asset query"))
        session = self.llm.start(SYSTEM_PROMPT, TOOLS)
        lines = [f'Asset to add: "{query}"', f"Today's date: {utc_today().isoformat()}."]
        if key_hint:
            lines.append(f"Use the key '{key_hint}' unless it is invalid.")
        if context:
            lines.append(context)
        if language().code != "en":  # the visitor reads these texts; keys, names and symbols stay as the markets use them
            lines.append(f"Write the rationale, the caveats and the reasons of alternatives in {language().english}.")
        lines.append("Identify the instrument, verify it with probe_price_history, then call submit_asset.")
        turn: AssistantTurn = session.send_user("\n".join(lines))
        trace: list[dict] = []
        nudged = False
        for _ in range(self.max_turns):
            if not turn.tool_calls:
                if nudged:
                    raise ResolutionError(msg("could not resolve '{query}': {reason}", query=query,
                                              reason=turn.text.strip()[:800] or msg("the model did not submit an asset")))
                nudged = True
                turn = session.send_user(
                    "Please call submit_asset with your final answer now. If no source covers this asset, "
                    "reply with one sentence explaining why."
                )
                continue
            results: list[ToolResult] = []
            accepted: Resolution | None = None
            for call in turn.tool_calls:
                result, entry, resolution = self._run_tool(call, query, key_hint)
                trace.append(entry)
                results.append(result)
                if resolution is not None and accepted is None:
                    accepted = resolution
            if accepted is not None:
                accepted.tool_trace = trace
                accepted.usage = dict(session.usage)
                accepted.spec = accepted.spec.model_copy(update={"resolution": _audit(accepted)})
                return accepted
            turn = session.send_tool_results(results)
        raise ResolutionError(msg("could not resolve '{query}' within {n} model turns", query=query, n=self.max_turns))

    def _run_tool(self, call: ToolCall, query: str, key_hint: str | None):
        entry: dict = {"tool": call.name, "arguments": call.arguments}
        if call.error:
            entry.update(ok=False, error=call.error)
            return ToolResult(call.id, call.name, json.dumps({"error": call.error}), True), entry, None
        try:
            if call.name == "search_instruments":
                payload = self._tool_search(call.arguments)
            elif call.name == "probe_price_history":
                payload = self._tool_probe(call.arguments)
            elif call.name == "submit_asset":
                spec, summary, caveats = self._validate_submission(call.arguments, query)
                if key_hint and spec.key != key_hint:
                    caveats.append(f"key '{spec.key}' differs from the requested '{key_hint}'")
                confidence = float(min(1.0, max(0.0, float(call.arguments.get("confidence", 0.0)))))
                resolution = Resolution(
                    query=query,
                    spec=spec,
                    confidence=confidence,
                    rationale=str(call.arguments.get("rationale", "")),
                    caveats=caveats,
                    alternatives=[dict(a) for a in (call.arguments.get("alternatives") or []) if isinstance(a, dict)],
                    probe=summary,
                    llm_provider=self.llm.name,
                    llm_model=self.llm.model,
                )
                entry.update(ok=True)
                return ToolResult(call.id, call.name, json.dumps({"accepted": True})), entry, resolution
            else:
                raise ResolutionError(f"unknown tool '{call.name}'")
        except EfrontierError as exc:
            entry.update(ok=False, error=str(exc))
            return ToolResult(call.id, call.name, json.dumps({"error": str(exc)}), True), entry, None
        except Exception as exc:  # a tool must never crash the agent loop; the model sees the error
            message = f"internal error in {call.name}: {exc.__class__.__name__}: {exc}"
            entry.update(ok=False, error=message)
            return ToolResult(call.id, call.name, json.dumps({"error": message}), True), entry, None
        text = json.dumps(payload, default=str)
        if len(text) > MAX_TOOL_OUTPUT:
            text = text[:MAX_TOOL_OUTPUT] + '..."(truncated)"'
        entry.update(ok=True)
        return ToolResult(call.id, call.name, text), entry, None


def _audit(r: Resolution) -> dict:
    return {
        "query": r.query,
        "resolved_at": datetime.now(timezone.utc).isoformat(),
        "llm_provider": r.llm_provider,
        "llm_model": r.llm_model,
        "confidence": r.confidence,
        "rationale": r.rationale,
        "caveats": r.caveats,
        "alternatives": r.alternatives,
        "probe": r.probe,
        "tool_trace": [
            {"tool": t.get("tool"), "arguments": t.get("arguments"), "ok": t.get("ok"), **({"error": t["error"]} if t.get("error") else {})}
            for t in r.tool_trace
        ],
        "usage": r.usage,
    }
