"""Fourteen methods beside the frontier, each measured against a benchmark of its own.

======================  ============================================================  ===================
key                     what it does                                                  benchmark
======================  ============================================================  ===================
``regimes``             steps out of an asset while a jump model labels it bearish    base portfolio
``taxloss``             sells lots at a loss for a tax credit, buys them back         no harvesting
``costs``               monthly re-optimisation that charges itself for trading       cost-blind
``dfl``                 forecasts fitted by the decisions they drive                   least squares
``diversity``           weights mu^p of a drifting buy-and-hold mix (SPT)             buy-and-hold
``signatures``          tilts linear in the signature of the recent price path        base portfolio
``entropy``             views reweight history, then mean against CVaR                no views
``conformal``           worst case sized by past forecast errors                      normal theory
``shrinkage``           minimum variance on nonlinear shrinkage (QIS)                 linear shrinkage
``hrp``                 hierarchical risk parity with the Schur dial                  minimum variance
``causal``              minimum variance on a causal graph's covariance               correlation
``goals``               the mix that makes reaching a goal most likely                best fixed mix
``reference``           one budget of active risk around a reference mix              reference mix
``audit``               is the best of all these strategies more than luck?           all held equally
======================  ============================================================  ===================

``run_method`` runs one; ``run_all`` loads prices once and runs them all, for the summary cards.
"""

from __future__ import annotations

import math
import types
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from datetime import date
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

from ..errors import EfrontierError, InputError
from ..i18n import N_, Name, listing, msg, number, reason
from . import (audit, causal, conformal, costs, dfl, diversity, entropy, goals, hrp, reference, regimes, shrinkage,
               signatures, taxloss)
from .common import MarketData, MethodResult, load_market

__all__ = ["METHODS", "ORDER", "Method", "MethodResult", "MarketData", "SummaryResult", "load_market",
           "run_method", "run_all", "base_weights", "make_settings", "describe"]

#: Longest list a setting may hold (grids, sweeps, lookbacks), so that one request stays affordable.
MAX_LIST = 20
#: Allowed range of each setting (a list's every value, a mapping's every value), by name, for all methods.
BOUNDS = {
    "penalty": (0.0, 1e6), "penalties": (0.0, 1e6), "train_years": (1.0, 60.0), "min_train_years": (0.5, 60.0),
    "validation_years": (0.25, 20.0), "refit_months": (1, 120), "delay": (0, 21), "downside_halflife": (1, 2520), "sortino_halflives": (1, 2520),
    "asset_costs": (0.0, 1000.0), "multiplier": (0.0, 1000.0), "sweep": (0.0, 1000.0), "risk_aversion": (0.01, 1000.0),
    "lookback_days": (21, 2520), "initial": (0.0, 1e12), "monthly": (0.0, 1e12), "short_rate": (0.0, 1.0),
    "long_rate": (0.0, 1.0), "long_after_days": (0, 3650), "threshold": (0.0, 0.99), "lookbacks": (2, 2520),
    "min_train_months": (6, 600), "ridge": (0.0, 1e6), "p": (-5.0, 1.0), "grid": (-5.0, 1.0), "caps": (0.0, 1e18),
    "lookback": (5, 2520), "cost_bp": (0.0, 1000.0), "years": (0.25, 60.0),
    "halflife_days": (10, 5000), "view_confidence": (0.0, 1.0), "cvar_level": (0.5, 0.995), "cvar_aversion": (0.0, 100.0),
    "views": (-0.9, 10.0), "coverage": (0.5, 0.99), "calibration_months": (12, 600), "dial": (0.0, 1.0),
    "dials": (0.0, 1.0), "lookback_weeks": (52, 2600), "min_t": (0.0, 10.0), "yearly": (0.0, 1e12), "goal": (0.0, 1e15),
    "horizon": (1, 40), "mixes": (3, 40), "mean_shrink": (0.0, 1.0), "simulations": (200, 20000),
    "active_risk": (0.001, 0.5), "blocks": (4, 14),
}


