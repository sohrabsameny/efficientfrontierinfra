"""Command-line interface: ``efrontier <command>``.

    efrontier frontier SPY AGG GLD BTC --rf 0.04          quick frontier for a list of assets
    efrontier run configs/example.yaml                    full run from a config file
    efrontier rolling SPY AGG GLD --window 2 --years 25    maximum-DSR mix in rolling windows
    efrontier assets import MYFUND my_fund.csv            add your own price or return series
    efrontier assets template --values returns_pct        print a CSV template to fill in
    efrontier assets add "Emaar Properties"               resolve a new asset with the LLM
    efrontier assets add-manual KEY --provider yahoo --symbol ...   a known market symbol
    efrontier assets list | show KEY | remove KEY | export | import-bundle FILE
    efrontier fetch yahoo:AAPL                            check that a source returns prices
    efrontier serve                                       REST API (needs efrontier[api])
    efrontier web                                         Streamlit app (needs efrontier[web])

LLM keys are read from ANTHROPIC_API_KEY, OPENROUTER_API_KEY or EFRONTIER_LLM_API_KEY, from
``--llm-key-prompt`` (typed, not echoed) or from ``--llm-key`` (which shell history keeps).
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .errors import EfrontierError, InputError, UnconfirmedAssetError

#: The same as efrontier.assets.CATEGORIES, kept here so that building the parser imports nothing heavy.
CATEGORY_CHOICES = ("equities", "bonds", "real_estate", "commodities", "crypto", "currencies", "other")

EXAMPLE_CONFIG = """\
# efrontier v{version} example configuration
name: example
assets:                       # registry keys, aliases, provider:symbol, or free text (resolved by the LLM)
  - SPY
  - AGG
  - GLD
  - BTC
  - yahoo:EFA
risk_free_rate: 0.04          # annualised; enables the tangency portfolio and the capital market line
period:
  lookback_years: 5           # or start: 2020-01-01 and end: 2025-12-31
estimation:
  frequency: weekly           # daily | weekly | monthly | quarterly | auto (coarsest frequency among the assets)
  mean: historical            # historical | ewma
  covariance: ledoit_wolf     # sample | ledoit_wolf | ewma
  # expected_returns: {{SPY: 0.07}}   # optional annualised overrides
constraints:
  short_selling: false        # long-only by default
  # default_bounds: [0, 0.4]  # per-asset caps
  # bounds: {{BTC: [0, 0.1]}}
  # groups: [{{name: crypto, assets: [BTC], max: 0.1}}]
frontier:
  points: 100
  compare_unconstrained: true # overlay the frontier with short selling allowed
analysis:
  reference_portfolios: [equal_weight, inverse_volatility, risk_parity, max_diversification]
  # custom_portfolios:        # your own allocations, compared with the frontier
  #   My 60/40: {{SPY: 0.6, AGG: 0.4}}
  dsr:                        # deflated Sharpe ratio: the portfolio most likely to beat luck
    sr0_from: simulated       # simulated (your search on no-skill resamples) | assets | effective_assets
    trials: null              # your own N, for example every configuration you tried; overrides sr0_from
    trials_variance: null     # with an N: annualised variance of your trials' Sharpe ratios; null = 1/(T-1)
    confidence: 0.95
    search: all               # all (every portfolio within your limits) | frontier (frontier points only)
  dro:                        # Wasserstein DRO: the best worst case over distributions near the history
    radius: null              # null = blocked k-fold cross-validation; or your radius, in radius_unit
    radius_unit: volatility   # volatility (multiples of the median asset volatility a period) | return
    risk_aversion: 1.0        # weight of the CVaR against the mean loss
    cvar_level: 0.95          # CVaR of the worst 5% of periods
    folds: 5
    robust_frontier: true     # also the robust mean-variance frontier (same radius)
plot:
  color_cloud_by_sharpe: false
  log_growth: true            # growth chart on a log scale
llm:
  provider: auto              # auto | anthropic | openrouter (key from the environment)
  auto_accept: false          # ask before adding LLM-resolved assets
data:
  base_currency: USD
output:
  dir: runs
