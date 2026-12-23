"""Run outputs: a JSON report, CSV tables, PNG charts and an interactive HTML page.

Every file name carries the tool version (for example ``frontier_v0.2.png``) so outputs from
different versions never overwrite each other; each run gets its own timestamped folder.

Files in a run folder (``*`` is the version tag):

* ``report_*.json``: everything below in one machine-readable file, with the run configuration;
* ``frontier_points_*.csv``: every frontier portfolio (return, volatility, Sharpe, weights and
  risk contributions), efficient and inefficient branches; with price history, the efficient
  points also carry their realised Sharpe ratio, skewness, kurtosis, PSR(0) and deflated Sharpe
  ratio;
* ``asset_inputs_*.csv``: per-asset inputs and statistics (source, currency, history window,
  Sharpe ratio, realised figures, skewness, kurtosis);
* ``portfolios_*.csv``: the key portfolios (GMV, maximum Sharpe, maximum deflated Sharpe ratio,
  Wasserstein DRO, highest return, reference and your own) with risk, tail and in-sample history
  metrics, the deflated Sharpe ratio, worst-case figures over the Wasserstein ball, weights and
  risk contributions;
* ``correlation_*.csv``: the correlation matrix;
* ``growth_*.csv``: growth of 1 of the key portfolios (only with price history);
* ``dro_path_*.csv``: the Wasserstein DRO portfolio at every radius of the grid, with its costs and
  the out-of-sample cost of each cross-validation fold; ``robust_frontier_*.csv``: the robust
  mean-variance frontier (only with price history);
* ``frontier_*.png``, ``weights_*.png``, ``risk_*.png``, ``correlation_*.png``, and with price
  history ``history_*.png``, ``dsr_*.png`` (the deflated Sharpe ratio along the frontier),
  ``dro_*.png`` (minimax weights against the radius, and the cross-validation) and
  ``robust_frontier_*.png``: static charts;
* ``frontier_*.html``: the interactive report with all charts and tables.
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from . import __version__, glossary
from .analytics import risk_contributions
from .i18n import day, in_english, msg
from .plotting import (
    chart_data,
    correlation_png,
    dro_png,
    dsr_png,
    frontier_png,
    history_frames,
    history_png,
    html_report,
    risk_png,
    robust_png,
    weights_png,
)

if TYPE_CHECKING:
    from .pipeline import RunResult

VERSION_TAG = f"v{__version__}"


def _clean(obj):
    """Make a structure JSON-safe: numpy types to Python, NaN and infinity to None."""
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return _clean(obj.tolist())
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return v if math.isfinite(v) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, Path):
        return str(obj)
    return obj


@in_english
def build_report(result: RunResult) -> dict:
    inputs, f = result.inputs, result.frontier
    assets = list(inputs.assets)
    report: dict = {
        "tool": {"name": "efrontier", "version": __version__},
        "created_at": result.created_at,
        "run": {
            "name": result.config.name,
            "mode": "moments" if result.config.moments is not None else "prices",
            "config": result.config.model_dump(mode="json"),
        },
        "assets": [a.to_dict() for a in result.assets] or [{"key": a} for a in assets],
        "inputs": {
            "expected_returns": dict(zip(assets, inputs.mu.tolist())),
            "volatilities": dict(zip(assets, inputs.vol.tolist())),
            "correlation": {"assets": assets, "matrix": inputs.corr.tolist()},
            "covariance": {"assets": assets, "matrix": inputs.cov.tolist()},
        },
        "frontier": {
            **f.summary(),
            "efficient": [p.to_dict(assets) for p in f.efficient],
            "inefficient": [p.to_dict(assets) for p in f.inefficient],
        },
        "unconstrained": None if result.unconstrained is None else result.unconstrained.summary(),
        "reference_portfolios": {
            k: {**r.portfolio.to_dict(assets), "within_constraints": r.within_constraints}
            for k, r in result.references.items()
        },
        "custom_portfolios": {name: p.to_dict(assets) for name, p in result.customs.items()},
        "deflated_sharpe": (result.dsr.to_dict(assets) if result.dsr is not None
                            else {"available": False, "reason": result.dsr_note}),
        "wasserstein_dro": (result.dro.to_dict(assets) if result.dro is not None
                            else {"available": False, "reason": result.dro_note}),
        "portfolio_analytics": [_analytics_dict(a) for a in result.analytics()],
        "asset_statistics": _stats_dict(result.asset_stats()),
        "data_notes": result.data_notes,
        "warnings": result.warnings,
    }
    if result.estimation is not None:
        report["estimation"] = result.estimation.diagnostics
    return _clean(report)


def _analytics_dict(a) -> dict:
    return {
        "label": a.label,
        "expected_return": a.expected_return,
        "volatility": a.volatility,
        "sharpe": a.sharpe,
        "var_95_1y": a.var_95,
        "es_95_1y": a.es_95,
        "diversification_ratio": a.diversification_ratio,
        "effective_n": a.effective_n,
        "within_constraints": a.within_constraints,
        "weights": a.weights,
        "risk_contributions": a.risk_contributions,
        "in_sample_history": a.history,
        "deflated_sharpe": a.dsr,
        "worst_case": a.dro,
    }


def _stats_dict(stats: pd.DataFrame) -> dict:
    return {str(k): {c: v for c, v in row.items()} for k, row in stats.to_dict(orient="index").items()}


def _asset_rows(result: RunResult) -> dict:
    out = {}
    cov = result.estimation.diagnostics.get("coverage", {}) if result.estimation else {}
    base = result.config.data.base_currency
    for a in result.assets:
        c = cov.get(a.spec.key, {})
        hist = msg("{start} to {end}", start=day(c["first_date"]), end=day(c["last_date"])) if c else ""
        currency = a.spec.currency or ""
        if base and currency and currency.upper() != base.upper():
            currency = msg("{currency} (converted to {base})", currency=currency, base=base)
        source = a.spec.source_ref
        if a.spec.provider == "csv":  # a file path can be long; the file name is enough in tables
            source = f"csv:{Path(a.spec.symbol.split('#')[0]).name}"
        out[a.spec.key] = {"name": a.spec.name, "source": source, "currency": currency, "history": hist}
    return out


PNG_CHARTS = {
    "frontier": frontier_png,
    "weights": weights_png,
    "risk": risk_png,
    "correlation": correlation_png,
    "history": history_png,
    "dsr": dsr_png,
    "dro": dro_png,
    "robust_frontier": robust_png,
}


def html_page(result: RunResult, plotlyjs: str | None = None, selected=None) -> str:
    """The interactive HTML report of a run, as a string."""
    return html_report(
        chart_data(result, selected), extra_rows=_asset_rows(result), warnings=result.warnings,
        notes=result.data_notes, plotlyjs=plotlyjs or result.config.plot.plotlyjs,
        analytics=result.analytics(), asset_stats=result.asset_stats(),
        explain=glossary.script(glossary.asset_entry(a.spec) for a in result.assets if a.spec.key not in glossary.glossary()),
    )


def png_bytes(result: RunResult, chart: str = "frontier", dark: bool = False) -> bytes | None:
    """One static chart as PNG bytes; ``None`` for a chart the run has no data for (history, DSR, DRO)."""
    import io

    if chart not in PNG_CHARTS:
        raise ValueError(f"chart must be one of {', '.join(PNG_CHARTS)}")
    buf = io.BytesIO()
    made = PNG_CHARTS[chart](chart_data(result), buf, dark=dark)
    if made is False:
        return None
    return buf.getvalue()


def write_outputs(result: RunResult, target: str | Path, timestamped: bool = True) -> dict[str, Path]:
    target = Path(target)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = target / (f"{result.config.name}_{stamp}" if timestamped else result.config.name)
    suffix = 1
    while timestamped and run_dir.exists():
        suffix += 1
        run_dir = target / f"{result.config.name}_{stamp}-{suffix}"
    run_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    keys = {"frontier_points": "frontier_csv", "asset_inputs": "inputs_csv", "portfolios": "portfolios_csv",
            "correlation": "correlation_csv", "growth": "growth_csv", "dro_path": "dro_path_csv",
            "robust_frontier": "robust_frontier_csv"}
    for fname, content in csv_tables(result).items():
        key = keys[fname.rsplit(f"_{VERSION_TAG}", 1)[0]]
        paths[key] = run_dir / fname
        paths[key].write_bytes(content)
    paths["report_json"] = run_dir / f"report_{VERSION_TAG}.json"
    paths["report_json"].write_text(json.dumps(build_report(result), indent=2, ensure_ascii=False), encoding="utf-8")
    if result.config.plot.png:
        data = chart_data(result)
        for name, func in PNG_CHARTS.items():
            path = run_dir / f"{name}_{VERSION_TAG}.png"
            if func(data, path) is not False:
                paths[f"{name}_png"] = path
    if result.config.plot.html:
        paths["report_html"] = run_dir / f"frontier_{VERSION_TAG}.html"
        paths["report_html"].write_text(html_page(result), encoding="utf-8")
    return paths


@in_english
def csv_tables(result: RunResult) -> dict[str, bytes]:
    """The CSV tables of a run as bytes, keyed by file name (for downloads without writing files)."""
    assets = list(result.inputs.assets)
    out: dict[str, bytes] = {}
    frames = []
    for branch in ("efficient", "inefficient"):
        frame = result.frontier.to_frame(branch).assign(branch=branch)
        pts = result.frontier.efficient if branch == "efficient" else result.frontier.inefficient
        if pts:
            rc = np.array([risk_contributions(p.weights, result.inputs.cov) for p in pts])
            frame = pd.concat([frame, pd.DataFrame(rc, columns=[f"rc_{a}" for a in assets])], axis=1)
            if branch == "efficient" and result.dsr is not None:
                scores = pd.DataFrame([{"realised_sharpe": s.sharpe_annual, "skewness": s.skewness, "kurtosis": s.kurtosis,
                                        "psr_0": s.psr0, "dsr": s.dsr} for s in result.dsr.frontier])
                frame = pd.concat([frame, scores], axis=1)
        frames.append(frame)
    out[f"frontier_points_{VERSION_TAG}.csv"] = pd.concat(frames, ignore_index=True).to_csv(index=False, float_format="%.10g").encode()
    rows = _asset_rows(result)
    table = result.inputs.to_frame()
    for col in ("name", "source", "currency", "history"):
        table[col] = [rows.get(a, {}).get(col, "") for a in assets]
    table = table.join(result.asset_stats().drop(columns=["expected_return", "volatility"], errors="ignore"))
    out[f"asset_inputs_{VERSION_TAG}.csv"] = table.to_csv(float_format="%.10g").encode()
    out[f"portfolios_{VERSION_TAG}.csv"] = pd.DataFrame([a.row() for a in result.analytics()]).to_csv(
        index=False, float_format="%.10g").encode()
    out[f"correlation_{VERSION_TAG}.csv"] = pd.DataFrame(result.inputs.corr, index=assets, columns=assets).to_csv(
        float_format="%.6f").encode()
    hist = history_frames(chart_data(result))
    if hist is not None:
        out[f"growth_{VERSION_TAG}.csv"] = hist[0].to_csv(float_format="%.10g", index_label="date").encode()
    d = result.dro
    if d is not None:
        rows = []
        for j, pp in enumerate(d.path):
            row = {"radius": pp.radius, "radius_in_volatilities": pp.radius / d.scale, "cost_period": pp.cost,
                   "worst_case_cost_period": pp.worst_cost}
            if d.cv is not None:
                row["oos_cost_mean"] = float(d.cv.costs[:, j].mean())
                row.update({f"oos_cost_fold{i + 1}": float(c) for i, c in enumerate(d.cv.costs[:, j])})
            row.update({f"w_{a}": float(v) for a, v in zip(assets, pp.weights)})
            rows.append(row)
        out[f"dro_path_{VERSION_TAG}.csv"] = pd.DataFrame(rows).to_csv(index=False, float_format="%.10g").encode()
        if d.robust:
            robust = pd.DataFrame([{"worst_case_return": q.worst_return, "worst_case_volatility": q.worst_volatility,
                                    "expected_return": q.portfolio.expected_return, "volatility": q.portfolio.volatility,
                                    "sharpe": q.portfolio.sharpe, **{f"w_{a}": float(v) for a, v in zip(assets, q.portfolio.weights)}}
                                   for q in d.robust])
            out[f"robust_frontier_{VERSION_TAG}.csv"] = robust.to_csv(index=False, float_format="%.10g").encode()
    return out