@dataclass(frozen=True)
class Method:
    key: str
    title: str
    module: object
    settings: type
    page: str
    icon: str
    blurb: str
    evidence: tuple[tuple[str, str], ...]


METHODS: dict[str, Method] = {
    "regimes": Method(
        "regimes", regimes.TITLE, regimes, regimes.RegimeSettings, "method_regimes", ":material/swap_vert:",
        N_("Steps out of an asset while a statistical jump model labels its regime bearish."),
        (("Shu, Yu and Mulvey 2024", "https://doi.org/10.1057/s41260-024-00376-x"),
         ("Nystrup et al. 2020", "https://doi.org/10.1016/j.eswa.2020.113307"),
         ("Li et al. 2025", "https://doi.org/10.3390/math13172837"))),
    "taxloss": Method(
        "taxloss", taxloss.TITLE, taxloss, taxloss.TaxSettings, "method_taxloss", ":material/receipt_long:",
        N_("Sells tax lots standing at a loss for a tax credit and buys the assets back."),
        (("Chaudhuri, Burnham and Lo 2020", "https://doi.org/10.1080/0015198x.2020.1760064"),
         ("Khang, Paradise and Dickson 2021", "https://doi.org/10.1080/0015198x.2021.1963187"))),
    "costs": Method(
        "costs", costs.TITLE, costs, costs.CostSettings, "method_costs", ":material/payments:",
        N_("Re-optimises monthly from the drifted weights and charges itself for every trade."),
        (("Ledoit and Wolf 2025", "https://doi.org/10.1016/j.qref.2025.101962"),)),
    "dfl": Method(
        "dfl", dfl.TITLE, dfl, dfl.DFLSettings, "method_dfl", ":material/model_training:",
        N_("Fits return forecasts by the cost of the portfolio decisions they lead to."),
        (("Butler and Kwon 2023", "https://doi.org/10.1080/14697688.2022.2162432"),
         ("Costa and Iyengar 2023", "https://doi.org/10.1080/14697688.2023.2236148"))),
    "diversity": Method(
        "diversity", diversity.TITLE, diversity, diversity.DiversitySettings, "method_diversity",
        ":material/donut_large:",
        N_("Holds mu^p of a buy-and-hold mix and rebalances to it, from stochastic portfolio theory."),
        (("Fernholz 2002", "https://doi.org/10.1007/978-1-4757-3699-1"),
         ("Vervuurt and Karatzas 2015", "https://doi.org/10.1007/s10436-015-0263-3"))),
    "signatures": Method(
        "signatures", signatures.TITLE, signatures, signatures.SignatureSettings, "method_signatures",
        ":material/gesture:",
        N_("Tilts the portfolio linearly in the signature (iterated integrals) of the recent price path."),
        (("Cuchiero and Möller 2025", "https://doi.org/10.1137/24m1700223"),
         ("Noguer i Alonso 2026", "https://doi.org/10.48550/arXiv.2608.02355"))),
    "entropy": Method(
        "entropy", entropy.TITLE, entropy, entropy.EntropySettings, "method_entropy", ":material/visibility:",
        N_("Reweights past scenarios until they agree with a view, then trades mean against tail loss."),
        (("Meucci 2008", "https://doi.org/10.48550/arXiv.1012.2848"),
         ("Sebastian and Gebbie 2019", "https://doi.org/10.48550/arXiv.1910.05555"))),
    "conformal": Method(
        "conformal", conformal.TITLE, conformal, conformal.ConformalSettings, "method_conformal", ":material/shield:",
        N_("Protects against a worst case whose size is calibrated on its own past forecast errors."),
        (("Chenreddy and Delage 2024", "https://doi.org/10.48550/arXiv.2403.04670"),
         ("Ryan 2026", "https://doi.org/10.48550/arXiv.2608.01494"))),
    "shrinkage": Method(
        "shrinkage", shrinkage.TITLE, shrinkage, shrinkage.ShrinkageSettings, "method_shrinkage", ":material/compress:",
        N_("Minimum variance on a covariance matrix whose eigenvalues are each corrected separately."),
        (("Ledoit and Wolf 2022", "https://doi.org/10.3150/20-BEJ1315"),
         ("Ledoit and Wolf 2017", "https://doi.org/10.1093/rfs/hhx052"))),
    "hrp": Method(
        "hrp", hrp.TITLE, hrp, hrp.HRPSettings, "method_hrp", ":material/account_tree:",
        N_("Splits capital down a tree of similar assets, with a dial from risk parity to minimum variance."),
        (("López de Prado 2016", "https://doi.org/10.3905/jpm.2016.42.4.059"),
         ("Cotton 2024", "https://doi.org/10.48550/arXiv.2411.05807"),
         ("Trucíos 2026", "https://doi.org/10.1007/s00181-026-02900-x"))),
    "causal": Method(
        "causal", causal.TITLE, causal, causal.CausalSettings, "method_causal", ":material/hub:",
        N_("Learns which assets lead which, and optimises on the covariance those links imply."),
        (("Muthu 2026", "https://doi.org/10.48550/arXiv.2611.39911"),
         ("Rodriguez Dominguez 2025", "https://doi.org/10.48550/arXiv.2507.23138"))),
    "goals": Method(
        "goals", goals.TITLE, goals, goals.GoalSettings, "method_goals", ":material/flag:",
        N_("Changes the mix each year to make reaching an amount by a date as likely as possible."),
        (("Das et al. 2019", "https://doi.org/10.1007/s10287-019-00351-7"),)),
    "reference": Method(
        "reference", reference.TITLE, reference, reference.ReferenceSettings, "method_reference", ":material/anchor:",
        N_("Holds a simple reference mix and spends one budget of active risk across everything at once."),
        (("Thinking Ahead Institute 2025",
          "https://www.thinkingaheadinstitute.org/content/uploads/2025/04/FF-TAI_AOPS24_ClosingReport_v4.pdf"),)),
    "audit": Method(
        "audit", audit.TITLE, audit, audit.AuditSettings, "method_audit", ":material/fact_check:",
        N_("Counts every strategy tried on these pages and asks whether the best one is more than luck."),
        (("Bailey et al. 2016", "https://doi.org/10.21314/JCF.2016.322"),
         ("Bailey and López de Prado 2014", "https://doi.org/10.3905/jpm.2014.40.5.094"),
         ("McLean and Pontiff 2016", "https://doi.org/10.1111/jofi.12365"))),
}
#: Menu order: the rank of each method in the evidence review. The audit comes last because it judges the others.
ORDER = ("regimes", "taxloss", "costs", "dfl", "diversity", "signatures", "entropy", "conformal", "shrinkage", "hrp",
         "causal", "goals", "reference", "audit")