"""


def _err(msg: str) -> None:
    print(msg, file=sys.stderr)


def _progress(msg: str) -> None:
    print(f"  {msg}", file=sys.stderr)


def _confirm_interactive(resolution) -> bool:
    _err("\nNew asset proposed by the LLM:\n" + resolution.describe())
    if not sys.stdin.isatty():
        return False
    answer = input("Add this asset to the registry? [y/N] ").strip().lower()
    return answer in ("y", "yes")


def _llm_key(args) -> str | None:
    if getattr(args, "llm_key_prompt", False):
        return getpass.getpass("LLM API key (Anthropic sk-ant-... or OpenRouter sk-or-...): ").strip() or None
    return getattr(args, "llm_key", None)


def _workspace(args):
    from .pipeline import Workspace

    return Workspace(args.home, base_dir=getattr(args, "base_dir", None))


def _print_summary(result) -> None:
    f, inputs = result.frontier, result.inputs
    print(f"\nEfficient frontier: {result.config.name}  ({f.engine} engine, {len(f.efficient)} points)")
    print(f"{'asset':<12}{'exp. return':>13}{'volatility':>12}  source")
    for i, a in enumerate(inputs.assets):
        src = next((x.spec.source_ref for x in result.assets if x.spec.key == a), "direct input")
        print(f"{a:<12}{inputs.mu[i]:>13.2%}{inputs.vol[i]:>12.2%}  {src}")
    rows = [("GMV", f.gmv)] + ([("Max Sharpe", f.tangency)] if f.tangency else [])
    if result.dsr is not None:
        rows.append(("Max DSR", result.dsr.best))
    if result.dro is not None:
        rows.append(("Wasserstein DRO", result.dro.portfolio))
    for label, p in rows:
        top = sorted(zip(inputs.assets, p.weights), key=lambda t: -abs(t[1]))
        weights = ", ".join(f"{k} {w:.1%}" for k, w in top if abs(w) >= 0.0005)
        sharpe = f", Sharpe {p.sharpe:.2f}" if p.sharpe is not None else ""
        print(f"\n{label}: return {p.expected_return:.2%}, volatility {p.volatility:.2%}{sharpe}\n  {weights}")
    if result.dsr is not None:
        from .dsr import probability

        d, s = result.dsr, result.dsr.stats
        print(f"\nDeflated Sharpe ratio: {d.verdict()}")
        print(f"  {d.benchmark.describe()}; realised Sharpe {s.sharpe_annual:.2f} a year, skewness {s.skewness:.2f}, "
              f"kurtosis {s.kurtosis:.1f}, PSR(0) {probability(s.psr0)}")
        for note in d.notes:
            print(f"  note: {note}")
    elif result.dsr_note and result.estimation is not None:
        print(f"\nDeflated Sharpe ratio: not computed ({result.dsr_note})")
    if result.dro is not None:
        d, e = result.dro, result.dro.stats
        print(f"\nWasserstein DRO: {d.describe()}")
        print(f"  worst case: return {e['worst_case_return']:.2%} a year (estimate {d.portfolio.expected_return:.2%}), "
              f"CVaR {d.settings.cvar_level:.0%} {e['worst_case_cvar_period']:.2%} a period (history {e['cvar_period']:.2%})")
        if d.robust:
            print(f"  robust frontier: {len(d.robust)} points, worst-case return {d.robust[0].worst_return:.2%} to "
                  f"{d.robust[-1].worst_return:.2%} a year")
        for note in d.notes:
            print(f"  note: {note}")
    elif result.dro_note and result.estimation is not None:
        print(f"\nWasserstein DRO: not computed ({result.dro_note})")
    others = [(k, p) for k, p in result.key_portfolios().items()
              if k not in ("Min variance (GMV)", "Max Sharpe", "Max DSR", "Wasserstein DRO")]
    if others:
        print(f"\n{'portfolio':<24}{'return':>9}{'volatility':>12}{'Sharpe':>8}")
        for label, p in others:
            sharpe = f"{p.sharpe:.2f}" if p.sharpe is not None else "n/a"
            print(f"{label[:23]:<24}{p.expected_return:>9.2%}{p.volatility:>12.2%}{sharpe:>8}")
    if result.warnings:
        print("\nWarnings:")
        for w in result.warnings:
            print(f"  ! {w}")
    if result.outputs:
        print("\nOutputs:")
        for k, p in result.outputs.items():
            print(f"  {k:<16} {p}")


def _apply_llm_overrides(config, args):
    llm = config.llm
    if getattr(args, "llm_provider", None):
        llm = llm.model_copy(update={"provider": args.llm_provider})
    if getattr(args, "llm_model", None):
        llm = llm.model_copy(update={"model": args.llm_model})
    if getattr(args, "yes", False):
        llm = llm.model_copy(update={"auto_accept": True})
    return config.model_copy(update={"llm": llm})


def _apply_dsr_overrides(config, args):
    """--dsr-* flags override analysis.dsr of the configuration."""
    updates = {}
    if getattr(args, "no_dsr", False):
        updates["enabled"] = False
    for flag, key in (("dsr_sr0", "sr0_from"), ("dsr_trials", "trials"), ("dsr_variance", "trials_variance"),
                      ("dsr_confidence", "confidence"), ("dsr_search", "search"), ("dsr_simulations", "simulations")):
        value = getattr(args, flag, None)
        if value is not None:
            updates[key] = value
    if not updates:
        return config
    from .config import DSRConfig

    dsr = _validated(DSRConfig, {**config.analysis.dsr.model_dump(), **updates}, "--dsr-*")
    return config.model_copy(update={"analysis": config.analysis.model_copy(update={"dsr": dsr})})


def _validated(model, values: dict, flags: str):
    """``model`` built from ``values``, with a plain error naming the flags when a value is out of range."""
    from pydantic import ValidationError

    try:
        return model.model_validate(values)
    except ValidationError as exc:
        lines = [f"  {'.'.join(str(x) for x in e.get('loc', ()))}: {e.get('msg')}" for e in exc.errors()]
        raise InputError(f"invalid {flags} option:\n" + "\n".join(lines)) from None


def _apply_dro_overrides(config, args):
    """--dro-* flags override analysis.dro of the configuration."""
    updates = {}
    if getattr(args, "no_dro", False):
        updates["enabled"] = False
    if getattr(args, "no_robust_frontier", False):
        updates["robust_frontier"] = False
    for flag, key in (("dro_radius", "radius"), ("dro_radius_unit", "radius_unit"), ("dro_risk_aversion", "risk_aversion"),
                      ("dro_cvar", "cvar_level"), ("dro_folds", "folds")):
        value = getattr(args, flag, None)
        if value is not None:
            updates[key] = value
    if not updates:
        return config
    from .config import DROConfig

    dro = _validated(DROConfig, {**config.analysis.dro.model_dump(), **updates}, "--dro-*")
    return config.model_copy(update={"analysis": config.analysis.model_copy(update={"dro": dro})})


def _execute(config, args, base_dir: Path | None) -> int:
    from .pipeline import run

    config = _apply_dsr_overrides(config, args)
    config = _apply_dro_overrides(config, args)
    if getattr(args, "refresh", False):
        config = config.model_copy(update={"data": config.data.model_copy(update={"refresh": True})})
    if getattr(args, "no_png", False) or getattr(args, "no_html", False):
        plot = config.plot.model_copy(update={"png": not args.no_png, "html": not args.no_html})
        config = config.model_copy(update={"plot": plot})
    config = _apply_llm_overrides(config, args)
    args.base_dir = base_dir
    try:
        result = run(
            config,
            workspace=_workspace(args),
            llm_key=_llm_key(args),
            confirm=_confirm_interactive,
            progress=_progress,
            out_dir=args.out,
            base_dir=base_dir,
        )
    except UnconfirmedAssetError as exc:
        _err(f"error: {exc}. Re-run interactively, or with --yes to accept proposals at or above "
             f"llm.min_confidence ({config.llm.min_confidence}).")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(result.report(), indent=2))
    else:
        _print_summary(result)
    return 0


# --------------------------------------------------------------------------- commands


def cmd_run(args) -> int:
    from .config import load_config

    config, folder = load_config(args.config)
    return _execute(config, args, folder)


def cmd_frontier(args) -> int:
    from .config import parse_config

    raw: dict = {
        "name": args.name,
        "assets": list(args.assets),
        "risk_free_rate": args.rf,
        "period": {k: v for k, v in {"start": args.start, "end": args.end, "lookback_years": args.years}.items() if v is not None},
        "estimation": {"frequency": args.frequency, "covariance": args.covariance, "mean": args.mean},
        "constraints": {"short_selling": args.short},
        "frontier": {"points": args.points, "compare_unconstrained": args.compare},
        "data": {"base_currency": None if args.currency.lower() == "none" else args.currency},
    }
    if args.max_weight is not None:
        raw["constraints"]["default_bounds"] = [-args.max_weight if args.short else 0.0, args.max_weight]
    if args.out is None:
        args.out = "runs"
    return _execute(parse_config(raw), args, Path.cwd())


def cmd_rolling(args) -> int:
    from .atlas import atlas_html
    from .config import DSRConfig, parse_config
    from .dsr import probability
    from .rolling import RollingSettings, rolling_dsr, years_text

    if args.rf.strip().lower() in ("tbill", "t-bill"):
        rf_mode, rf = "tbill", args.fixed_rf
    else:
        try:
            rf_mode, rf = "fixed", float(args.rf)
        except ValueError:
            raise InputError(f"--rf must be 'tbill' or a number such as 0.04, not '{args.rf}'") from None
    dsr = {"enabled": True, "search": "all"}
    for flag, key in (("dsr_sr0", "sr0_from"), ("dsr_trials", "trials"), ("dsr_variance", "trials_variance"),
                      ("dsr_confidence", "confidence"), ("dsr_search", "search"), ("dsr_simulations", "simulations")):
        value = getattr(args, flag, None)
        if value is not None:
            dsr[key] = value
    raw: dict = {
        "name": "rolling",
        "assets": list(args.assets),
        "risk_free_rate": rf,
        "period": {"lookback_years": args.years, **({"end": args.end.isoformat()} if args.end else {})},
        "estimation": {"frequency": args.frequency, "covariance": args.covariance, "mean": args.mean},
        "constraints": {"short_selling": args.short},
        "analysis": {"dsr": _validated(DSRConfig, dsr, "--dsr-*").model_dump(), "dro": {"enabled": False}},
        "data": {"base_currency": None if args.currency.lower() == "none" else args.currency, "refresh": args.refresh},
    }
    if args.max_weight is not None:
        raw["constraints"]["default_bounds"] = [-args.max_weight if args.short else 0.0, args.max_weight]
    config = parse_config(raw)
    settings = RollingSettings(years=args.window, step=args.step, depth=args.years, rf=rf_mode)

    def progress(i: int, n: int, label: str) -> None:
        if i < n:
            _progress(f"window {i + 1} of {n}: {label}")

    result = rolling_dsr(config, workspace=_workspace(args), settings=settings, end=args.end, progress=progress)
    out = Path(args.out or "runs")
    out.mkdir(parents=True, exist_ok=True)
    stem = f"rolling_{result.windows[-1].end.isoformat()}_v{__version__}"  # the version has a dot: no with_suffix
    written = [out / f"{stem}.csv", out / f"{stem}.json"]
    result.frame().to_csv(written[0], index=False)
    written[1].write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
    if not args.no_html:
        written.append(out / f"{stem}.html")
        written[-1].write_text(atlas_html(result), encoding="utf-8")
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
        return 0
    print(f"\nMaximum-DSR mix through time: {', '.join(result.assets)}")
    print(f"Windows of {years_text(args.window)}, {years_text(args.step)} apart, back {args.years:g} years; "
          f"risk-free rate: {result.rf_source}\n")
    turnover = result.turnover()
    for w, t in zip(result.windows, turnover):
        if not w.ok:
            print(f"  {w.label:<17} not computed: {w.error}")
            continue
        mix = ", ".join(f"{k} {w.weights[k]:.0%}" for k in sorted(w.weights, key=lambda k: -w.weights[k])
                        if abs(w.weights[k]) >= 0.005)
        verdict = "passes" if w.passes else "      "
        change = "" if t is None else f"  change {t:.0%}"
        print(f"  {w.label:<17} DSR {probability(w.dsr):>6} {verdict}  {mix}{change}")
    for note in result.warnings:
        print(f"\nwarning: {note}")
    print(f"\n{result.summary()}.")
    for path in written:
        print(f"  wrote {path}")
    return 0


def _key_values(text: str, flag: str) -> dict[str, str]:
    """``"A=1,B=2"`` as a mapping (values stay text)."""
    out: dict[str, str] = {}
    for part in text.split(","):
        if not part.strip():
            continue
        key, sep, value = part.partition("=")
        if not sep or not key.strip():
            raise InputError(f"{flag} takes NAME=VALUE pairs separated by commas, not '{part.strip()}'")
        out[key.strip()] = value.strip()
    return out


def cmd_methods(args) -> int:
    import pandas as pd

    from .config import parse_config
    from .methods import METHODS, ORDER, make_settings, run_all, run_method

    keys = ORDER if args.method == "all" else (args.method,)
    if args.rf.strip().lower() in ("tbill", "t-bill"):
        cash, rf = "tbill", args.fixed_rf
    else:
        try:
            cash, rf = "fixed", float(args.rf)
        except ValueError:
            raise InputError(f"--rf must be 'tbill' or a number such as 0.04, not '{args.rf}'") from None
    raw: dict = {
        "name": "methods",
        "assets": list(args.assets),
        "risk_free_rate": rf,
        "constraints": {"short_selling": False},
        "data": {"base_currency": None if args.currency.lower() == "none" else args.currency, "refresh": args.refresh},
    }
    if args.max_weight is not None:
        raw["constraints"]["default_bounds"] = [0.0, args.max_weight]
    config = parse_config(raw)
    overrides: dict[str, dict] = {k: {} for k in keys}
    for item in args.set or []:
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise InputError(f"--set takes NAME=VALUE or METHOD.NAME=VALUE, not '{item}'")
        method, dot, field_name = name.strip().rpartition(".")
        if dot:
            if method not in keys:
                raise InputError(f"--set {name}: '{method}' is not among the methods run ({', '.join(keys)})")
            overrides[method][field_name] = value
            continue
        takers = [k for k in keys if field_name in METHODS[k].settings.__dataclass_fields__]
        if not takers:
            raise InputError(f"--set {name}: no method run here has that setting")
        for k in takers:
            overrides[k][field_name] = value
    for k in keys:
        if args.years is not None:
            overrides[k]["years"] = args.years
        if args.cost_bp is not None:
            overrides[k]["cost_bp"] = args.cost_bp
    settings = {k: make_settings(k, overrides[k]) for k in keys}
    weights = None
    if args.weights:
        weights = {}
        for a, w in _key_values(args.weights, "--weights").items():
            try:
                weights[a] = float(w)
            except ValueError:
                raise InputError(f"--weights: '{w}' is not a number") from None
    label = "the weights given" if weights else "equal weight"
    if args.method == "all":
        summary = run_all(config, _workspace(args), weights, settings, args.end, base_label=label,
                          progress=_progress, cash=cash)
        results, errors = summary.results, summary.errors
        payload = summary.to_dict()
    else:
        result = run_method(args.method, config, _workspace(args), settings[args.method], weights, args.end,
                            progress=_progress, cash=cash)
        results, errors = {args.method: result}, {}
        payload = result.to_dict()
    if not results:
        raise InputError("no method could be computed: " + "; ".join(f"{k}: {e}" for k, e in errors.items()))
    out = Path(args.out or "runs")
    out.mkdir(parents=True, exist_ok=True)
    end = max(r.end for r in results.values())
    stem = f"methods_{args.method}_{end.isoformat()}_v{__version__}"  # the version has a dot: no with_suffix
    written = [out / f"{stem}.json", out / f"{stem}.csv"]
    written[0].write_text(json.dumps(payload, indent=2), encoding="utf-8")
    rows = []
    for k in ORDER:
        if k in results:
            r = results[k]
            rows += [{"method": k, "strategy": name, **metrics} for name, metrics in r.strategies.items()]
    pd.DataFrame(rows).to_csv(written[1], index=False)
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0
    first = next(iter(results.values()))
    print(f"\nMethods on {', '.join(first.assets)}; base portfolio: {label}; cash: {first.rf_source}\n")
    for k in ORDER:
        if k in results:
            r = results[k]
            print(f"  {r.title} ({r.start:%b %Y} to {r.end:%b %Y})")
            print(f"    {r.headline.get('label', '')}: {r.headline.get('text', '')}")
            print(f"    {r.headline.get('detail', '')}; {r.gain_verdict}")
        elif k in errors:
            print(f"  {METHODS[k].title}: not computed ({errors[k]})")
    notes = sorted({n for r in results.values() for n in r.notes if n})
    for note in notes:
        print(f"\nnote: {note}")
    print()
    for path in written:
        print(f"  wrote {path}")
    return 0


def cmd_assets(args) -> int:
    from .assets import AssetSpec

    ws = _workspace(args)
    reg = ws.registry
    if args.assets_cmd == "list":
        entries = reg.entries(include_builtin=not args.user_only)
        if args.json:
            print(json.dumps([e.model_dump(mode="json", exclude_none=True) for e in entries], indent=2))
            return 0
        order = {c: i for i, c in enumerate(CATEGORY_CHOICES)}
        entries = sorted(entries, key=lambda e: (order.get(e.category or "other", len(order)), e.key.lower()))
        current = None
        for e in entries:
            if e.category != current:
                current = e.category
                print(f"\n{e.category_label}")
                print(f"  {'key':<12}{'type':<13}{'source':<30}{'origin':<10}name")
            print(f"  {e.key:<12}{e.instrument_type:<13}{e.source_ref[:29]:<30}{e.origin:<10}{e.name}")
        print(f"\nregistry file: {reg.path}")
        return 0
    if args.assets_cmd == "show":
        spec = reg.get(args.key)
        if spec is None:
            _err(f"no asset '{args.key}' in the registry")
            return 1
        print(json.dumps(spec.model_dump(mode="json", exclude_none=True), indent=2))
        return 0
    if args.assets_cmd == "remove":
        if ws.remove_asset(args.key):
            print(f"removed {args.key}")
            return 0
        _err(f"no asset '{args.key}' among your entries")
        return 1
    if args.assets_cmd == "import":
        path = Path(args.file).expanduser()
        if not path.is_file():
            _err(f"file not found: {path}")
            return 1
        dayfirst = True if args.day_first else (False if args.month_first else None)
        spec, parsed = ws.add_manual_asset(
            args.key, path, name=args.name, filename=path.name, kind=args.values, currency=args.currency,
            asset_class=args.asset_class, category=args.category, date_column=args.date_column,
            value_column=args.value_column, dayfirst=dayfirst, sheet=args.sheet, aliases=args.alias or [],
            overwrite=args.overwrite,
        )
        print(f"added {spec.key} ({spec.name}) from {path.name}")
        print(parsed.summary_text())
        for w in parsed.warnings:
            print(f"  note: {w}")
        if spec.currency is None:
            print("  note: no currency given; the series is used as it is, without conversion")
        return 0
    if args.assets_cmd == "template":
        from .data.manual import template_csv

        print(template_csv(args.values), end="")
        return 0
    if args.assets_cmd == "export":
        bundle = ws.export_bundle(args.keys or None)
        text = json.dumps(bundle, indent=2)
        if args.out:
            out = Path(args.out).expanduser()
            out.write_text(text + "\n", encoding="utf-8")
            print(f"exported {len(bundle['assets'])} assets to {out}")
        else:
            print(text)
        return 0
    if args.assets_cmd == "import-bundle":
        path = Path(args.file).expanduser()
        if not path.is_file():
            _err(f"file not found: {path}")
            return 1
        keys = ws.import_bundle(path.read_text(encoding="utf-8"), overwrite=args.overwrite)
        print(f"imported {len(keys)} assets: {', '.join(keys) or '(none)'}")
        return 0
    if args.assets_cmd == "add-manual":
        spec = AssetSpec(
            key=args.key, name=args.name or args.symbol, provider=args.provider, symbol=args.symbol,
            asset_class=args.asset_class, category=args.category, currency=args.currency,
            aliases=args.alias or [], origin="user",
        )
        if not args.no_check:
            series = ws.cache.get(ws.source(spec.provider), spec.symbol)
            s = series.summary()
            print(f"checked {spec.source_ref}: {s['observations']} prices, {s['first_date']} to {s['last_date']}, "
                  f"currency {series.currency}")
            if spec.currency is None and series.currency:
                spec = spec.model_copy(update={"currency": series.currency})
        stored = reg.add(spec, overwrite=args.overwrite)
        print(f"added {stored.key} = {stored.source_ref}")
        return 0
    if args.assets_cmd == "add":
        from .llm.providers import make_provider

        llm = make_provider(args.llm_provider or "auto", _llm_key(args), args.llm_model)
        _progress(f"resolving '{args.query}' with {llm.name}/{llm.model} ...")
        resolution = ws.resolver(llm).resolve(args.query, key_hint=args.key)
        if args.yes:
            _err(resolution.describe())
            ok = True
        else:
            ok = _confirm_interactive(resolution)
        if not ok:
            _err("not added (use --yes to accept without asking)")
            return 1
        stored = reg.add(resolution.spec, overwrite=args.overwrite)
        print(f"added {stored.key} = {stored.source_ref}")
        u = resolution.usage
        _progress(f"LLM usage: {u.get('requests')} requests, {u.get('input_tokens')} input and "
                  f"{u.get('output_tokens')} output tokens")
        return 0
    return 2


def cmd_fetch(args) -> int:
    from .assets import parse_reference

    ws = _workspace(args)
    ref = parse_reference(args.ref)
    spec = ref.spec if ref.kind == "explicit" else ws.registry.get(str(ref.text))
    if spec is None:
        _err(f"'{args.ref}' is not in the registry; use provider:symbol, for example yahoo:AAPL")
        return 1
    series = ws.cache.get(ws.source(spec.provider), spec.symbol, args.start, args.end, refresh=args.refresh)
    print(json.dumps({"asset": spec.key, "source": spec.source_ref, **series.summary(),
                      "metadata": {k: v for k, v in series.meta.items() if k != "from_cache"}}, indent=2, default=str))
    return 0


def cmd_serve(args) -> int:
    try:
        import uvicorn
    except ImportError:
        _err("the REST service needs extra packages: pip install 'efrontier[api]'")
        return 1
    if args.home:
        os.environ["EFRONTIER_HOME"] = str(Path(args.home).expanduser().resolve())
    uvicorn.run("efrontier.service:app", host=args.host, port=args.port, log_level="info")
    return 0


def cmd_web(args) -> int:
    try:
        import streamlit  # noqa: F401
    except ImportError:
        _err("the web app needs extra packages: pip install 'efrontier[web]'")
        return 1
    env = dict(os.environ)
    if args.home:
        env["EFRONTIER_HOME"] = str(Path(args.home).expanduser().resolve())
    env.setdefault("EFRONTIER_APP_MODE", "local")  # your own machine: registry and data persist in EFRONTIER_HOME
    app = Path(__file__).parent / "webapp" / "app.py"
    cmd = [sys.executable, "-m", "streamlit", "run", str(app), "--server.port", str(args.port),
           "--server.address", args.host, "--browser.gatherUsageStats", "false"]
    return subprocess.call(cmd, env=env)


def cmd_example(args) -> int:
    print(EXAMPLE_CONFIG.format(version=__version__), end="")
    return 0


# --------------------------------------------------------------------------- parser


def _add_llm_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("LLM (for assets not in the registry)")
    g.add_argument("--llm-provider", choices=["auto", "anthropic", "openrouter"])
    g.add_argument("--llm-model", help="for example claude-sonnet-5-5, or anthropic/claude-sonnet-5.5 on OpenRouter")
    g.add_argument("--llm-key", help="API key (prefer an environment variable: shell history keeps this)")
    g.add_argument("--llm-key-prompt", action="store_true", help="type the API key without echo")
    g.add_argument("--yes", "-y", action="store_true", help="accept LLM proposals at or above the confidence threshold")


def _add_dsr_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("deflated Sharpe ratio (needs price history)")
    g.add_argument("--dsr-sr0", choices=["simulated", "assets", "effective_assets"],
                   help="where SR0 comes from: your search on no-skill resamples (default), N = the number of "
                        "assets, or N = the effective number of assets")
    g.add_argument("--dsr-trials", type=float, metavar="N",
                   help="your own number of independent trials (overrides --dsr-sr0)")
    g.add_argument("--dsr-variance", type=float, metavar="V",
                   help="annualised variance of the Sharpe ratios across your trials, used with an N "
                        "(default: 1/(T-1) per period)")
    g.add_argument("--dsr-simulations", type=int, metavar="B", help="no-skill resamples for a simulated SR0 (200)")
    g.add_argument("--dsr-confidence", type=float, metavar="C", help="confidence level, default 0.95")
    g.add_argument("--dsr-search", choices=["all", "frontier"],
                   help="search every portfolio within your limits (default) or the frontier points only")
    g.add_argument("--no-dsr", action="store_true", help="skip the deflated Sharpe ratio")


def _add_dro_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("Wasserstein DRO, the worst-case portfolio (needs price history)")
    g.add_argument("--dro-radius", type=float, metavar="R",
                   help="radius of the Wasserstein ball (default: blocked k-fold cross-validation)")
    g.add_argument("--dro-radius-unit", choices=["volatility", "return"],
                   help="volatility: multiples of the median asset volatility a period (default); return: return "
                        "units a period")
    g.add_argument("--dro-risk-aversion", type=float, metavar="RHO", help="weight of the CVaR against the mean loss (1)")
    g.add_argument("--dro-cvar", type=float, metavar="BETA", help="CVaR level, default 0.95")
    g.add_argument("--dro-folds", type=int, metavar="K", help="cross-validation folds, default 5")
    g.add_argument("--no-robust-frontier", action="store_true", help="skip the robust mean-variance frontier")
    g.add_argument("--no-dro", action="store_true", help="skip the Wasserstein DRO")


def _add_output_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", help="output folder (default: output.dir of the config, or ./runs)")
    p.add_argument("--refresh", action="store_true", help="ignore the price cache")
    p.add_argument("--no-png", action="store_true", help="skip PNG charts")
    p.add_argument("--no-html", action="store_true", help="skip the HTML report")
    p.add_argument("--json", action="store_true", help="print the JSON report instead of a summary")


CURRENCY_HELP = ("base currency every price is converted to: USD (default), CNY, JPY, EUR or GBP; "
                 "'none' skips conversion")


def cmd_fx(args) -> int:
    from .data import BASE_CURRENCIES, FxRates

    ws = _workspace(args)
    rates = FxRates(ws.sources.get("yahoo"), ws.cache)
    base = args.base.upper()
    table = rates.table(base, args.years, args.end)
    if table.empty:
        raise InputError("no exchange rates in that window")
    frame = rates.all_pairs(args.years, args.end) if args.all else table.rename(columns=lambda c: f"{c}{base}")
    out = Path(args.out or "runs")
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"fx_{'all' if args.all else base}_{table.index[-1].date().isoformat()}_v{__version__}.csv"
    frame.to_csv(path, date_format="%Y-%m-%d", float_format="%.8g")
    print(f"\nExchange rates in {BASE_CURRENCIES[base]} ({base}), {table.index[0].date()} to {table.index[-1].date()}\n")
    for c in table.columns:
        s = table[c].dropna()
        print(f"  1 {c} = {s.iloc[-1]:.6g} {base}   {s.iloc[-1] / s.iloc[0] - 1:+.1%} since {s.index[0].date()}, "
              f"low {s.min():.6g}, high {s.max():.6g}")
    print(f"\n  wrote {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="efrontier", description="Efficient frontier infrastructure")
    parser.add_argument("--version", action="version", version=f"efrontier {__version__}")
    parser.add_argument("--home", help="folder for the asset registry and price cache (default: $EFRONTIER_HOME or ./.efrontier)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="run a YAML or JSON configuration")
    p.add_argument("config")
    _add_dsr_args(p)
    _add_dro_args(p)
    _add_output_args(p)
    _add_llm_args(p)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("frontier", help="quick frontier for a list of assets, without a config file")
    p.add_argument("assets", nargs="+", help="registry keys, aliases, provider:symbol or free text")
    p.add_argument("--name", default="frontier")
    p.add_argument("--rf", type=float, default=None, help="annualised risk-free rate, for example 0.04")
    p.add_argument("--start", type=date.fromisoformat)
    p.add_argument("--end", type=date.fromisoformat)
    p.add_argument("--years", type=float, help="lookback in years when --start is not given (default 5)")
    p.add_argument("--frequency", choices=["auto", "daily", "weekly", "monthly", "quarterly"], default="daily",
                   help="return frequency; auto picks the coarsest among the assets (for monthly data of your own)")
    p.add_argument("--mean", choices=["historical", "ewma"], default="historical")
    p.add_argument("--covariance", choices=["sample", "ledoit_wolf", "ewma"], default="sample")
    p.add_argument("--short", action="store_true", help="allow short selling (closed-form frontier if no caps)")
    p.add_argument("--max-weight", type=float, help="cap on each asset's weight")
    p.add_argument("--points", type=int, default=100)
    p.add_argument("--compare", action="store_true", help="overlay the unconstrained frontier")
    p.add_argument("--currency", default="USD", help=CURRENCY_HELP)
    _add_dsr_args(p)
    _add_dro_args(p)
    _add_output_args(p)
    _add_llm_args(p)
    p.set_defaults(func=cmd_frontier)

    p = sub.add_parser("rolling", help="maximum-DSR portfolio in rolling windows, with an interactive atlas")
    p.add_argument("assets", nargs="+", help="registry keys, aliases or provider:symbol (no LLM here)")
    p.add_argument("--window", type=float, default=2.0,
                   help="window length in years: 0.5 for six months, 1 for a year (default 2)")
    p.add_argument("--step", type=float, default=1.0, help="years between window ends, such as 0.5 (default 1)")
    p.add_argument("--years", type=float, default=25.0, help="how far back the oldest window starts (default 25)")
    p.add_argument("--end", type=date.fromisoformat, help="end of the newest window (default today)")
    p.add_argument("--rf", default="tbill",
                   help="'tbill' (each window's average short-term rate in the base currency, the 3-month T-bill for "
                        "USD; the default) or a fixed "
                        "annualised rate such as 0.04")
    p.add_argument("--fixed-rf", type=float, default=0.04,
                   help="the rate used where the short-term rate is missing (default 0.04)")
    p.add_argument("--frequency", choices=["daily", "weekly", "monthly"], default="daily")
    p.add_argument("--mean", choices=["historical", "ewma"], default="historical")
    p.add_argument("--covariance", choices=["sample", "ledoit_wolf", "ewma"], default="ledoit_wolf")
    p.add_argument("--short", action="store_true", help="allow short selling")
    p.add_argument("--max-weight", type=float, help="cap on each asset's weight")
    p.add_argument("--currency", default="USD", help=CURRENCY_HELP)
    g = p.add_argument_group("deflated Sharpe ratio")
    g.add_argument("--dsr-sr0", choices=["simulated", "assets", "effective_assets"])
    g.add_argument("--dsr-trials", type=float, metavar="N")
    g.add_argument("--dsr-variance", type=float, metavar="V")
    g.add_argument("--dsr-simulations", type=int, metavar="B", help="no-skill resamples per window (200)")
    g.add_argument("--dsr-confidence", type=float, metavar="C", help="confidence level, default 0.95")
    g.add_argument("--dsr-search", choices=["all", "frontier"])
    p.add_argument("--out", help="output folder (default ./runs)")
    p.add_argument("--refresh", action="store_true", help="ignore the price cache")
    p.add_argument("--no-html", action="store_true", help="skip the interactive HTML page")
    p.add_argument("--json", action="store_true", help="print the JSON result instead of a summary")
    p.set_defaults(func=cmd_rolling)

    p = sub.add_parser("methods", help="fourteen methods beside the frontier, each against a benchmark of its own",
                       description="Run one method, or all of them, on daily prices: regimes (jump-model regimes), "
                                   "taxloss (tax-loss harvesting), costs (a turnover-penalised rebalance), dfl "
                                   "(decision-focused forecasts), diversity (diversity weighting), signatures "
                                   "(signature portfolios), entropy (entropy pooling with CVaR), conformal (conformal "
                                   "robust optimisation), shrinkage (nonlinear covariance shrinkage), hrp (hierarchical "
                                   "risk parity and Schur), causal (causal graph covariance), goals (goals-based "
                                   "planner), reference (reference and total portfolio) or audit (overfitting audit of "
                                   "all the backtests).")
    p.add_argument("method", choices=["regimes", "taxloss", "costs", "dfl", "diversity", "signatures", "entropy",
                                      "conformal", "shrinkage", "hrp", "causal", "goals", "reference", "audit", "all"])
    p.add_argument("assets", nargs="+", help="registry keys, aliases or provider:symbol (no LLM here)")
    p.add_argument("--years", type=float, help="history to use (default: each method's own, 10 to 20 years)")
    p.add_argument("--end", type=date.fromisoformat, help="last date (default today)")
    p.add_argument("--rf", default="tbill",
                   help="cash: 'tbill' (the short-term rate of the base currency day by day, the 3-month T-bill for "
                        "USD; the default) or a fixed "
                        "annualised rate such as 0.04")
    p.add_argument("--fixed-rf", type=float, default=0.04,
                   help="the rate used where the short-term rate is missing (default 0.04)")
    p.add_argument("--cost-bp", type=float, help="one-way trading cost in basis points (default 10)")
    p.add_argument("--weights", metavar="A=W,B=W", help="base portfolio for regimes, taxloss, diversity, signatures and reference "
                                                       "(default equal weight); keys as the registry names them")
    p.add_argument("--set", action="append", metavar="[METHOD.]NAME=VALUE",
                   help="a method setting, repeatable: --set penalty=25, --set diversity.p=-0.5, "
                        "--set dfl.lookbacks=252,63, --set entropy.views=SPY:0.08,AGG:0.04, --set goals.goal=500000")
    p.add_argument("--max-weight", type=float, help="cap on each asset's weight")
    p.add_argument("--currency", default="USD", help=CURRENCY_HELP)
    p.add_argument("--out", help="output folder (default ./runs)")
    p.add_argument("--refresh", action="store_true", help="ignore the price cache")
    p.add_argument("--json", action="store_true", help="print the JSON result instead of a summary")
    p.set_defaults(func=cmd_methods)

    p = sub.add_parser("fx", help="history of the exchange rates between USD, CNY, JPY, EUR and GBP")
    p.add_argument("base", type=str.upper, choices=["USD", "CNY", "JPY", "EUR", "GBP"],
                   help="the currency the others are priced in")
    p.add_argument("--years", type=float, default=25.0, help="history in years (default 25)")
    p.add_argument("--end", type=date.fromisoformat, help="last date (default today)")
    p.add_argument("--all", action="store_true", help="write all 20 conversions, not only those into the base")
    p.add_argument("--out", help="output folder (default ./runs)")
    p.set_defaults(func=cmd_fx)

    p = sub.add_parser("assets", help="manage the asset registry")
    asub = p.add_subparsers(dest="assets_cmd", required=True)
    a = asub.add_parser("list")
    a.add_argument("--json", action="store_true")
    a.add_argument("--user-only", action="store_true")
    a = asub.add_parser("show")
    a.add_argument("key")
    a = asub.add_parser("remove", help="remove one of your assets (and its imported data)")
    a.add_argument("key")
    a = asub.add_parser("import", help="add your own price or return series from a CSV or Excel file")
    a.add_argument("key", help="short key to use in configs, for example MYFUND")
    a.add_argument("file", help="CSV, TSV, TXT or Excel (.xlsx) file with a date column and a value column")
    a.add_argument("--name", help="display name")
    a.add_argument("--values", choices=["prices", "returns_pct", "returns"], default="prices",
                   help="prices or index levels (default), returns in percent, or returns as decimals")
    a.add_argument("--currency", help="ISO code such as USD or EUR; converted to the base currency in runs")
    a.add_argument("--class", dest="asset_class", default="other",
                   choices=["equity", "etf", "index", "fund", "bond", "commodity", "fx", "crypto", "real_estate", "other"])
    a.add_argument("--category", choices=list(CATEGORY_CHOICES), help="what it is exposed to (default: from --class)")
    a.add_argument("--date-column", help="name of the date column (detected when omitted)")
    a.add_argument("--value-column", help="name of the value column (detected when omitted)")
    order = a.add_mutually_exclusive_group()
    order.add_argument("--day-first", action="store_true", help="dates such as 03/04/2024 mean 3 April")
    order.add_argument("--month-first", action="store_true", help="dates such as 03/04/2024 mean 4 March")
    a.add_argument("--sheet", help="Excel sheet name or index (default: the first sheet)")
    a.add_argument("--alias", action="append", help="another name that should find this asset")
    a.add_argument("--overwrite", action="store_true", help="replace an existing asset with this key")
    a = asub.add_parser("template", help="print a CSV template for your own data")
    a.add_argument("--values", choices=["prices", "returns_pct", "returns"], default="prices")
    a = asub.add_parser("export", help="export your assets (and imported data) as one JSON bundle")
    a.add_argument("keys", nargs="*", help="keys to export (default: all of your assets)")
    a.add_argument("--out", help="file to write (default: print to the terminal)")
    a = asub.add_parser("import-bundle", help="add the assets from an exported bundle")
    a.add_argument("file")
    a.add_argument("--overwrite", action="store_true")
    a = asub.add_parser("add", help="identify a new asset with the LLM and add it")
    a.add_argument("query", help="free text: a name, ticker or description")
    a.add_argument("--key", help="preferred asset key")
    a.add_argument("--overwrite", action="store_true")
    _add_llm_args(a)
    a = asub.add_parser("add-manual", help="add an asset with a known provider and symbol")
    a.add_argument("key")
    a.add_argument("--provider", required=True, choices=["yahoo", "coingecko", "binance", "csv"])
    a.add_argument("--symbol", required=True)
    a.add_argument("--name")
    a.add_argument("--currency")
    a.add_argument("--class", dest="asset_class", default="other",
                   choices=["equity", "etf", "index", "fund", "bond", "commodity", "fx", "crypto", "real_estate", "other"])
    a.add_argument("--category", choices=list(CATEGORY_CHOICES), help="what it is exposed to (default: from --class)")
    a.add_argument("--alias", action="append")
    a.add_argument("--overwrite", action="store_true")
    a.add_argument("--no-check", action="store_true", help="do not fetch prices to check the symbol")
    p.set_defaults(func=cmd_assets)

    p = sub.add_parser("fetch", help="fetch prices for one asset and print a summary")
    p.add_argument("ref", help="registry key or provider:symbol")
    p.add_argument("--start", type=date.fromisoformat)
    p.add_argument("--end", type=date.fromisoformat)
    p.add_argument("--refresh", action="store_true")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("serve", help="start the REST API (FastAPI)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("web", help="start the web app (Streamlit)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8501)
    p.set_defaults(func=cmd_web)

    p = sub.add_parser("example", help="print an example configuration")
    p.set_defaults(func=cmd_example)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except EfrontierError as exc:
        _err(f"error: {exc}")
        return 1
    except KeyboardInterrupt:
        _err("interrupted")
        return 130


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