def base_weights(result) -> tuple[dict[str, float], str]:
    """The base portfolio of a frontier run: its maximum-DSR mix, else maximum Sharpe, else minimum
    variance; equal weight when that mix sells short (the methods hold long positions)."""
    assets = list(result.inputs.assets)
    for portfolio, label in ((getattr(result.dsr, "best", None), msg("maximum-DSR portfolio")),
                             (result.frontier.tangency, msg("maximum-Sharpe portfolio")),
                             (result.frontier.gmv, msg("minimum-variance portfolio"))):
        if portfolio is not None and (portfolio.weights >= -1e-9).all():
            return {a: max(float(w), 0.0) for a, w in zip(assets, portfolio.weights)}, label
    return {a: 1.0 / len(assets) for a in assets}, msg("equal weight (the frontier portfolios sell short)")


def make_settings(key: str, overrides: Mapping[str, Any] | None = None):
    """Method ``key``'s settings with ``overrides`` applied. Text values (from the command line) are converted:
    lists as ``"0.5,0,-0.5"``, mappings as ``"SPY:50,AGG:20"``, booleans as true/false and ``none`` for nothing."""
    if key not in METHODS:
        raise InputError(msg("no method '{key}'; choose one of {choices}", key=key, choices=listing(ORDER)))
    method = METHODS[key]
    if overrides is not None and not isinstance(overrides, Mapping):
        raise InputError(msg("the settings of {key} must be an object of name: value", key=key))
    hints = get_type_hints(method.settings)
    names = [f.name for f in fields(method.settings)]
    values = {}
    for name, raw in (overrides or {}).items():
        if name not in names:
            raise InputError(msg("{method} has no setting '{name}'; it has {names}", method=method.title, name=name,
                                 names=listing(names)))
        values[name] = _coerce(hints[name], raw, f"{key}.{name}")
    for name, v in values.items():
        lo, hi = BOUNDS.get(name, (-math.inf, math.inf))
        items = v.values() if isinstance(v, Mapping) else v if isinstance(v, tuple) else [] if v is None else [v]
        if any(isinstance(x, (int, float)) and not isinstance(x, bool) and not lo <= x <= hi for x in items):
            raise InputError(msg("{key}.{name} must be between {low} and {high}", key=key, name=name,
                                 low=number(lo, "g"), high=number(hi, "g")))
    return replace(method.settings(), **values)


def _coerce(tp, raw, label: str):
    origin, args = get_origin(tp), get_args(tp)
    empty = raw is None or (isinstance(raw, str) and raw.strip().lower() in ("", "none", "null"))
    if origin in (Union, types.UnionType):
        if empty and type(None) in args:
            return None
        tp = next(a for a in args if a is not type(None))
        origin, args = get_origin(tp), get_args(tp)
    if origin is tuple or tp is tuple:
        items = [] if empty else raw.split(",") if isinstance(raw, str) else list(raw) \
            if isinstance(raw, (list, tuple)) else [raw]
        items = [x for x in items if not (isinstance(x, str) and not x.strip())]
        if len(items) > MAX_LIST:
            raise InputError(msg("{label} may list at most {n} values", label=label, n=MAX_LIST))
        return tuple(_coerce(args[0] if args else float, x, label) for x in items)
    if empty:
        raise InputError(msg("{label} needs a value", label=label))
    if origin is Literal:
        if raw not in args:
            raise InputError(msg("{label} must be one of {choices}", label=label, choices=listing(args)))
        return raw
    if tp is dict or origin is dict:
        pairs = raw.items() if isinstance(raw, Mapping) else \
            [part.partition(":")[::2] for part in str(raw).split(",") if part.strip()]
        out = {}
        for k, v in pairs:
            if len(out) >= 500:
                raise InputError(msg("{label} has too many entries", label=label))
            out[str(k).strip()] = _coerce(float, v, f"{label}.{k}")
        return out
    if tp is bool:
        if isinstance(raw, bool):
            return raw
        text = str(raw).strip().lower()
        if text in ("true", "1", "yes", "on"):
            return True
        if text in ("false", "0", "no", "off"):
            return False
        raise InputError(msg("{label} must be true or false, not '{value}'", label=label, value=raw))
    if tp in (int, float):
        if isinstance(raw, bool):
            raise InputError(msg("{label} must be a number, not '{value}'", label=label, value=raw))
        try:
            v = float(raw)
        except (TypeError, ValueError):
            raise InputError(msg("{label} must be a number, not '{value}'", label=label, value=raw)) from None
        if not math.isfinite(v):
            raise InputError(msg("{label} must be a finite number", label=label))
        if tp is int:
            if not v.is_integer():
                raise InputError(msg("{label} must be a whole number, not '{value}'", label=label, value=raw))
            return int(v)
        return v
    if tp is str:
        return str(raw)
    return raw


def describe() -> list[dict]:
    """Every method's key, title, summary, default settings and published evidence."""
    out = []
    for k in ORDER:
        m = METHODS[k]
        hints = get_type_hints(m.settings)
        out.append({"key": k, "title": m.title, "summary": m.blurb,
                    "settings": {f.name: {"default": _plain(getattr(m.settings(), f.name)),
                                          "type": _type_name(hints[f.name])} for f in fields(m.settings)},
                    "evidence": [{"source": t, "url": u} for t, u in m.evidence]})
    return out


def _plain(v):
    return list(v) if isinstance(v, tuple) else v


def _type_name(tp) -> str:
    origin, args = get_origin(tp), get_args(tp)
    if origin in (Union, types.UnionType):
        return " or ".join(_type_name(a) for a in args)
    if origin is tuple:
        return f"list of {_type_name(args[0])}" if args else "list"
    if origin is Literal:
        return "one of " + ", ".join(map(str, args))
    if tp is type(None):
        return "none"
    names = {float: "number", int: "whole number", bool: "true or false", str: "text", dict: "mapping of asset to number"}
    return names.get(tp, getattr(tp, "__name__", str(tp)))


def _check_weights(weights: Mapping[str, float] | None, assets) -> None:
    if weights is None:
        return
    unknown = [k for k in weights if k not in assets]
    if unknown:
        raise InputError(msg("the base weights name {names}, which {n|is|are} not among the assets ({assets})",
                             names=listing(unknown), n=len(unknown), assets=listing(assets)))
    bad = [k for k, w in weights.items() if not (isinstance(w, (int, float)) and math.isfinite(w) and w >= 0)]
    if bad:
        raise InputError(msg("base weights must be zero or more: {names}", names=listing(bad)))
    if sum(weights.values()) <= 0:
        raise InputError(msg("the base weights add up to zero"))


def run_method(key: str, config, workspace, settings=None, weights: dict | None = None, end: date | None = None,
               market: MarketData | None = None, progress=None, cash: str = "tbill",
               results: dict | None = None) -> MethodResult:
    """Run one method on ``config``'s assets (prices loaded unless ``market`` is given). ``results`` are finished
    runs of the other methods for the audit to judge; without them it runs the others itself."""
    if key not in METHODS:
        raise InputError(msg("no method '{key}'; choose one of {choices}", key=key, choices=listing(ORDER)))
    method = METHODS[key]
    s = settings or method.settings()
    data = market.since(s.years) if market is not None else \
        load_market(config, workspace, s.years, end, progress or _q, cash=cash)
    _check_weights(weights, data.assets)
    extra = {"results": results} if key == "audit" else {}
    result = method.module.run(data, s, weights, progress, **extra)
    if config is not None:
        result.settings["base_currency"] = config.data.base_currency
    return result


def _q(_: str) -> None:
    return None


@dataclass
class SummaryResult:
    results: dict[str, MethodResult] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    base_label: str = ""
    weights: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"base_portfolio": self.base_label, "base_weights": dict(self.weights),
                "methods": {k: self.results[k].to_dict() for k in ORDER if k in self.results},
                "errors": dict(self.errors)}

    def lines(self) -> list[str]:
        out = []
        for k in ORDER:
            if k in self.results:
                out.append(self.results[k].summary())
            elif k in self.errors:
                out.append(msg("{method}: not computed ({reason})", method=Name(METHODS[k].title),
                               reason=self.errors[k]))
        return out


def run_all(config, workspace, weights: dict | None = None, settings: dict | None = None, end: date | None = None,
            base_label: str = "equal weight", progress=None, cash: str = "tbill") -> SummaryResult:
    """Load prices once (for the longest history any method asks for) and run every method."""
    settings = settings or {}
    chosen = {k: settings.get(k) or METHODS[k].settings() for k in ORDER}
    years = max(s.years for s in chosen.values())
    out = SummaryResult(base_label=base_label, weights=dict(weights or {}))
    market = load_market(config, workspace, years, end, progress or _q, cash=cash)
    _check_weights(weights, market.assets)
    for i, k in enumerate(ORDER):
        if progress:
            progress(msg("{method} ({i} of {n})", method=Name(METHODS[k].title), i=i + 1, n=len(ORDER)))
        try:
            out.results[k] = run_method(k, config, workspace, chosen[k], weights, market=market, progress=None,
                                        results=out.results)
        except EfrontierError as exc:
            out.errors[k] = reason(exc)
    return out
