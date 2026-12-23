"""Charts: static PNGs (matplotlib) and an interactive HTML report (Plotly).

Views of a run:

* the frontier in (volatility, expected return) space, with the assets, the GMV and tangency
  portfolios, the portfolio with the highest deflated Sharpe ratio (a ring in the tangency's
  colour), reference allocations (equal weight, inverse volatility, risk parity, maximum
  diversification), your own portfolios, the capital market line and a cloud of random feasible
  portfolios (optionally coloured by Sharpe ratio);
* the deflated Sharpe ratio and PSR(0) of each frontier portfolio, against the confidence level;
* the Wasserstein DRO (minimax) portfolio: the robust mean-variance frontier in worst-case terms
  beside the efficient frontier, the minimax weights as the radius of the ball grows, and the
  cross-validation that chose the radius;
* the weights and the risk contributions along the efficient branch;
* the correlation matrix as a heatmap (diverging blue to red through grey);
* growth of 1 and drawdowns of the key portfolios over the estimation window (in-sample);
* the composition (weights and risk contributions) of any single portfolio.

Colours follow a validated categorical palette (worst adjacent colour-blind separation
Delta E 11.8 in light mode). Each portfolio keeps its colour in every chart, and everything is
also labelled directly or in a legend, so identity never depends on colour alone.
"""

from __future__ import annotations

import html
import json
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Sequence

import numpy as np
import pandas as pd

from . import __version__
from .analytics import drawdowns, growth, portfolio_returns, risk_contributions
from .dsr import probability
from .i18n import N_, Number, Text, day, dotted, language, listing, msg, number, sentences, shown, tr
from .model import FrontierResult, MarketInputs, Portfolio
from .typography import chart_config, font, in_png, page_css, set_chart, set_png, wrapped, wrapped_parts

if TYPE_CHECKING:
    from .dro import DROResult
    from .dsr import DSRResult, DSRStats

# Palette (light, dark). Categorical slots in fixed order; never cycled.
SLOTS_LIGHT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SLOTS_DARK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
OTHER_LIGHT, OTHER_DARK = "#9c9c9c", "#666666"
SEQUENTIAL = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
DIVERGING_LIGHT = [[0.0, "#1757ac"], [0.25, "#84b9f3"], [0.5, "#efefef"], [0.75, "#f3a3a3"], [1.0, "#c93a3b"]]
DIVERGING_DARK = [[0.0, "#519ced"], [0.25, "#1d4f8c"], [0.5, "#383838"], [0.75, "#8c3536"], [1.0, "#f07a7a"]]
LIGHT = {
    "surface": "#ffffff", "page": "#f9f9f9", "ink": "#191919", "ink2": "#666666", "grid": "#e7e7e7",
    "axis": "#c2c2c2", "cloud": "#c2c2c2", "series1": SLOTS_LIGHT[0], "series2": SLOTS_LIGHT[1],
    "series3": SLOTS_LIGHT[2], "other": OTHER_LIGHT, "border": "rgba(11,11,11,0.10)", "corr": DIVERGING_LIGHT,
}
DARK = {
    "surface": "#191919", "page": "#0b0b0b", "ink": "#efefef", "ink2": "#9c9c9c", "grid": "#303030",
    "axis": "#474747", "cloud": "#474747", "series1": SLOTS_DARK[0], "series2": SLOTS_DARK[1],
    "series3": SLOTS_DARK[2], "other": OTHER_DARK, "border": "rgba(255,255,255,0.10)", "corr": DIVERGING_DARK,
}
MAX_SLOTS = 8

# Every kind of marked portfolio keeps one colour slot and one marker shape in all charts. The
# maximum-DSR portfolio shares the tangency's slot (it is the tangency's deflated counterpart and
# usually sits next to it) and differs by shape (a ring) and line style (dashed): a ninth hue would
# break the palette's colour-blind separation. For the same reason the Wasserstein DRO portfolio
# shares equal weight's slot (the minimax weights move towards equal weight as the radius grows) and
# differs by shape (a filled cross against an outlined square) and line style (dotted).
ROLE_SLOT = {
    "gmv": 0, "tangency": 1, "max_dsr": 1, "max_return": 2, "equal_weight": 3, "dro": 3, "inverse_volatility": 4,
    "risk_parity": 5, "max_diversification": 6, "custom": 7,
}
ROLE_SYMBOL = {  # (plotly, matplotlib)
    "gmv": ("diamond", "D"), "tangency": ("star", "*"), "max_dsr": ("circle-open", "o"), "dro": ("cross", "P"),
    "max_return": ("triangle-down", "v"), "equal_weight": ("square-open", "s"),
    "inverse_volatility": ("triangle-up-open", "^"), "risk_parity": ("hexagon-open", "h"),
    "max_diversification": ("pentagon-open", "p"), "custom": ("x", "X"), "selected": ("circle-open", "o"),
}
# Reference allocations are plotted as outlines, so markers that sit close together stay visible.
HOLLOW = {"equal_weight", "inverse_volatility", "risk_parity", "max_diversification", "selected", "max_dsr"}
# Marker sizes (plotly px, matplotlib points^2) where the default does not fit.
PLOTLY_SIZE = {"tangency": 18, "gmv": 13, "selected": 22, "max_dsr": 26, "dro": 15}
PNG_SIZE = {"tangency": 200, "gmv": 70, "selected": 160, "max_dsr": 340, "dro": 130}
# Roles whose direct label is always shown, and line styles in the history charts.
REQUIRED_LABEL = {"gmv", "tangency", "selected", "max_dsr", "dro"}
BOLD_LINE = {"gmv", "tangency", "custom", "selected", "max_dsr", "dro"}
LINE_DASH = {"max_dsr": ("dash", "--"), "dro": ("dot", ":")}  # (plotly, matplotlib)
CUSTOM_DASHES = ["solid", "dash", "dot", "dashdot", "longdash"]


@dataclass
class Marked:
    role: str
    label: str
    portfolio: Portfolio
    note: str = ""
    aliases: list[str] = field(default_factory=list)  # other portfolios with the same weights
    short_text: str | None = None  # direct label, when it differs from the label
    alias_shorts: list[str] = field(default_factory=list)  # direct labels of the aliases

    @property
    def name(self) -> str:
        """Legend name, listing coincident portfolios: 'Inverse volatility = Risk parity'."""
        names = " = ".join(shown(x) for x in (self.label, *self.aliases))
        return tr("{name} ({note})", name=names, note=self.note) if self.note else names

    def short(self) -> str:
        """Direct label on the frontier chart."""
        head = self.short_text or (msg("GMV") if self.role == "gmv" else self.label)
        if self.role == "tangency" and self.portfolio.sharpe is not None and not self.short_text:
            head = msg("Max Sharpe {sharpe}", sharpe=number(self.portfolio.sharpe, ".2f"))
        return " = ".join(shown(x) for x in (head, *self.alias_shorts))

    def colour(self, dark: bool = False) -> str:
        if self.role == "selected":
            return (DARK if dark else LIGHT)["ink"]
        return (SLOTS_DARK if dark else SLOTS_LIGHT)[ROLE_SLOT[self.role]]

    def colour_role(self) -> str:
        return "ink" if self.role == "selected" else f"slot{ROLE_SLOT[self.role]}"


@dataclass
class ChartData:
    """Everything a chart needs, independent of how the numbers were produced."""

    inputs: MarketInputs
    frontier: FrontierResult
    title: str
    subtitle: str = ""
    unconstrained: FrontierResult | None = None
    cloud: np.ndarray = field(default_factory=lambda: np.empty((0, 2)))
    names: dict[str, str] = field(default_factory=dict)  # key -> display name
    show_assets: bool = True
    show_cml: bool = True
    footnote: str = ""
    references: dict[str, tuple[str, Portfolio, bool]] = field(default_factory=dict)  # key -> (label, p, within)
    customs: dict[str, Portfolio] = field(default_factory=dict)
    selected: Portfolio | None = None
    returns: pd.DataFrame | None = None
    periods_per_year: float | None = None
    color_cloud_by_sharpe: bool = False
    show_reference: bool = True
    show_custom: bool = True
    log_growth: bool = True
    dsr: DSRResult | None = None
    dro: DROResult | None = None


#: Titles the web app gives its runs. They are kept in English in a run's configuration and shown in the language in use.
DIRECT_TITLE = msg("Efficient frontier from direct inputs")
RETURNS = {"daily": N_("{n} daily returns"), "weekly": N_("{n} weekly returns"), "monthly": N_("{n} monthly returns"),
           "quarterly": N_("{n} quarterly returns")}


def assets_title(assets: Sequence[str]) -> Text:
    if len(assets) > 6:
        return msg("Efficient frontier: {assets} and {n} more", assets=listing(assets[:6]), n=len(assets) - 6)
    return msg("Efficient frontier: {assets}", assets=listing(assets))


def _title(result) -> str:
    given = result.config.plot.title
    if not given:
        return tr("Efficient frontier: {name}", name=result.config.name)
    return next((tr(x) for x in (DIRECT_TITLE, assets_title(result.inputs.assets)) if given == x), given)


def chart_data(result, selected: Portfolio | None = None) -> ChartData:
    """Build ``ChartData`` from a pipeline ``RunResult``, with its texts in the language in use."""
    cfg = result.config
    names = {a.spec.key: shown(a.spec.name) for a in result.assets}
    est = result.estimation
    bits = []
    if est is not None:
        d = est.diagnostics
        bits.append(tr("{start} to {end}", start=day(d["window"]["start"]), end=day(d["window"]["end"])))
        bits.append(tr(RETURNS[d["frequency"]], n=d["observations"]))
        means = {"historical": msg("historical mean"), "ewma": msg("EWMA mean")}
        covs = {"sample": msg("sample covariance"), "ledoit_wolf": msg("Ledoit-Wolf covariance"),
                "ewma": msg("EWMA covariance")}
        bits.append(tr(listing([means.get(d["mean_method"], d["mean_method"]),
                                covs.get(d["covariance_method"], d["covariance_method"])])))
        if cfg.data.base_currency:
            bits.append(tr("in {currency}", currency=cfg.data.base_currency))
    else:
        bits.append(tr("direct inputs (expected returns and risk given)"))
    bits.append(tr(constraint_label(result.frontier)))
    if result.frontier.risk_free_rate is not None:
        bits.append(tr("risk-free rate {rate}", rate=number(result.frontier.risk_free_rate, ".2%")))
    refs = {k: (r.portfolio.label or k, r.portfolio, r.within_constraints) for k, r in result.references.items()}
    return ChartData(
        inputs=result.inputs,
        frontier=result.frontier,
        title=_title(result),
        subtitle=dotted(bits),
        unconstrained=result.unconstrained,
        cloud=result.random_cloud,
        names=names,
        show_assets=cfg.plot.show_assets,
        show_cml=cfg.plot.show_cml,
        footnote=f"efrontier v{__version__} · {result.created_at}",
        references=refs,
        customs=dict(result.customs),
        selected=selected,
        returns=result.returns,
        periods_per_year=result.periods_per_year,
        color_cloud_by_sharpe=cfg.plot.color_cloud_by_sharpe,
        show_reference=cfg.plot.show_reference,
        show_custom=cfg.plot.show_custom,
        log_growth=cfg.plot.log_growth,
        dsr=result.dsr,
        dro=result.dro,
    )


def constraint_label(f: FrontierResult) -> str:
    c = f.constraints
    if c.is_budget_only:
        return msg("short selling allowed, no bounds")
    parts = []
    if (c.lower >= 0).all():
        parts.append(msg("long-only"))
    elif np.isneginf(c.lower).any() or (c.lower < 0).any():
        parts.append(msg("short selling allowed"))
    caps = c.upper[np.isfinite(c.upper)]
    if caps.size and (caps < 1).any():
        parts.append(msg("max weight {weight}", weight=number(caps.min(), ".0%")) if np.allclose(caps, caps.min())
                     else msg("per-asset caps"))
    if c.groups:
        parts.append(msg("{n} group {n|limit|limits}", n=len(c.groups)))
    return listing(parts) if parts else msg("bounded weights")


def merge_coincident(marked: Sequence[Marked], tol: float = 1e-6) -> list[Marked]:
    """Fold portfolios with identical weights into one entry, so no marker hides another.

    This happens for real: under a constant-correlation covariance (for example Ledoit-Wolf
    shrinkage at full intensity), risk parity and maximum diversification both equal inverse
    volatility. The selected portfolio is never folded; it is shown as a ring around its point.
    """
    out: list[Marked] = []
    for m in marked:
        target = None
        if m.role != "selected":
            for o in out:
                if o.role != "selected" and np.max(np.abs(o.portfolio.weights - m.portfolio.weights)) <= tol:
                    target = o
                    break
        if target is None:
            out.append(Marked(m.role, m.label, m.portfolio, m.note, list(m.aliases), m.short_text,
                              list(m.alias_shorts)))
        else:
            target.aliases.append(m.label)
            target.alias_shorts.append(m.short_text or m.label)
    return out


def _max_dsr(data: ChartData) -> Text:
    return msg("Max DSR {dsr}", dsr=probability(data.dsr.stats.dsr))


def marked_portfolios(data: ChartData, include_max_return: bool = False, merge: bool = True) -> list[Marked]:
    f = data.frontier
    out = [Marked("gmv", msg("Min variance (GMV)"), f.gmv)]
    if f.tangency is not None:
        out.append(Marked("tangency", msg("Max Sharpe"), f.tangency))
    if data.dsr is not None:
        best = data.dsr.best
        out.append(Marked("max_dsr", best.label or msg("Max DSR"), best, short_text=_max_dsr(data)))
    if data.dro is not None:
        out.append(Marked("dro", data.dro.portfolio.label or msg("Wasserstein DRO"), data.dro.portfolio))
    if include_max_return and f.max_return is not None:
        out.append(Marked("max_return", msg("Highest return"), f.max_return))
    if data.show_reference:
        for key, (label, p, within) in data.references.items():
            out.append(Marked(key, label, p, "" if within else msg("outside your limits")))
    if data.show_custom:
        for name, p in data.customs.items():
            out.append(Marked("custom", name, p))
    if data.selected is not None:
        out.append(Marked("selected", data.selected.label or msg("Selected"), data.selected))
    return merge_coincident(out) if merge else out


def fold_columns(labels: Sequence[str], matrix: np.ndarray) -> tuple[list[str], np.ndarray]:
    """Keep the 7 columns with the largest absolute values and fold the rest into Other, the one label that is a Text."""
    labels = list(labels)
    if len(labels) <= MAX_SLOTS:
        return labels, matrix
    order = np.argsort(-np.abs(matrix).max(axis=0), kind="stable")
    keep = sorted(order[: MAX_SLOTS - 1].tolist())  # keep input order among the kept columns
    rest = [i for i in range(len(labels)) if i not in keep]
    return ([labels[i] for i in keep] + [msg("Other ({n})", n=len(rest))],
            np.column_stack([matrix[:, keep], matrix[:, rest].sum(axis=1)]))


# Negative shares smaller than this are shown as zero in stacked charts (hover keeps the exact value);
# anything more negative switches the chart to lines, because a stack cannot show it honestly.
STACK_TOLERANCE = 0.005


def weight_series(data: ChartData) -> tuple[list[str], np.ndarray, bool]:
    """Asset labels and weight matrix along the efficient branch, folding past 8 assets into Other.

    The flag is True when some weight is materially negative (short selling), so the chart uses lines.
    """
    w = np.array([p.weights for p in data.frontier.efficient])
    labels, folded = fold_columns(data.frontier.assets, w)
    return labels, folded, bool((w < -STACK_TOLERANCE).any())


def risk_series(data: ChartData) -> tuple[list[str], np.ndarray, bool]:
    """Risk contributions along the efficient branch (shares of variance).

    A negative contribution means the asset offsets the rest of the portfolio (a hedge); when one
    is material, the chart uses lines instead of a stack.
    """
    rc = np.array([risk_contributions(p.weights, data.inputs.cov) for p in data.frontier.efficient])
    labels, folded = fold_columns(data.frontier.assets, rc)
    return labels, folded, bool((rc < -STACK_TOLERANCE).any())


def history_frames(data: ChartData) -> tuple[pd.DataFrame, pd.DataFrame, list[Marked]] | None:
    """Growth of 1 and drawdowns of the marked portfolios over the estimation window."""
    if data.returns is None or data.returns.empty:
        return None
    marked = marked_portfolios(data, include_max_return=True)
    rets = data.returns[list(data.inputs.assets)]
    g = pd.DataFrame({m.name: growth(portfolio_returns(m.portfolio.weights, rets)) for m in marked})
    return g, g.apply(drawdowns), marked


def dsr_marks(data: ChartData) -> list[tuple[Marked, DSRStats]]:
    """Max Sharpe and Max DSR with their scores, for the DSR chart (empty without a DSR)."""
    if data.dsr is None:
        return []
    out = []
    if data.frontier.tangency is not None:
        out.append((Marked("tangency", msg("Max Sharpe"), data.frontier.tangency, short_text=msg("Max Sharpe")),
                    data.dsr.evaluate(data.frontier.tangency.weights)))
    best = data.dsr.best
    out.append((Marked("max_dsr", best.label or msg("Max DSR"), best, short_text=_max_dsr(data)), data.dsr.stats))
    return out


def dsr_subtitle(data: ChartData) -> str:
    """What the DSR chart compares against, in one line."""
    d = data.dsr
    if d is None:
        return ""
    b = d.benchmark
    parts = [tr(b.trials_text())]
    if b.trials_from != "simulated":
        parts.append("V = 1/(T-1)" if b.variance_from == "no skill" else
                     tr("V = {variance} a year (your setting)",
                        variance=number(b.variance * b.periods_per_year, ".3g")))
    return dotted([*parts, tr(b.sr0_text()), tr("{n} returns", n=number(b.observations, ",")),
                       tr("PSR(0) has no deflation")])


def _points(ps: Sequence[Portfolio]) -> tuple[np.ndarray, np.ndarray]:
    return np.array([p.volatility for p in ps]), np.array([p.expected_return for p in ps])


def _limits(data: ChartData) -> tuple[tuple[float, float], tuple[float, float]]:
    """Axis ranges set by the frontier, the assets, the cloud and the marked portfolios.

    Reference lines (capital market line, unconstrained overlay) are clipped to this box rather
    than allowed to stretch it, so the frontier keeps the space.
    """
    xs = [p.volatility for p in data.frontier.efficient + data.frontier.inefficient]
    ys = [p.expected_return for p in data.frontier.efficient + data.frontier.inefficient]
    if data.show_assets:
        xs += list(data.inputs.vol)
        ys += list(data.inputs.mu)
    if data.cloud.size:
        xs += list(data.cloud[:, 0])
        ys += list(data.cloud[:, 1])
    for m in marked_portfolios(data):
        xs.append(m.portfolio.volatility)
        ys.append(m.portfolio.expected_return)
    if data.frontier.risk_free_rate is not None and data.show_cml:
        ys.append(data.frontier.risk_free_rate)
    x_hi = max(xs) * 1.08 if xs else 1.0
    y_lo, y_hi = min(ys), max(ys)
    pad = 0.08 * (y_hi - y_lo or abs(y_hi) or 1.0)
    return (0.0, x_hi), (y_lo - pad, y_hi + pad)


def _clip_curve(ps: Sequence[Portfolio], box) -> tuple[np.ndarray, np.ndarray]:
    (_, x_hi), (y_lo, y_hi) = box
    x, y = _points(ps)
    keep = (x <= x_hi) & (y <= y_hi) & (y >= y_lo)
    return x[keep], y[keep]


def _cml_segment(f: FrontierResult, box) -> tuple[list[float], list[float]] | None:
    if f.tangency is None or f.risk_free_rate is None or f.tangency.volatility <= 0:
        return None
    (_, x_hi), (_, y_hi) = box
    slope = (f.tangency.expected_return - f.risk_free_rate) / f.tangency.volatility
    x_end = x_hi if slope <= 0 else min(x_hi, (y_hi - f.risk_free_rate) / slope)
    return [0.0, x_end], [f.risk_free_rate, f.risk_free_rate + slope * x_end]


def _cloud_sharpe(data: ChartData) -> np.ndarray:
    rf = data.frontier.risk_free_rate or 0.0
    vol = np.maximum(data.cloud[:, 0], 1e-12)
    return (data.cloud[:, 1] - rf) / vol


# --------------------------------------------------------------------------- matplotlib


def _pct(v: float, _pos=None) -> str:
    """Tick label in percent without spurious decimals: 0%, 7.5%, 25%."""
    return tr(Number(f"{round(v * 100, 6):g}%"))


def _pct_formatter():
    from matplotlib.ticker import FuncFormatter

    return FuncFormatter(_pct)


def _style_axes(ax, theme: dict) -> None:
    ax.set_facecolor(theme["surface"])
    ax.grid(True, color=theme["grid"], linewidth=0.8, linestyle="-")
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(theme["axis"])
        ax.spines[side].set_linewidth(0.8)
    ax.tick_params(colors=theme["ink2"], labelsize=9, length=0)
    ax.xaxis.label.set_color(theme["ink2"])
    ax.yaxis.label.set_color(theme["ink2"])


def _fold_near(items, to_px, radius: float) -> list[str | None]:
    """Texts for direct labels, with optional labels of points closer than ``radius`` pixels
    folded into one ("Max diversification ≈ Risk parity"); ``None`` for a folded label."""
    texts: list[str | None] = [it[2] for it in items]
    for i, a in enumerate(items):
        if a[4] or texts[i] is None:
            continue
        ax_, ay_ = to_px(a[0], a[1])
        group = [a[2]]
        for j in range(i + 1, len(items)):
            b = items[j]
            if b[4] or texts[j] is None:
                continue
            bx, by = to_px(b[0], b[1])
            if np.hypot(ax_ - bx, ay_ - by) <= radius:
                group.append(b[2])
                texts[j] = None
        texts[i] = " ≈ ".join(group)
    return texts


# Candidate label positions around a point, as (horizontal, vertical) directions.
_SIDES = {
    "right": [(1, 0), (1, 1), (1, -1), (0, 1), (0, -1), (-1, 0), (-1, 1), (-1, -1)],
    "left": [(-1, 0), (-1, 1), (-1, -1), (0, 1), (0, -1), (1, 0), (1, 1), (1, -1)],
}


def _place_labels(ax, items, theme: dict, obstacles=(), fontsize: float = 9) -> None:
    """Direct labels that stay beside their points.

    ``items`` holds (x, y, text, preferred side, required). Each label tries eight positions
    around its point and takes the first that stays inside the axes and clear of other labels and
    of the ``obstacles`` (x, y, radius in points: markers and the frontier line). Optional labels
    with no free position are left out (the legend still names them); required ones move outwards
    with a thin leader line, and only as a last resort overlap.
    """
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    fig = ax.figure
    if not isinstance(fig.canvas, FigureCanvasAgg):
        FigureCanvasAgg(fig)  # a bare Figure needs a canvas to measure text
    renderer = fig.canvas.get_renderer()
    scale = fig.dpi / 72.0
    to_px = ax.transData.transform
    frame = ax.get_window_extent(renderer)
    blocked = []
    for x, y, r in obstacles:
        px, py = to_px((x, y))
        rr = r * scale
        blocked.append((px - rr, py - rr, px + rr, py + rr))
    placed: list[tuple[float, float, float, float]] = []

    def free(box) -> bool:
        x0, y0, x1, y1 = box
        if x0 < frame.x0 + 2 or x1 > frame.x1 - 2 or y0 < frame.y0 + 2 or y1 > frame.y1 - 2:
            return False
        return all(x1 <= b[0] or b[2] <= x0 or y1 <= b[1] or b[3] <= y0 for b in (*blocked, *placed))

    for x, y, text, side, required in sorted(items, key=lambda t: (not t[4], -t[1])):
        probe = ax.annotate(text, (x, y), fontsize=fontsize)
        bb = probe.get_window_extent(renderer)
        probe.remove()
        w, h = bb.width, bb.height
        px, py = to_px((x, y))
        chosen = None
        for dist in ((7.0, 20.0, 34.0) if required else (7.0, 18.0)):
            for sx, sy in _SIDES[side]:
                d = dist * scale
                x0 = px + d if sx > 0 else (px - d - w if sx < 0 else px - w / 2)
                lift = d * (0.55 if sx else 1.0)
                y0 = py + lift if sy > 0 else (py - lift - h if sy < 0 else py - h / 2)
                box = (x0, y0, x0 + w, y0 + h)
                if free(box):
                    chosen = (box, dist)
                    break
            if chosen:
                break
        if chosen is None:
            if not required:
                continue
            d = 7.0 * scale
            x0 = px + d if side == "right" else px - d - w
            chosen = ((x0, py - h / 2, x0 + w, py + h / 2), 7.0)
        (x0, y0, x1, y1), dist = chosen
        placed.append((x0 - 2 * scale, y0 - scale, x1 + 2 * scale, y1 + scale))
        arrow = None
        if dist > 7.0:
            arrow = dict(arrowstyle="-", color=theme["ink2"], lw=0.6, shrinkA=1, shrinkB=4)
        ax.annotate(
            text, (x, y), xytext=((x0 - px) / scale, (y0 - py) / scale), textcoords="offset points",
            fontsize=fontsize, color=theme["ink"], ha="left", va="bottom", arrowprops=arrow, zorder=7,
        )


def _legend_side() -> dict:
    return {"markerfirst": False, "alignment": "right"} if language().rtl else {}


def _tidy_legend(leg, max_size: float = 140.0) -> None:
    """Opaque legend handles, with large markers (rings, stars) shrunk to a common size."""
    for h in leg.legend_handles:
        h.set_alpha(1.0)
        sizes = h.get_sizes() if hasattr(h, "get_sizes") else ()
        if len(sizes) and float(sizes[0]) > max_size:
            h.set_sizes([max_size])


def _legend_below(ax, theme: dict, y: float, ncol: int) -> None:
    """The legend under a chart. In a language written from right to left its first column is the one at the right."""
    from matplotlib.lines import Line2D

    handles, names = ax.get_legend_handles_labels()
    side = "left"
    if language().rtl:
        side, columns = "right", min(ncol, len(names))
        rows = -(-len(names) // columns)
        handles += [Line2D([], [], linestyle="none")] * (rows * columns - len(names))
        names += [" "] * (len(handles) - len(names))
        order = [i for c in reversed(range(columns)) for i in range(c * rows, (c + 1) * rows)]
        handles, names = [handles[i] for i in order], [names[i] for i in order]
    _tidy_legend(ax.legend(handles, names, loc=f"upper {side}", bbox_to_anchor=(0.0 if side == "left" else 1.0, y), ncol=ncol,
                           frameon=False, **_legend_side(), fontsize=8.5, labelcolor=theme["ink2"], columnspacing=1.6,
                           handlelength=2.4))


def _save(fig, path, surface: str) -> None:
    set_png(fig)
    fig.savefig(path, facecolor=surface, format="png")


def _figure_titles(fig, data: ChartData, theme: dict, title: str | None = None, subtitle: str | None = None, top: float = 0.965) -> None:
    fig.text(0.08, top, title or data.title, fontsize=14, color=theme["ink"], ha="left", va="top", fontweight="bold")
    sub = data.subtitle if subtitle is None else subtitle
    if sub:
        fig.text(0.08, top - 0.04, wrapped_parts(sub, 125), fontsize=9, color=theme["ink2"], ha="left", va="top", linespacing=1.4)
    if data.footnote:
        fig.text(0.96, 0.012, data.footnote, fontsize=7.5, color=theme["ink2"], ha="right", va="bottom")


@in_png
def frontier_png(data: ChartData, path, dark: bool = False, dpi: int = 160) -> None:
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.figure import Figure

    t = DARK if dark else LIGHT
    fig = Figure(figsize=(10, 7.2), dpi=dpi, facecolor=t["surface"])
    ax = fig.add_axes((0.08, 0.235, 0.84 if data.color_cloud_by_sharpe else 0.88, 0.62))
    _style_axes(ax, t)
    f = data.frontier
    box = _limits(data)
    if data.cloud.size:
        if data.color_cloud_by_sharpe:
            cmap = LinearSegmentedColormap.from_list("seq", SEQUENTIAL)
            sc = ax.scatter(data.cloud[:, 0], data.cloud[:, 1], s=6, c=_cloud_sharpe(data), cmap=cmap, alpha=0.8,
                            linewidths=0, label=tr("Random feasible portfolios"), zorder=1)
            cb = fig.colorbar(sc, ax=ax, pad=0.01, fraction=0.03)
            cb.set_label(tr("Sharpe ratio"), color=t["ink2"], fontsize=9)
            cb.ax.tick_params(colors=t["ink2"], labelsize=8, length=0)
            cb.outline.set_visible(False)
        else:
            ax.scatter(data.cloud[:, 0], data.cloud[:, 1], s=5, color=t["cloud"], alpha=0.55, linewidths=0,
                       label=tr("Random feasible portfolios"), zorder=1)
    if f.inefficient:
        x, y = _points([f.gmv, *f.inefficient])
        ax.plot(x, y, color=t["series1"], linewidth=1.5, linestyle=(0, (1, 2.5)), alpha=0.7,
                label=tr("Inefficient branch"), zorder=2)
    if data.unconstrained is not None:
        x, y = _clip_curve(data.unconstrained.efficient, box)
        ax.plot(x, y, color=t["series3"], linewidth=1.5, linestyle=(0, (5, 3)),
                label=tr("Unconstrained frontier (shorts allowed)"), zorder=2)
    x, y = _points(f.efficient)
    ax.plot(x, y, color=t["surface"], linewidth=5.0, solid_capstyle="round", solid_joinstyle="round", zorder=3)
    ax.plot(x, y, color=t["series1"], linewidth=2.2, solid_capstyle="round", solid_joinstyle="round",
            label=tr("Efficient frontier"), zorder=3)
    cml = _cml_segment(f, box) if data.show_cml else None
    if cml is not None:
        ax.plot(*cml, color=t["ink2"], linewidth=1.0, label=tr("Capital market line"), zorder=2)
    labels: list[tuple[float, float, str, str, bool]] = []
    obstacles = [(p.volatility, p.expected_return, 1.6) for p in f.efficient]
    if data.show_assets:
        ax.scatter(data.inputs.vol, data.inputs.mu, s=42, color=t["ink"], edgecolors=t["surface"], linewidths=1.6,
                   label=tr("Individual assets"), zorder=5)
        labels += [(v, m, a, "right", True) for a, v, m in zip(data.inputs.assets, data.inputs.vol, data.inputs.mu)]
        obstacles += [(v, m, 4.5) for v, m in zip(data.inputs.vol, data.inputs.mu)]
    for m in marked_portfolios(data):
        p = m.portfolio
        size = PNG_SIZE.get(m.role, 80)
        if m.role in HOLLOW:
            kwargs = {"facecolors": "none", "edgecolors": m.colour(dark), "linewidths": 2.0}
        else:
            kwargs = {"color": m.colour(dark), "edgecolors": t["surface"], "linewidths": 1.4}
        ax.scatter([p.volatility], [p.expected_return], s=size, marker=ROLE_SYMBOL[m.role][1], zorder=6,
                   label=m.name, **kwargs)
        required = m.role in REQUIRED_LABEL
        labels.append((p.volatility, p.expected_return, m.short(), "left" if m.role in ("gmv", "tangency") else "right", required))
        obstacles.append((p.volatility, p.expected_return, np.sqrt(size) / 2 + 1))
    (x0, x1), (y0, y1) = box
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.xaxis.set_major_formatter(_pct_formatter())
    ax.yaxis.set_major_formatter(_pct_formatter())
    ax.set_xlabel(tr("Volatility (annualised standard deviation)"), fontsize=10)
    ax.set_ylabel(tr("Expected return (annualised)"), fontsize=10)
    folded = _fold_near(labels, lambda a, b: ax.transData.transform((a, b)), 10 * dpi / 72)
    labels = [(*it[:2], txt, *it[3:]) for it, txt in zip(labels, folded) if txt is not None]
    _place_labels(ax, labels, t, obstacles)
    _legend_below(ax, t, -0.1, ncol=3)
    _figure_titles(fig, data, t)
    _save(fig, path, t["surface"])


def _stack_png(path, data: ChartData, labels, matrix, has_neg: bool, title: str, subtitle: str, ylabel: str, dark: bool, dpi: int) -> None:
    from matplotlib.figure import Figure

    t = DARK if dark else LIGHT
    slots = SLOTS_DARK if dark else SLOTS_LIGHT
    x = np.array([p.volatility for p in data.frontier.efficient])
    fig = Figure(figsize=(10, 4.8), dpi=dpi, facecolor=t["surface"])
    ax = fig.add_axes((0.08, 0.13, 0.72, 0.70))
    _style_axes(ax, t)
    colours = [slots[i] if not isinstance(lab, Text) else t["other"] for i, lab in enumerate(labels)]
    labels = [shown(lab) for lab in labels]
    if len(x) < 2:
        ax.text(0.5, 0.5, tr("The frontier is a single portfolio"), transform=ax.transAxes, ha="center", color=t["ink2"])
    elif has_neg:
        for j, lab in enumerate(labels):
            ax.plot(x, matrix[:, j], color=colours[j], linewidth=2, label=lab)
        ax.axhline(0, color=t["axis"], linewidth=0.8)
    else:
        ax.stackplot(x, np.clip(matrix, 0.0, None).T, colors=colours, labels=labels, edgecolor=t["surface"],
                     linewidth=1.2, alpha=0.92)
        ax.set_ylim(0, 1)
    f = data.frontier
    marks = [(f.gmv.volatility, tr("GMV"))]
    if f.tangency is not None and len(x) >= 2 and x.min() - 1e-12 <= f.tangency.volatility <= x.max() + 1e-12:
        marks.append((f.tangency.volatility, tr("Max Sharpe")))
    for vx, lab in marks:
        ax.axvline(vx, color=t["ink"], linewidth=0.9, alpha=0.7)
        ax.annotate(lab, (vx, 1.0), xycoords=("data", "axes fraction"), xytext=(3, -12), textcoords="offset points",
                    fontsize=8.5, color=t["ink"])
    if len(x) >= 2:
        ax.set_xlim(x.min(), x.max())
    ax.xaxis.set_major_formatter(_pct_formatter())
    ax.yaxis.set_major_formatter(_pct_formatter())
    ax.set_xlabel(tr("Volatility of the frontier portfolio"), fontsize=10)
    ax.set_ylabel(ylabel, fontsize=10)
    handles, leg_labels = ax.get_legend_handles_labels()
    if not has_neg:
        handles, leg_labels = handles[::-1], leg_labels[::-1]
    ax.legend(handles, leg_labels, loc="upper left", bbox_to_anchor=(1.02, 1.0), frameon=False, **_legend_side(), fontsize=9,
              labelcolor=t["ink2"])
    fig.text(0.08, 0.95, title, fontsize=13, color=t["ink"], ha="left", va="top", fontweight="bold")
    fig.text(0.08, 0.895, subtitle, fontsize=9, color=t["ink2"], ha="left", va="top")
    _save(fig, path, t["surface"])


@in_png
def weights_png(data: ChartData, path, dark: bool = False, dpi: int = 160) -> None:
    labels, w, has_short = weight_series(data)
    _stack_png(path, data, labels, w, has_short, tr("Allocation along the efficient frontier"),
               tr("Weights of each frontier portfolio, from the GMV (left) to the highest-return end (right)"), tr("Weight"), dark, dpi)


@in_png
def risk_png(data: ChartData, path, dark: bool = False, dpi: int = 160) -> None:
    labels, rc, has_neg = risk_series(data)
    _stack_png(path, data, labels, rc, has_neg, tr("Risk contributions along the efficient frontier"),
               tr("Share of each frontier portfolio's variance that comes from each asset"), tr("Share of variance"), dark, dpi)


@in_png
def correlation_png(data: ChartData, path, dark: bool = False, dpi: int = 160) -> None:
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.figure import Figure

    t = DARK if dark else LIGHT
    assets = list(data.inputs.assets)
    n = len(assets)
    corr = data.inputs.corr
    size = min(max(4.5, 0.55 * n + 2.5), 14)
    fig = Figure(figsize=(size + 1.2, size), dpi=dpi, facecolor=t["surface"])
    ax = fig.add_axes((0.16, 0.14, 0.66, 0.72))
    scale = DIVERGING_DARK if dark else DIVERGING_LIGHT
    cmap = LinearSegmentedColormap.from_list("div", [(p, c) for p, c in scale])
    im = ax.imshow(corr, cmap=cmap, vmin=-1, vmax=1)
    ax.set_xticks(range(n), assets, rotation=45, ha="right", fontsize=9, color=t["ink2"])
    ax.set_yticks(range(n), assets, fontsize=9, color=t["ink2"])
    ax.tick_params(length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    if n <= 20:
        for i in range(n):
            for j in range(n):
                v = corr[i, j]
                ink = "#ffffff" if abs(v) > 0.6 else t["ink"]
                ax.text(j, i, tr(number(round(v, 2) or 0.0, ".2f")), ha="center", va="center", fontsize=8 if n > 10 else 9, color=ink)
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.03)
    cb.ax.tick_params(colors=t["ink2"], labelsize=8, length=0)
    cb.outline.set_visible(False)
    fig.text(0.04, 0.97, tr("Correlation matrix"), fontsize=13, color=t["ink"], ha="left", va="top", fontweight="bold")
    fig.text(0.04, 0.925, tr("Correlation of returns over the estimation window (red: move together, blue: offset)"),
             fontsize=8.5, color=t["ink2"], ha="left", va="top")
    _save(fig, path, t["surface"])


def _growth_title(data: ChartData) -> str:
    return tr("Growth of 1 (log scale)") if data.log_growth else tr("Growth of 1")


@in_png
def history_png(data: ChartData, path, dark: bool = False, dpi: int = 160) -> bool:
    """Growth of 1 (top) and drawdowns (bottom) of the key portfolios. Returns False without history."""
    from matplotlib.figure import Figure

    frames = history_frames(data)
    if frames is None:
        return False
    g, dd, marked = frames
    t = DARK if dark else LIGHT
    fig = Figure(figsize=(10, 7.4), dpi=dpi, facecolor=t["surface"])
    ax1 = fig.add_axes((0.08, 0.42, 0.68, 0.44))
    ax2 = fig.add_axes((0.08, 0.1, 0.68, 0.24), sharex=ax1)
    for ax in (ax1, ax2):
        _style_axes(ax, t)
    custom_i = 0
    for m in marked:
        style = "-"
        if m.role == "custom":
            style = ["-", "--", ":", "-."][custom_i % 4]
            custom_i += 1
        if m.role in LINE_DASH:
            style = LINE_DASH[m.role][1]
        lw = 2.2 if m.role in BOLD_LINE else 1.5
        ax1.plot(g.index, g[m.name], color=m.colour(dark), linewidth=lw, linestyle=style, label=m.name)
        ax2.plot(dd.index, dd[m.name], color=m.colour(dark), linewidth=1.3, linestyle=style)
    if data.log_growth:
        from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

        ax1.set_yscale("log")
        ax1.yaxis.set_major_locator(FixedLocator(log_ticks(float(g.min().min()), float(g.max().max()))))
        ax1.yaxis.set_minor_locator(NullLocator())
        ax1.yaxis.set_major_formatter(FuncFormatter(lambda v, _p: tr(number(v, "g"))))
    ax1.set_ylabel(_growth_title(data), fontsize=10)
    ax2.set_ylabel(tr("Drawdown"), fontsize=10)
    ax2.yaxis.set_major_formatter(_pct_formatter())
    ax1.tick_params(labelbottom=False)
    handles, names = ax1.get_legend_handles_labels()
    ax1.legend(handles, [wrapped(n, 26) for n in names], loc="upper left", bbox_to_anchor=(1.02, 1.0),
               frameon=False, **_legend_side(), fontsize=9, labelcolor=t["ink2"], labelspacing=0.7)
    fig.text(0.08, 0.965, tr("Key portfolios over the estimation window"), fontsize=13, color=t["ink"], ha="left", va="top",
             fontweight="bold")
    fig.text(0.08, 0.925, tr("Fixed weights rebalanced every period. In-sample: the weights were chosen with this "
                             "data, so the paths flatter them."), fontsize=8.5, color=t["ink2"], ha="left", va="top")
    _save(fig, path, t["surface"])
    return True


@in_png
def dsr_png(data: ChartData, path, dark: bool = False, dpi: int = 160) -> bool:
    """Deflated Sharpe ratio and PSR(0) along the efficient frontier. Returns False without a DSR."""
    from matplotlib.figure import Figure

    d = data.dsr
    if d is None or not data.frontier.efficient:
        return False
    t = DARK if dark else LIGHT
    fig = Figure(figsize=(10, 5.6), dpi=dpi, facecolor=t["surface"])
    ax = fig.add_axes((0.08, 0.2, 0.8, 0.58))
    _style_axes(ax, t)
    x = np.array([p.volatility for p in data.frontier.efficient])
    conf = d.benchmark.confidence
    marks = dsr_marks(data)
    xs = np.concatenate([x, [m.portfolio.volatility for m, _ in marks]])
    x0, x1 = float(xs.min()), float(xs.max())
    pad = (x1 - x0) * 0.04 or 0.01
    ax.plot([x0 - pad, x1 + pad], [conf, conf], color=t["ink2"], linewidth=1.0, linestyle=(0, (1, 2)), zorder=1,
            label=tr("{confidence} confidence", confidence=number(conf, ".0%")))
    ax.plot(x, [s.psr0 for s in d.frontier], color=t["other"], linewidth=1.6, linestyle=(0, (5, 3)), zorder=2,
            label=tr("PSR(0), no deflation"))
    ax.plot(x, [s.dsr for s in d.frontier], color=t["series1"], linewidth=2.2, zorder=3, label=tr("Deflated Sharpe "
                                                                                                  "ratio"))
    items, obstacles = [], [(xv, yv, 1.6) for xv, yv in zip(x, [s.dsr for s in d.frontier])]
    for m, st_ in marks:
        size = PNG_SIZE.get(m.role, 80)
        if m.role in HOLLOW:
            kw = {"facecolors": "none", "edgecolors": m.colour(dark), "linewidths": 2.0}
        else:
            kw = {"color": m.colour(dark), "edgecolors": t["surface"], "linewidths": 1.4}
        ax.scatter([m.portfolio.volatility], [st_.dsr], s=size, marker=ROLE_SYMBOL[m.role][1], zorder=6, label=shown(m.label), **kw)
        items.append((m.portfolio.volatility, st_.dsr, m.short(), "right" if m.role == "max_dsr" else "left", True))
        obstacles.append((m.portfolio.volatility, st_.dsr, np.sqrt(size) / 2 + 1))
    ax.set_xlim(x0 - pad, x1 + pad)
    ax.set_ylim(0.0, 1.04)
    ax.xaxis.set_major_formatter(_pct_formatter())
    ax.yaxis.set_major_formatter(_pct_formatter())
    ax.set_xlabel(tr("Volatility (annualised standard deviation)"), fontsize=10)
    ax.set_ylabel(tr("Probability (in-sample)"), fontsize=10)
    _place_labels(ax, items, t, obstacles)
    _legend_below(ax, t, -0.13, ncol=5)
    _figure_titles(fig, data, t, title=tr("Deflated Sharpe ratio along the frontier"),
                   subtitle=dotted([tr(d.verdict()), dsr_subtitle(data)]), top=0.965)
    _save(fig, path, t["surface"])
    return True



# --------------------------------------------------------------------------- Wasserstein DRO

RADIUS_TITLE = N_("Wasserstein radius, in median asset volatilities a period (log scale)")


def radius_positions(multiples: Sequence[float]) -> tuple[np.ndarray, float]:
    """x positions on a log axis for radii given in multiples of the median asset volatility.

    Radius 0 has no place on a log axis, so it sits half a decade left of the smallest positive
    radius, as an axis break labelled 0.
    """
    m = np.asarray(multiples, dtype=float)
    pos = m[m > 0]
    zero_at = float(pos.min() if pos.size else 1e-3) / math.sqrt(10.0)
    return np.where(m > 0, m, zero_at), zero_at


def radius_ticks(zero_at: float, hi: float) -> tuple[list[float], list[str]]:
    """Tick positions and labels for ``radius_positions``: 0, then each power of ten up to ``hi``."""
    vals, text = [zero_at], [tr(number(0))]
    k = math.ceil(math.log10(zero_at) + 0.5 - 1e-9)
    while 10.0**k <= hi * (1 + 1e-9):
        vals.append(10.0**k)
        text.append(tr(number(10.0**k, "g")))
        k += 1
    return vals, text


def multiple_text(m: float) -> str:
    return tr(number(0) if m <= 0 else number(m, ".3g"))


def dro_chosen_text(d: DROResult) -> str:
    return (tr("Cross-validated radius {radius}", radius=multiple_text(d.radius_multiple)) if d.cv is not None else
            tr("Your radius {radius}", radius=multiple_text(d.radius_multiple)))


def dro_subtitle(d: DROResult) -> str:
    """What the Wasserstein DRO portfolio optimises, in one line."""
    s = d.settings
    level = number(s.cvar_level, ".0%")
    how = msg("{folds}-fold cross-validation", folds=d.cv.folds) if d.cv is not None else msg("your setting")
    return dotted([
        tr("Worst case of mean loss + CVaR {level}", level=level) if s.risk_aversion == 1 else
        tr("Worst case of mean loss + {weight} x CVaR {level}", weight=number(s.risk_aversion, "g"), level=level),
        tr("radius {radius} median asset volatilities a period ({returns} in returns), from {how}",
           radius=multiple_text(d.radius_multiple), returns=number(d.radius, ".3g"), how=how),
        tr("{n} returns", n=number(len(d.returns), ",")),
    ])


def cv_view(d: DROResult) -> tuple[np.ndarray, np.ndarray, tuple[float, float] | None]:
    """Out-of-sample cost of each fold against radius 0, their mean, and a y range that shows the minima.

    Costs climb steeply at large radii (the weights approach equal weight), which would flatten the
    dips where robustness helps; the range cuts the top at a few times the deepest dip. ``None``
    (automatic range) when no radius beat radius 0.
    """
    rel = d.cv.costs - d.cv.costs[:, :1]
    mean = rel.mean(axis=0)
    low = float(rel.min())
    if low >= 0:
        return rel, mean, None
    span = max(-low, 1e-9)
    return rel, mean, (low - 0.15 * span, 2.5 * span)


@in_png
def dro_png(data: ChartData, path, dark: bool = False, dpi: int = 160) -> bool:
    """Minimax weights as the radius grows (top) and the cross-validation of the radius (bottom)."""
    from matplotlib.figure import Figure
    from matplotlib.ticker import FixedLocator, FixedFormatter, NullLocator

    d = data.dro
    if d is None or not d.path:
        return False
    t = DARK if dark else LIGHT
    slots = SLOTS_DARK if dark else SLOTS_LIGHT
    mult = np.array([pp.radius for pp in d.path]) / d.scale
    x, zero_at = radius_positions(mult)
    w = np.array([pp.weights for pp in d.path])
    labels, folded = fold_columns(data.frontier.assets, w)
    has_neg = bool((w < -STACK_TOLERANCE).any())
    with_cv = d.cv is not None
    fig = Figure(figsize=(10, 8.0 if with_cv else 5.4), dpi=dpi, facecolor=t["surface"])
    if with_cv:
        ax1 = fig.add_axes((0.08, 0.47, 0.7, 0.33))
        ax2 = fig.add_axes((0.08, 0.1, 0.7, 0.28), sharex=ax1)
        axes = (ax1, ax2)
    else:
        ax1 = fig.add_axes((0.08, 0.14, 0.7, 0.62))
        axes = (ax1,)
    for ax in axes:
        _style_axes(ax, t)
        ax.set_xscale("log")
    colours = [slots[i] if not isinstance(lab, Text) else t["other"] for i, lab in enumerate(labels)]
    labels = [shown(lab) for lab in labels]
    if has_neg:
        for j, lab in enumerate(labels):
            ax1.plot(x, folded[:, j], color=colours[j], linewidth=2, label=lab)
        ax1.axhline(0, color=t["axis"], linewidth=0.8)
    else:
        ax1.stackplot(x, np.clip(folded, 0.0, None).T, colors=colours, labels=labels, edgecolor=t["surface"],
                      linewidth=1.2, alpha=0.92)
        ax1.set_ylim(0, 1)
    cx = d.radius_multiple if d.radius_multiple > 0 else zero_at
    for ax in axes:
        ax.axvline(cx, color=t["ink"], linewidth=0.9, alpha=0.8)
    ax1.annotate(dro_chosen_text(d), (cx, 1.0), xycoords=("data", "axes fraction"), xytext=(0, 4),
                 textcoords="offset points", fontsize=8.5, color=t["ink"], ha="center", va="bottom")
    ax1.yaxis.set_major_formatter(_pct_formatter())
    ax1.set_ylabel(tr("Weight"), fontsize=10)
    handles, leg_labels = ax1.get_legend_handles_labels()
    if not has_neg:
        handles, leg_labels = handles[::-1], leg_labels[::-1]
    ax1.legend(handles, leg_labels, loc="upper left", bbox_to_anchor=(1.02, 1.0), frameon=False, **_legend_side(), fontsize=9,
               labelcolor=t["ink2"])
    if with_cv:
        cv = d.cv
        xc, _ = radius_positions(cv.grid / d.scale)
        rel, mean, yr = cv_view(d)
        for i in range(cv.folds):
            ax2.plot(xc, rel[i], color=t["other"], linewidth=1.1, label=tr("Each fold") if i == 0 else None)
        ax2.plot(xc, mean, color=t["series1"], linewidth=2.2, marker="o", markersize=3.5,
                 label=tr("Mean of the {folds} folds", folds=cv.folds))
        best = [int(np.argmin(row)) for row in cv.costs]
        ax2.scatter([xc[j] for j in best], [rel[i, j] for i, j in enumerate(best)], s=40, color=t["ink"],
                    edgecolors=t["surface"], linewidths=1.2, zorder=5, label=tr("Each fold's best radius"))
        ax2.axhline(0, color=t["axis"], linewidth=0.8)
        if yr is not None:
            ax2.set_ylim(*yr)
        ax2.yaxis.set_major_formatter(_pct_formatter())
        ax2.set_ylabel(tr("Out-of-sample cost\nchange vs radius 0"), fontsize=10)
        ax2.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), frameon=False, **_legend_side(), fontsize=9, labelcolor=t["ink2"])
        ax1.tick_params(labelbottom=False)
    vals, text = radius_ticks(zero_at, float(x.max()))
    axes[-1].xaxis.set_major_locator(FixedLocator(vals))
    axes[-1].xaxis.set_major_formatter(FixedFormatter(text))
    axes[-1].xaxis.set_minor_locator(NullLocator())
    axes[-1].set_xlim(zero_at / 10**0.12, float(x.max()) * 10**0.06)
    axes[-1].set_xlabel(tr(RADIUS_TITLE), fontsize=10)
    title_top = 0.965
    fig.text(0.08, title_top, tr("Wasserstein DRO: minimax weights as the ball grows"), fontsize=13, color=t["ink"],
             ha="left", va="top", fontweight="bold")
    sub = dro_subtitle(d)
    if with_cv:
        sub += language().dot + (tr("bottom: out-of-sample cost of each fold (a held-out block of returns) against radius 0")
                        if yr is None else
                        tr("bottom: out-of-sample cost of each fold (a held-out block of returns) against radius 0, "
                           "cut at 2.5 times the deepest dip"))
    fig.text(0.08, title_top - 0.04, wrapped_parts(sub, 125), fontsize=8.5, color=t["ink2"], ha="left", va="top",
             linespacing=1.4)
    if data.footnote:
        fig.text(0.96, 0.012, data.footnote, fontsize=7.5, color=t["ink2"], ha="right", va="bottom")
    _save(fig, path, t["surface"])
    return True


@in_png
def robust_png(data: ChartData, path, dark: bool = False, dpi: int = 160) -> bool:
    """The robust mean-variance frontier in worst-case terms beside the efficient frontier."""
    from matplotlib.figure import Figure

    d = data.dro
    if d is None or not d.robust:
        return False
    t = DARK if dark else LIGHT
    slot = (SLOTS_DARK if dark else SLOTS_LIGHT)[ROLE_SLOT["dro"]]
    fig = Figure(figsize=(10, 6.6), dpi=dpi, facecolor=t["surface"])
    ax = fig.add_axes((0.08, 0.22, 0.88, 0.6))
    _style_axes(ax, t)
    x, y = _points(data.frontier.efficient)
    ax.plot(x, y, color=t["series1"], linewidth=2.2, label=tr("Efficient frontier (the run's estimates)"), zorder=3)
    rp = d.robust
    ax.plot([q.portfolio.volatility for q in rp], [q.portfolio.expected_return for q in rp], color=slot, linewidth=1.4,
            linestyle=(0, (1, 2)), label=tr("Robust portfolios at the run's estimates"), zorder=3)
    ax.plot([q.worst_volatility for q in rp], [q.worst_return for q in rp], color=slot, linewidth=2.2,
            linestyle=(0, (5, 3)), label=tr("Robust frontier: worst case in the ball"), zorder=3)
    p = d.portfolio
    e = d.evaluate(p.weights)
    ax.plot([p.volatility, e["worst_case_volatility"]], [p.expected_return, e["worst_case_return"]], color=t["ink2"],
            linewidth=0.9, linestyle=(0, (1, 2)), zorder=4)
    ax.scatter([p.volatility], [p.expected_return], s=PNG_SIZE["dro"], marker="P", color=slot, edgecolors=t["surface"],
               linewidths=1.4, zorder=6, label=shown(p.label or msg("Wasserstein DRO")))
    ax.scatter([e["worst_case_volatility"]], [e["worst_case_return"]], s=PNG_SIZE["dro"], marker="P", facecolors="none",
               edgecolors=slot, linewidths=1.6, zorder=6, label=tr("Its worst case"))
    items = [(p.volatility, p.expected_return, shown(p.label or msg("Wasserstein DRO")), "right", True),
             (e["worst_case_volatility"], e["worst_case_return"], tr("its worst case"), "right", True)]
    obstacles = [(xv, yv, 1.6) for xv, yv in zip(x, y)]
    obstacles += [(q.worst_volatility, q.worst_return, 1.6) for q in rp]
    obstacles += [(it[0], it[1], np.sqrt(PNG_SIZE["dro"]) / 2 + 1) for it in items]
    ax.xaxis.set_major_formatter(_pct_formatter())
    ax.yaxis.set_major_formatter(_pct_formatter())
    ax.set_xlabel(tr("Volatility (annualised standard deviation)"), fontsize=10)
    ax.set_ylabel(tr("Expected return (annualised)"), fontsize=10)
    _place_labels(ax, items, t, obstacles)
    _legend_below(ax, t, -0.1, ncol=3)
    _figure_titles(fig, data, t, title=tr("Robust mean-variance frontier (Wasserstein ball)"),
                   subtitle=dotted([tr("Worst-case return and volatility over every distribution in the ball "
                                    "(Blanchet, Chen and Zhou, 2022)"), dro_subtitle(d).split(language().dot, 1)[1]]),
                   top=0.965)
    _save(fig, path, t["surface"])
    return True


def log_ticks(lo: float, hi: float, target: int = 6) -> list[float]:
    """Readable ticks for a log axis spanning [lo, hi]: 1, 1.5, 2, 3, 5, 7 times powers of ten."""
    if not (lo > 0 and hi > lo):
        return [lo] if lo > 0 else [1.0]
    mantissas = (1.0, 1.5, 2.0, 3.0, 5.0, 7.0)
    ticks = []
    for k in range(int(np.floor(np.log10(lo))) - 1, int(np.ceil(np.log10(hi))) + 1):
        ticks += [round(m * 10.0**k, 10) for m in mantissas if lo <= m * 10.0**k <= hi]
    if len(ticks) < 2:
        return sorted({round(lo, 2), round(hi, 2)})
    stride = int(np.ceil(len(ticks) / target))
    return ticks[::stride]


# --------------------------------------------------------------------------- plotly


def _esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def _top_weights(p: Portfolio, assets: Sequence[str], k: int = 6) -> str:
    order = np.argsort(-np.abs(p.weights))
    rows = [f"{_esc(assets[i])} {tr(number(p.weights[i], '.1%'))}" for i in order[:k] if abs(p.weights[i]) >= 0.0005]
    rest = len(order) - k
    if rest > 0:
        rows.append(tr("+{n} more", n=rest))
    return "<br>".join(rows)


def _hover(p: Portfolio, assets: Sequence[str], title: str, extra: str = "") -> str:
    s = tr("Sharpe {sharpe}", sharpe=number(p.sharpe, ".2f")) + "<br>" if p.sharpe is not None else ""
    return (f"<b>{_esc(title)}</b><br>{_return_and_risk(p.expected_return, p.volatility)}<br>{s}{extra}"
            f"<br>{_top_weights(p, assets)}")


def _return_and_risk(mu: float, vol: float) -> str:
    return (tr("Return {value}", value=number(mu, ".2%")) + "<br>" + tr("Volatility {value}", value=number(vol, ".2%")))


def _dsr_hover(stats: DSRStats | None, full: bool = True) -> str:
    """Hover lines with a portfolio's deflated Sharpe ratio (realised, over the estimation window)."""
    if stats is None or not np.isfinite(stats.dsr):
        return ""
    head = tr("DSR {dsr} · PSR(0) {psr}", dsr=probability(stats.dsr), psr=probability(stats.psr0)) + "<br>"
    if not full:
        return head
    return (head + tr("Realised Sharpe {sharpe} a year", sharpe=number(stats.sharpe_annual, ".2f")) + "<br>"
            + tr("Skewness {skewness} · kurtosis {kurtosis}", skewness=number(stats.skewness, ".2f"),
                 kurtosis=number(stats.kurtosis, ".1f")) + "<br>")


def _stats_of(data: ChartData, m: Marked) -> DSRStats | None:
    if data.dsr is None:
        return None
    return data.dsr.stats if m.role == "max_dsr" else data.dsr.evaluate(m.portfolio.weights)


def _dro_hover(data: ChartData, p: Portfolio) -> str:
    """Hover lines with a portfolio's worst case over the run's Wasserstein ball."""
    d = data.dro
    if d is None or d.radius <= 0:
        return ""
    e = d.evaluate(p.weights)
    return (tr("Worst case (Wasserstein): return {mu}, volatility {vol}", mu=number(e["worst_case_return"], ".2%"),
               vol=number(e["worst_case_volatility"], ".2%")) + "<br>"
            + tr("CVaR {level} a period {cvar}, worst case {worst}", level=number(d.settings.cvar_level, ".0%"),
                 cvar=number(e["cvar_period"], ".2%"), worst=number(e["worst_case_cvar_period"], ".2%")) + "<br>")


def _layout(fig, t: dict, height: int, x_title: str, y_title: str, x_fmt: str | None = ".0%", y_fmt: str | None = ".0%", **extra):
    fig.update_layout(
        template="none", font=dict(family=font(), color=t["ink"], size=12),
        paper_bgcolor=t["surface"], plot_bgcolor=t["surface"], height=height,
        margin=dict(l=70, r=30, t=30, b=60),
        legend=dict(orientation="h", yanchor="top", y=-0.16, x=0, font=dict(color=t["ink2"], size=11)),
        xaxis=dict(title=dict(text=x_title, font=dict(color=t["ink2"])), tickformat=x_fmt, gridcolor=t["grid"],
                   linecolor=t["axis"], zeroline=False, tickfont=dict(color=t["ink2"])),
        yaxis=dict(title=dict(text=y_title, font=dict(color=t["ink2"])), tickformat=y_fmt, gridcolor=t["grid"],
                   linecolor=t["axis"], zeroline=False, tickfont=dict(color=t["ink2"])),
        hoverlabel=dict(bgcolor=t["surface"], bordercolor=t["axis"], font=dict(color=t["ink"], family=font())),
    )
    if extra:
        fig.update_layout(**extra)
    return fig


def frontier_plotly(data: ChartData, height: int = 560, dark: bool = False, selectable: bool = False):
    """Interactive frontier. The efficient-frontier trace carries ``customdata`` = point index,
    so a click selection in the web app maps back to ``data.frontier.efficient[index]``."""
    import plotly.graph_objects as go

    t = DARK if dark else LIGHT
    f = data.frontier
    box = _limits(data)
    fig = go.Figure()
    if data.cloud.size:
        if data.color_cloud_by_sharpe:
            fig.add_trace(go.Scatter(
                x=data.cloud[:, 0], y=data.cloud[:, 1], mode="markers", name=tr("Random feasible portfolios"),
                marker=dict(size=4, color=_cloud_sharpe(data), colorscale=SEQUENTIAL[::-1] if dark else SEQUENTIAL, opacity=0.8, showscale=True,
                            colorbar=dict(title=dict(text=tr("Sharpe"), font=dict(color=t["ink2"])), thickness=12,
                                          tickfont=dict(color=t["ink2"]), outlinewidth=0)),
                hoverinfo="skip", meta={"role": "cloud-sharpe"},
            ))
        else:
            fig.add_trace(go.Scatter(
                x=data.cloud[:, 0], y=data.cloud[:, 1], mode="markers", name=tr("Random feasible portfolios"),
                marker=dict(size=4, color=t["cloud"], opacity=0.55), hoverinfo="skip", meta={"role": "cloud"},
            ))
    if f.inefficient:
        x, y = _points([f.gmv, *f.inefficient])
        fig.add_trace(go.Scatter(
            x=x, y=y, mode="lines", name=tr("Inefficient branch"), line=dict(color=t["series1"], width=1.5, dash="dot"),
            opacity=0.75, hoverinfo="skip", meta={"role": "series1"},
        ))
    if data.unconstrained is not None:
        (_, xh), (yl, yh) = box
        inside = [p for p in data.unconstrained.efficient if p.volatility <= xh and yl <= p.expected_return <= yh]
        x, y = _points(inside)
        fig.add_trace(go.Scatter(
            x=x, y=y, mode="lines", name=tr("Unconstrained frontier (shorts allowed)"),
            line=dict(color=t["series3"], width=1.5, dash="dash"),
            text=[_hover(p, data.unconstrained.assets, tr("Unconstrained frontier")) for p in inside],
            hovertemplate="%{text}<extra></extra>", meta={"role": "series3"},
        ))
    x, y = _points(f.efficient)
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="lines", line=dict(color=t["surface"], width=6), hoverinfo="skip", showlegend=False,
        meta={"role": "surface"},
    ))
    frontier_curve = len(fig.data)
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="lines+markers", name=tr("Efficient frontier"),
        line=dict(color=t["series1"], width=2.2),
        marker=dict(size=7, color=t["series1"], opacity=0.0),
        customdata=list(range(len(f.efficient))),
        text=[_hover(p, f.assets, tr("Efficient portfolio"), _dsr_hover(s, full=False))
              for p, s in zip(f.efficient, data.dsr.frontier if data.dsr is not None else [None] * len(f.efficient))],
        hovertemplate="%{text}<extra></extra>", meta={"role": "series1", "frontier": True},
    ))
    cml = _cml_segment(f, box) if data.show_cml else None
    if cml is not None:
        fig.add_trace(go.Scatter(
            x=cml[0], y=cml[1], mode="lines", name=tr("Capital market line"), line=dict(color=t["ink2"], width=1),
            hoverinfo="skip", meta={"role": "ink2"},
        ))
    marked = marked_portfolios(data)
    sizes = [PLOTLY_SIZE.get(m.role, 12) for m in marked]
    items = []  # (x, y, text, side, required, marker px)
    if data.show_assets:
        items += [(v, mu, a, "right", True, 10) for a, v, mu in zip(data.inputs.assets, data.inputs.vol, data.inputs.mu)]
    items += [(m.portfolio.volatility, m.portfolio.expected_return, m.short(),
               "left" if m.role in ("gmv", "tangency") else "right", m.role in REQUIRED_LABEL, sz)
              for m, sz in zip(marked, sizes)]
    (bx0, bx1), (by0, by1) = box
    folded = _fold_near(items, lambda a, b: ((a - bx0) / ((bx1 - bx0) or 1) * 860, (b - by0) / ((by1 - by0) or 1) * 430), 12)
    items = [(*it[:2], txt or "", *it[3:]) for it, txt in zip(items, folded)]
    positions = _plotly_text_positions(items, [(p.volatility, p.expected_return) for p in f.efficient], box)
    positions = [pos if txt is not None else None for pos, txt in zip(positions, folded)]
    n_assets = len(data.inputs.assets) if data.show_assets else 0
    if data.show_assets:
        texts = []
        for a, m, v in zip(data.inputs.assets, data.inputs.mu, data.inputs.vol):
            name = data.names.get(a, a)
            texts.append(f"<b>{_esc(a)}</b><br>{_esc(name)}<br>{_return_and_risk(m, v)}")
        fig.add_trace(go.Scatter(
            x=data.inputs.vol, y=data.inputs.mu, mode="markers+text", name=tr("Individual assets"),
            text=[_esc(a) for a in data.inputs.assets], textposition=[pos or "middle right" for pos in positions[:n_assets]],
            textfont=dict(color=t["ink"], size=12), customdata=texts, hovertemplate="%{customdata}<extra></extra>",
            marker=dict(size=10, color=t["ink"], line=dict(color=t["surface"], width=2)), meta={"role": "ink"},
        ))
    curve_map: dict[str, str] = {}  # trace index -> marked portfolio name, for click selection in the app
    for m, size, pos, item in zip(marked, sizes, positions[n_assets:], items[n_assets:]):
        curve_map[str(len(fig.data))] = m.name
        p = m.portfolio
        marker = dict(symbol=ROLE_SYMBOL[m.role][0], size=size, color=m.colour(dark))
        if m.role in HOLLOW:
            marker["line"] = dict(width=2.5 if m.role in ("selected", "max_dsr") else 2)
        else:
            marker["line"] = dict(color=t["surface"], width=1.5)
        fig.add_trace(go.Scatter(
            x=[p.volatility], y=[p.expected_return], mode="markers+text", name=_esc(m.name),
            text=[_esc(item[2]) if pos else ""], textposition=pos or "middle right",
            textfont=dict(color=t["ink"], size=12), marker=marker,
            customdata=[_hover(p, f.assets, m.name, _dsr_hover(_stats_of(data, m)) + _dro_hover(data, p))],
            hovertemplate="%{customdata}<extra></extra>", meta={"role": m.colour_role(), "ring": m.role in HOLLOW},
        ))
    if selectable:
        # Click selection in the web app: the clicked frontier point turns visible and nothing else dims.
        for i, trace in enumerate(fig.data):
            if "markers" not in (trace.mode or ""):
                continue
            if i == frontier_curve:
                trace.update(selected=dict(marker=dict(opacity=1.0, size=13, color=t["ink"])),
                             unselected=dict(marker=dict(opacity=0.0)))
            else:
                base = trace.marker.opacity if trace.marker.opacity is not None else 1.0
                trace.update(unselected=dict(marker=dict(opacity=base), textfont=dict(color=t["ink"])))
    (x0, x1), (y0, y1) = box
    _layout(fig, t, height, tr("Volatility (annualised standard deviation)"), tr("Expected return (annualised)"),
            hovermode="closest", hoverdistance=24, margin=dict(l=70, r=30, t=20, b=60))
    fig.update_layout(xaxis=dict(range=[x0, x1]), yaxis=dict(range=[y0, y1]),
                      meta={"marked": curve_map, "frontier_curve": frontier_curve})
    return fig


def marked_lookup(data: ChartData) -> dict[str, Portfolio]:
    """Marked portfolios of the frontier chart by trace name (see ``layout.meta`` of ``frontier_plotly``)."""
    return {m.name: m.portfolio for m in marked_portfolios(data)}


def asset_growth_plotly(data: ChartData, height: int = 420, dark: bool = False):
    """Growth of 1 for each asset over the estimation window (log scale), one colour per asset."""
    import plotly.graph_objects as go

    if data.returns is None or data.returns.empty:
        return None
    t = DARK if dark else LIGHT
    slots = SLOTS_DARK if dark else SLOTS_LIGHT
    fig = go.Figure()
    for i, a in enumerate(data.inputs.assets):
        g = growth(data.returns[a])
        coloured = i < MAX_SLOTS - 1 or len(data.inputs.assets) <= MAX_SLOTS
        colour, role = (slots[i], f"slot{i}") if coloured else (t["other"], "other")
        fig.add_trace(go.Scatter(
            x=g.index, y=g.values, mode="lines", name=_esc(a), line=dict(color=colour, width=1.8),
            hovertemplate=f"{_esc(a)} %{{y:.3f}}<extra></extra>", meta={"role": role},
        ))
    _layout(fig, t, height, "", _growth_title(data), None, None, hovermode="x unified")
    if data.log_growth:
        values = [v for trace in fig.data for v in trace.y]
        _log_axis(fig, float(min(values)), float(max(values)))
    return fig


_PLOTLY_POS = {
    (1, 0): "middle right", (-1, 0): "middle left", (0, 1): "top center", (0, -1): "bottom center",
    (1, 1): "top right", (1, -1): "bottom right", (-1, 1): "top left", (-1, -1): "bottom left",
}


def _plotly_text_positions(items, line_points, box, width: float = 860.0, height: float = 430.0) -> list[str | None]:
    """Choose a Plotly ``textposition`` per label so labels avoid each other, markers and the frontier.

    The plot size is not known in advance (the chart is responsive), so the test uses a
    conservative estimate of the plot area. ``None`` means no free position for an optional label:
    it is left out on the chart and still named in the legend and the hover.
    """
    (x0, x1), (y0, y1) = box
    sx_ = width / ((x1 - x0) or 1.0)
    sy_ = height / ((y1 - y0) or 1.0)

    def px(x, y):
        return (x - x0) * sx_, (y - y0) * sy_

    blocked = []
    for x, y in line_points:
        cx, cy = px(x, y)
        blocked.append((cx - 2, cy - 2, cx + 2, cy + 2))
    for x, y, _t, _s, _r, size in items:
        cx, cy = px(x, y)
        r = size / 2 + 1
        blocked.append((cx - r, cy - r, cx + r, cy + r))
    placed = []
    out: list[str | None] = [None] * len(items)
    order = sorted(range(len(items)), key=lambda i: (not items[i][4], -items[i][1]))
    for i in order:
        x, y, text, side, required, size = items[i]
        cx, cy = px(x, y)
        w, h = 7.0 * len(text) + 4, 16.0
        d = size / 2 + 3
        for sx, sy in _SIDES[side]:
            bx0 = cx + d if sx > 0 else (cx - d - w if sx < 0 else cx - w / 2)
            by0 = cy + d if sy > 0 else (cy - d - h if sy < 0 else cy - h / 2)
            b = (bx0, by0, bx0 + w, by0 + h)
            if b[0] < 0 or b[2] > width or b[1] < 0 or b[3] > height:
                continue
            if all(b[2] <= o[0] or o[2] <= b[0] or b[3] <= o[1] or o[3] <= b[1] for o in (*blocked, *placed)):
                out[i] = _PLOTLY_POS[(sx, sy)]
                placed.append(b)
                break
        if out[i] is None and required:
            out[i] = "middle right" if side == "right" else "middle left"
    return out


def _stack_traces(fig, x, labels, matrix, has_neg: bool, dark: bool) -> None:
    """One stacked area per column (lines instead when a value is materially negative)."""
    import plotly.graph_objects as go

    t = DARK if dark else LIGHT
    slots = SLOTS_DARK if dark else SLOTS_LIGHT
    for j, lab in enumerate(labels):
        other = isinstance(lab, Text)
        role = "other" if other else f"slot{j}"
        colour = t["other"] if other else slots[j]
        lab = shown(lab)
        if has_neg:
            fig.add_trace(go.Scatter(
                x=x, y=matrix[:, j], mode="lines", name=_esc(lab), line=dict(color=colour, width=2),
                hovertemplate=f"{_esc(lab)} %{{y:.1%}}<extra></extra>", meta={"role": role},
            ))
        else:
            fig.add_trace(go.Scatter(
                x=x, y=np.clip(matrix[:, j], 0.0, None), customdata=matrix[:, j], mode="lines", name=_esc(lab),
                stackgroup="stack", line=dict(color=t["surface"], width=1.2), fillcolor=colour,
                hovertemplate=f"{_esc(lab)} %{{customdata:.1%}}<extra></extra>", meta={"role": role, "fill": True},
            ))


def _stack_plotly(data: ChartData, labels, matrix, has_neg: bool, y_title: str, height: int, dark: bool = False):
    import plotly.graph_objects as go

    t = DARK if dark else LIGHT
    x = np.array([p.volatility for p in data.frontier.efficient])
    fig = go.Figure()
    _stack_traces(fig, x, labels, matrix, has_neg, dark)
    f = data.frontier
    shapes, notes = [], []
    marks = [(f.gmv.volatility, tr("GMV"))]
    if f.tangency is not None and len(x) >= 2 and x.min() - 1e-12 <= f.tangency.volatility <= x.max() + 1e-12:
        marks.append((f.tangency.volatility, tr("Max Sharpe")))
    for vx, lab in marks:
        shapes.append(dict(type="line", x0=vx, x1=vx, y0=0, y1=1, yref="paper", line=dict(color=t["ink"], width=1)))
        notes.append(dict(x=vx, y=1, yref="paper", text=lab, showarrow=False, xanchor="left", yanchor="bottom",
                          font=dict(color=t["ink"], size=11)))
    _layout(fig, t, height, tr("Volatility of the frontier portfolio"), y_title, hovermode="x unified",
            shapes=shapes, annotations=notes)
    fig.update_layout(yaxis=dict(range=None if has_neg else [0, 1], zeroline=has_neg, zerolinecolor=t["axis"]),
                      legend=dict(traceorder="normal"))
    return fig


def weights_plotly(data: ChartData, height: int = 420, dark: bool = False):
    labels, w, has_short = weight_series(data)
    return _stack_plotly(data, labels, w, has_short, tr("Weight"), height, dark)


def risk_plotly(data: ChartData, height: int = 420, dark: bool = False):
    labels, rc, has_neg = risk_series(data)
    return _stack_plotly(data, labels, rc, has_neg, tr("Share of variance"), height, dark)


def correlation_plotly(data: ChartData, height: int | None = None, dark: bool = False):
    import plotly.graph_objects as go

    t = DARK if dark else LIGHT
    assets = [_esc(a) for a in data.inputs.assets]
    corr = data.inputs.corr
    n = len(assets)
    text = [[tr(number(round(v, 2) or 0.0, ".2f")) for v in row] for row in corr]
    fig = go.Figure(go.Heatmap(
        z=corr, x=assets, y=assets, zmin=-1, zmax=1, colorscale=DIVERGING_DARK if dark else DIVERGING_LIGHT, text=text,
        texttemplate="%{text}" if n <= 20 else None, hovertemplate=tr("%{y} and %{x}: %{z:.2f}") + "<extra></extra>",
        colorbar=dict(thickness=12, tickfont=dict(color=t["ink2"]), outlinewidth=0), meta={"role": "corr"},
    ))
    _layout(fig, t, height or int(min(max(360, 38 * n + 140), 900)), "", "", None, None,
            margin=dict(l=90, r=30, t=20, b=90))
    fig.update_layout(yaxis=dict(autorange="reversed", gridcolor="rgba(0,0,0,0)"), xaxis=dict(gridcolor="rgba(0,0,0,0)"))
    return fig


def growth_plotly(data: ChartData, height: int = 440, include_assets: bool = False, dark: bool = False):
    import plotly.graph_objects as go

    frames = history_frames(data)
    if frames is None:
        return None
    g, _, marked = frames
    t = DARK if dark else LIGHT
    fig = go.Figure()
    if include_assets:
        rets = data.returns[list(data.inputs.assets)]
        for a in data.inputs.assets:
            ga = growth(rets[a])
            fig.add_trace(go.Scatter(x=ga.index, y=ga.values, mode="lines", name=_esc(a), line=dict(color=t["cloud"], width=1),
                                     hovertemplate=f"{_esc(a)} %{{y:.2f}}<extra></extra>", meta={"role": "cloud"},
                                     legendgroup="assets", showlegend=False))
    dash_i = 0
    for m in marked:
        dash = LINE_DASH.get(m.role, ("solid",))[0]
        if m.role == "custom":
            dash = CUSTOM_DASHES[dash_i % len(CUSTOM_DASHES)]
            dash_i += 1
        width = 2.4 if m.role in BOLD_LINE else 1.6
        fig.add_trace(go.Scatter(
            x=g.index, y=g[m.name], mode="lines", name=_esc(m.name), line=dict(color=m.colour(dark), width=width, dash=dash),
            hovertemplate=f"{_esc(m.name)} %{{y:.3f}}<extra></extra>", meta={"role": m.colour_role()},
        ))
    _layout(fig, t, height, "", _growth_title(data), None, None, hovermode="x unified")
    if data.log_growth:
        _log_axis(fig, float(g.min().min()), float(g.max().max()))
    return fig


def _log_axis(fig, lo: float, hi: float) -> None:
    ticks = log_ticks(lo, hi)
    fig.update_layout(yaxis=dict(type="log", tickvals=ticks, ticktext=[tr(number(v, "g")) for v in ticks]))


def drawdown_plotly(data: ChartData, height: int = 300, dark: bool = False):
    import plotly.graph_objects as go

    frames = history_frames(data)
    if frames is None:
        return None
    _, dd, marked = frames
    t = DARK if dark else LIGHT
    fig = go.Figure()
    dash_i = 0
    for m in marked:
        dash = LINE_DASH.get(m.role, ("solid",))[0]
        if m.role == "custom":
            dash = CUSTOM_DASHES[dash_i % len(CUSTOM_DASHES)]
            dash_i += 1
        fig.add_trace(go.Scatter(
            x=dd.index, y=dd[m.name], mode="lines", name=_esc(m.name), line=dict(color=m.colour(dark), width=1.6, dash=dash),
            hovertemplate=f"{_esc(m.name)} %{{y:.1%}}<extra></extra>", meta={"role": m.colour_role()},
        ))
    _layout(fig, t, height, "", tr("Drawdown"), None, ".0%", hovermode="x unified")
    return fig


def dsr_plotly(data: ChartData, height: int = 420, dark: bool = False):
    """Deflated Sharpe ratio and PSR(0) of each frontier portfolio, with Max Sharpe and Max DSR marked."""
    import plotly.graph_objects as go

    d = data.dsr
    if d is None or not data.frontier.efficient:
        return None
    t = DARK if dark else LIGHT
    f = data.frontier
    x = [p.volatility for p in f.efficient]
    conf = d.benchmark.confidence
    marks = dsr_marks(data)
    xs = x + [m.portfolio.volatility for m, _ in marks]
    x0, x1 = min(xs), max(xs)
    pad = (x1 - x0) * 0.04 or 0.01
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=[x0 - pad, x1 + pad], y=[conf, conf], mode="lines", name=tr("{confidence} confidence",
                                                                      confidence=number(conf, ".0%")),
        line=dict(color=t["ink2"], width=1, dash="dot"), hoverinfo="skip", meta={"role": "ink2"},
    ))
    fig.add_trace(go.Scatter(
        x=x, y=[s.psr0 for s in d.frontier], mode="lines", name=tr("PSR(0), no deflation"),
        line=dict(color=t["other"], width=1.6, dash="dash"), hoverinfo="skip", meta={"role": "other"},
    ))
    fig.add_trace(go.Scatter(
        x=x, y=[s.dsr for s in d.frontier], mode="lines+markers", name=tr("Deflated Sharpe ratio"),
        line=dict(color=t["series1"], width=2.2), marker=dict(size=7, color=t["series1"], opacity=0.0),
        text=[_hover(p, f.assets, tr("Efficient portfolio"), _dsr_hover(s)) for p, s in zip(f.efficient, d.frontier)],
        hovertemplate="%{text}<extra></extra>", meta={"role": "series1"},
    ))
    for m, st_ in marks:
        size = PLOTLY_SIZE.get(m.role, 12)
        marker = dict(symbol=ROLE_SYMBOL[m.role][0], size=size, color=m.colour(dark))
        marker["line"] = dict(width=2.5) if m.role in HOLLOW else dict(color=t["surface"], width=1.5)
        fig.add_trace(go.Scatter(
            x=[m.portfolio.volatility], y=[st_.dsr], mode="markers+text", name=_esc(shown(m.label)),
            text=[_esc(m.short())], textposition="top right" if m.role == "max_dsr" else "top left",
            textfont=dict(color=t["ink"], size=12), marker=marker,
            customdata=[_hover(m.portfolio, f.assets, shown(m.label), _dsr_hover(st_))],
            hovertemplate="%{customdata}<extra></extra>", meta={"role": m.colour_role(), "ring": m.role in HOLLOW},
        ))
    _layout(fig, t, height, tr("Volatility (annualised standard deviation)"), tr("Probability (in-sample)"),
            hovermode="closest", hoverdistance=24)
    fig.update_layout(xaxis=dict(range=[x0 - pad, x1 + pad]), yaxis=dict(range=[0, 1.1], tickvals=[0, 0.2, 0.4, 0.6, 0.8, 1.0]))
    return fig


def _radius_axis(fig, zero_at: float, hi: float) -> None:
    """Log radius axis with the 0 break, and the legend below the axis title at the bottom of the figure."""
    vals, text = radius_ticks(zero_at, hi)
    fig.update_layout(xaxis=dict(type="log", tickvals=vals, ticktext=text,
                                 range=[math.log10(zero_at) - 0.12, math.log10(hi) + 0.06]),
                      legend=dict(yref="container", y=0.0, yanchor="bottom"), margin=dict(l=70, r=30, t=30, b=120))


def _vline(fig, x: float, lo: float, hi: float, t: dict, name: str) -> None:
    """A vertical rule made as a trace, so it is placed in data units on any axis type."""
    import plotly.graph_objects as go

    fig.add_trace(go.Scatter(x=[x, x], y=[lo, hi], mode="lines", name=_esc(name), line=dict(color=t["ink"], width=1.2),
                             hoverinfo="skip", meta={"role": "ink"}))


def dro_path_plotly(data: ChartData, height: int = 400, dark: bool = False):
    """Weights of the Wasserstein DRO portfolio as the radius grows, with the radius in use."""
    import plotly.graph_objects as go

    d = data.dro
    if d is None or not d.path:
        return None
    t = DARK if dark else LIGHT
    mult = np.array([pp.radius for pp in d.path]) / d.scale
    x, zero_at = radius_positions(mult)
    w = np.array([pp.weights for pp in d.path])
    labels, folded = fold_columns(data.frontier.assets, w)
    has_neg = bool((w < -STACK_TOLERANCE).any())
    fig = go.Figure()
    fig.add_trace(go.Scatter(  # first line of the hover: the radius (the axis position of 0 is only a break)
        x=x, y=np.zeros(len(x)), mode="lines", line=dict(width=0, color="rgba(0,0,0,0)"), showlegend=False,
        customdata=[multiple_text(m) for m in mult], hovertemplate=tr("Radius %{customdata}") + "<extra></extra>",
    ))
    _stack_traces(fig, x, labels, folded, has_neg, dark)
    lo, hi = (float(folded.min()), float(folded.max())) if has_neg else (0.0, 1.0)
    cx = d.radius_multiple if d.radius_multiple > 0 else zero_at
    _vline(fig, cx, lo, hi, t, dro_chosen_text(d))
    # On a log axis an annotation's x is the log10 of the value (a shape's or a trace's x is the value itself).
    label = dict(x=math.log10(cx), y=1, yref="paper", text=_esc(dro_chosen_text(d)), showarrow=False, xanchor="center",
                 yanchor="bottom", font=dict(color=t["ink"], size=11))
    _layout(fig, t, height, tr(RADIUS_TITLE), tr("Weight"), None, ".0%", hovermode="x unified", annotations=[label])
    _radius_axis(fig, zero_at, float(x.max()))
    fig.update_layout(xaxis=dict(hoverformat=".3g"))
    try:  # plotly 6.3 and later: a plain title instead of the axis position (radius 0 sits at a break)
        fig.update_layout(xaxis=dict(unifiedhovertitle=dict(text=tr("Minimax weights"))))
    except ValueError:
        pass
    fig.update_layout(yaxis=dict(range=None if has_neg else [0, 1], zeroline=has_neg, zerolinecolor=t["axis"]),
                      legend=dict(traceorder="normal"))
    return fig


def dro_cv_plotly(data: ChartData, height: int = 360, dark: bool = False):
    """Out-of-sample cost of each cross-validation fold against the radius, with each fold's best radius."""
    import plotly.graph_objects as go

    d = data.dro
    if d is None or d.cv is None:
        return None
    t = DARK if dark else LIGHT
    cv = d.cv
    mult = cv.grid / d.scale
    x, zero_at = radius_positions(mult)
    rel, mean, yr = cv_view(d)
    texts = [multiple_text(m) for m in mult]
    fmt = "+.3%" if yr is not None and yr[1] < 0.004 else "+.2%"
    fig = go.Figure()
    for i, (a, b) in enumerate(cv.blocks):
        fig.add_trace(go.Scatter(
            x=x, y=rel[i], mode="lines", name=tr("Each fold (a held-out block)"), legendgroup="folds", showlegend=i == 0,
            line=dict(color=t["other"], width=1.2), customdata=texts,
            hovertemplate=tr("Fold {fold} (held-out returns {first} to {last})", fold=i + 1, first=a + 1, last=b + 1)
            + "<br>" + tr("Radius %{customdata}") + f": %{{y:{fmt}}}<extra></extra>", meta={"role": "other"},
        ))
    fig.add_trace(go.Scatter(
        x=x, y=mean, mode="lines+markers", name=tr("Mean of the {folds} folds",
                                                   folds=cv.folds), line=dict(color=t["series1"], width=2.4),
        marker=dict(size=6, color=t["series1"]), customdata=texts,
        hovertemplate=tr("Mean over the folds") + "<br>" + tr("Radius %{customdata}") + f": %{{y:{fmt}}}<extra></extra>",
        meta={"role": "series1"},
    ))
    best = [int(np.argmin(row)) for row in cv.costs]
    fig.add_trace(go.Scatter(
        x=[x[j] for j in best], y=[rel[i, j] for i, j in enumerate(best)], mode="markers", name=tr("Each fold's best "
                                                                                                   "radius"),
        marker=dict(size=10, color=t["ink"], line=dict(color=t["surface"], width=1.5)),
        customdata=[tr("Fold {fold}: radius {radius}", fold=i + 1, radius=texts[j]) for i, j in enumerate(best)],
        hovertemplate=f"%{{customdata}}, %{{y:{fmt}}}<extra></extra>", meta={"role": "ink"},
    ))
    lo, hi = yr if yr is not None else (float(min(rel.min(), 0.0)), float(rel.max()))
    cx = d.radius_multiple if d.radius_multiple > 0 else zero_at
    _vline(fig, cx, lo, hi, t, tr("{radius} (mean of the folds' best)", radius=dro_chosen_text(d)))
    _layout(fig, t, height, tr(RADIUS_TITLE), tr("Change in out-of-sample cost"), None, fmt.lstrip("+"),
            hovermode="closest", hoverdistance=20)
    _radius_axis(fig, zero_at, float(x.max()))
    fig.update_layout(yaxis=dict(range=list(yr) if yr is not None else None, zeroline=True, zerolinecolor=t["axis"]))
    return fig


def robust_plotly(data: ChartData, height: int = 480, dark: bool = False):
    """The robust mean-variance frontier in worst-case terms, where its portfolios sit under the run's
    estimates, the efficient frontier, and the Wasserstein DRO portfolio with its worst case."""
    import plotly.graph_objects as go

    d = data.dro
    if d is None or not d.robust:
        return None
    t = DARK if dark else LIGHT
    f = data.frontier
    slot = (SLOTS_DARK if dark else SLOTS_LIGHT)[ROLE_SLOT["dro"]]
    role = f"slot{ROLE_SLOT['dro']}"
    fig = go.Figure()
    x, y = _points(f.efficient)
    fig.add_trace(go.Scatter(
        x=x, y=y, mode="lines", name=tr("Efficient frontier (the run's estimates)"), line=dict(color=t["series1"], width=2.2),
        text=[_hover(p, f.assets, tr("Efficient portfolio"), _dro_hover(data, p)) for p in f.efficient],
        hovertemplate="%{text}<extra></extra>", meta={"role": "series1"},
    ))
    rp = d.robust

    def robust_hover(q) -> str:
        return _hover(q.portfolio, f.assets, tr("Robust frontier portfolio"),
                      tr("Worst case: return {mu}, volatility {vol}", mu=number(q.worst_return, ".2%"),
                         vol=number(q.worst_volatility, ".2%")) + "<br>")

    fig.add_trace(go.Scatter(
        x=[q.portfolio.volatility for q in rp], y=[q.portfolio.expected_return for q in rp], mode="lines",
        name=tr("Robust portfolios at the run's estimates"), line=dict(color=slot, width=1.6, dash="dot"),
        text=[robust_hover(q) for q in rp], hovertemplate="%{text}<extra></extra>", meta={"role": role},
    ))
    fig.add_trace(go.Scatter(
        x=[q.worst_volatility for q in rp], y=[q.worst_return for q in rp], mode="lines",
        name=tr("Robust frontier: worst case in the ball"), line=dict(color=slot, width=2.4, dash="dash"),
        text=[robust_hover(q) for q in rp], hovertemplate="%{text}<extra></extra>", meta={"role": role},
    ))
    p = d.portfolio
    e = d.evaluate(p.weights)
    name = shown(p.label or msg("Wasserstein DRO"))
    fig.add_trace(go.Scatter(
        x=[p.volatility, e["worst_case_volatility"]], y=[p.expected_return, e["worst_case_return"]], mode="lines",
        line=dict(color=t["ink2"], width=1, dash="dot"), hoverinfo="skip", showlegend=False, meta={"role": "ink2"},
    ))
    hover = _hover(p, f.assets, name, _dro_hover(data, p))
    fig.add_trace(go.Scatter(
        x=[p.volatility], y=[p.expected_return], mode="markers+text", name=_esc(name), text=[_esc(name)],
        textposition="middle right", textfont=dict(color=t["ink"], size=12),
        marker=dict(symbol=ROLE_SYMBOL["dro"][0], size=PLOTLY_SIZE["dro"], color=slot, line=dict(color=t["surface"], width=1.5)),
        customdata=[hover], hovertemplate="%{customdata}<extra></extra>", meta={"role": role},
    ))
    fig.add_trace(go.Scatter(
        x=[e["worst_case_volatility"]], y=[e["worst_case_return"]], mode="markers+text", name=tr("Its worst case"),
        text=[tr("its worst case")], textposition="middle right", textfont=dict(color=t["ink"], size=12),
        marker=dict(symbol="cross-open", size=PLOTLY_SIZE["dro"], color=slot, line=dict(width=2)),
        customdata=[hover], hovertemplate="%{customdata}<extra></extra>", meta={"role": role, "ring": True},
    ))
    _layout(fig, t, height, tr("Volatility (annualised standard deviation)"), tr("Expected return (annualised)"),
            hovermode="closest", hoverdistance=24)
    return fig


def composition_plotly(p: Portfolio, inputs: MarketInputs, title: str = "", height: int | None = None, dark: bool = False):
    """Weights and risk contributions of one portfolio, side by side per asset."""
    import plotly.graph_objects as go

    t = DARK if dark else LIGHT
    slots = SLOTS_DARK if dark else SLOTS_LIGHT
    assets = [_esc(a) for a in inputs.assets]
    rc = risk_contributions(p.weights, inputs.cov)
    fig = go.Figure()
    fig.add_trace(go.Bar(y=assets, x=p.weights, orientation="h", name=tr("Weight"), marker=dict(color=slots[0]),
                         hovertemplate=tr("%{y}: weight %{x:.1%}") + "<extra></extra>", meta={"role": "slot0"}))
    fig.add_trace(go.Bar(y=assets, x=rc, orientation="h", name=tr("Risk contribution"), marker=dict(color=slots[1]),
                         hovertemplate=tr("%{y}: %{x:.1%} of variance") + "<extra></extra>", meta={"role": "slot1"}))
    _layout(fig, t, height or int(max(260, 34 * len(assets) + 110)), tr("Share of the portfolio"), "", ".0%", None,
            barmode="group", bargap=0.25, bargroupgap=0.08, title=dict(text=_esc(title), font=dict(size=14)) if title else None,
            margin=dict(l=90, r=30, t=40 if title else 20, b=60))
    fig.update_layout(yaxis=dict(autorange="reversed", gridcolor="rgba(0,0,0,0)"))
    return fig


_THEME_JS = """
(function () {
  var THEMES = %(themes)s;
  var SLOTS = %(slots)s;
  function colour(theme, role) {
    if (role && role.indexOf('slot') === 0) return SLOTS[theme][parseInt(role.slice(4), 10)];
    return THEMES[theme][role];
  }
  function apply(theme) {
    var t = THEMES[theme];
    document.documentElement.setAttribute('data-applied-theme', theme);
    document.querySelectorAll('.js-plotly-plot').forEach(function (gd) {
      var layout = {
        paper_bgcolor: t.surface, plot_bgcolor: t.surface, 'font.color': t.ink,
        'xaxis.gridcolor': t.grid, 'yaxis.gridcolor': t.grid, 'xaxis.linecolor': t.axis, 'yaxis.linecolor': t.axis,
        'xaxis.tickfont.color': t.ink2, 'yaxis.tickfont.color': t.ink2,
        'xaxis.title.font.color': t.ink2, 'yaxis.title.font.color': t.ink2, 'legend.font.color': t.ink2,
        'yaxis.zerolinecolor': t.axis,
        'hoverlabel.bgcolor': t.surface, 'hoverlabel.bordercolor': t.axis, 'hoverlabel.font.color': t.ink
      };
      (gd.layout.shapes || []).forEach(function (_, i) { layout['shapes[' + i + '].line.color'] = t.ink; });
      (gd.layout.annotations || []).forEach(function (_, i) { layout['annotations[' + i + '].font.color'] = t.ink; });
      Plotly.relayout(gd, layout);
      gd.data.forEach(function (tr, i) {
        var m = tr.meta || {};
        if (m.role === 'corr') { Plotly.restyle(gd, {colorscale: [t.corr]}, [i]); return; }
        if (m.role === 'cloud-sharpe') return;
        var c = colour(theme, m.role); if (!c) return;
        var u = {};
        if (m.fill) { u['fillcolor'] = c; u['line.color'] = t.surface; }
        else {
          if (tr.line && tr.mode && tr.mode.indexOf('lines') >= 0) u['line.color'] = c;
          if (tr.marker) {
            u['marker.color'] = c;
            if (tr.marker.line && !m.ring) u['marker.line.color'] = t.surface;
          }
          if (tr.textfont) u['textfont.color'] = t.ink;
        }
        Plotly.restyle(gd, u, [i]);
      });
    });
  }
  function current() {
    var forced = document.documentElement.getAttribute('data-theme');
    if (forced === 'light' || forced === 'dark') return forced;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  window.efrontierSetTheme = function (mode) {
    if (mode === 'auto') document.documentElement.removeAttribute('data-theme');
    else document.documentElement.setAttribute('data-theme', mode);
    apply(current());
    var b = document.getElementById('theme-label'); if (b) b.textContent = (window.efrontierThemes || {})[mode] || mode;
  };
  window.addEventListener('load', function () { apply(current()); });
  if (window.matchMedia) {
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () { apply(current()); });
  }
})();
"""

_CSS = """
:root { color-scheme: light; --surface:#ffffff; --page:#f9f9f9; --ink:#191919; --ink2:#666666; --grid:#e7e7e7;
        --border:rgba(11,11,11,0.10); --warn:#7a5600; }
@media (prefers-color-scheme: dark) { :root:where(:not([data-theme="light"])) {
  color-scheme: dark; --surface:#191919; --page:#0b0b0b; --ink:#efefef; --ink2:#9c9c9c; --grid:#303030;
  --border:rgba(255,255,255,0.10); --warn:#fbb315; } }
:root[data-theme="dark"] { color-scheme: dark; --surface:#191919; --page:#0b0b0b; --ink:#efefef; --ink2:#9c9c9c;
  --grid:#303030; --border:rgba(255,255,255,0.10); --warn:#fbb315; }
body { margin:0; background:var(--page); color:var(--ink); font-family:system-ui,-apple-system,"Segoe UI",sans-serif; }
main { max-width:1120px; margin:0 auto; padding:28px 20px 48px; }
h1 { font-size:24px; font-weight:600; margin:0 0 6px; }
h2 { font-size:17px; font-weight:600; margin:30px 0 10px; }
.sub { color:var(--ink2); font-size:14px; margin:0 0 18px; line-height:1.5; }
.card { background:var(--surface); border:1px solid var(--border); border-radius:10px; padding:12px 14px; margin:14px 0; }
table { border-collapse:collapse; width:100%; font-size:13px; }
th, td { text-align:right; padding:6px 10px; border-bottom:1px solid var(--grid); font-variant-numeric:tabular-nums; }
th:first-child, td:first-child, td.l, th.l { text-align:left; }
th { color:var(--ink2); font-weight:600; }
.scroll { overflow-x:auto; }
ul.warn { margin:0; padding-left:20px; } ul.warn li { margin:4px 0; }
.icon { color:var(--warn); font-weight:700; margin-right:4px; }
footer { color:var(--ink2); font-size:12px; margin-top:30px; }
details summary { cursor:pointer; color:var(--ink2); margin:8px 0; }
td.nw, th.nw { white-space:nowrap; }
.note { color:var(--ink2); font-size:13px; margin:4px 0 10px; }
.theme { float:right; font-size:12px; color:var(--ink2); }
.theme button { font:inherit; color:var(--ink); background:var(--surface); border:1px solid var(--border);
  border-radius:6px; padding:3px 8px; margin-left:4px; cursor:pointer; }
"""


def _table(headers: Sequence[str], rows: Sequence[Sequence[object]], left_cols: int = 1,
           nowrap: Sequence[int] = ()) -> str:
    def cls(i: int) -> str:
        return " ".join(c for c, on in (("l", i < left_cols), ("nw", i in nowrap)) if on)

    th = "".join(f'<th class="{cls(i)}">{_esc(h)}</th>' for i, h in enumerate(headers))
    body = []
    for r in rows:
        tds = "".join(f'<td class="{cls(i)}">{_esc(c)}</td>' for i, c in enumerate(r))
        body.append(f"<tr>{tds}</tr>")
    return f'<div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def _fmt(v, kind: str = "pct") -> str:
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return ""
    if kind == "pct":
        return tr(number(v, ".2%"))
    if kind == "num":
        return tr(number(v, ".2f"))
    if kind == "bool":
        return tr("yes") if v else tr("no")
    return str(v)


def explain_note() -> str:
    return f'<p class="note">{tr("Rest the pointer on any phrase to learn what it means.")}</p>'


def page_head(title: str, style: str, scripts: str) -> str:
    """The start of a stand-alone HTML page in the language in use, up to the switch between light and dark."""
    lang = language()
    direction = ' dir="rtl"' if lang.rtl else ""
    code = "zh-Hans" if lang.code == "zh" else lang.code
    words = {"auto": tr("auto"), "light": tr("light"), "dark": tr("dark")}
    names = f"<script>window.efrontierThemes = {json.dumps(words, ensure_ascii=False)};</script>\n" if lang.code != "en" else ""
    return f"""<!DOCTYPE html>
<html lang="{code}"{direction}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title><style>{style}{page_css()}</style>{scripts}</head>
<body><main>
{names}<div class="theme">{tr("Theme:")}{lang.space}<span id="theme-label">{words["auto"]}</span>
<button onclick="efrontierSetTheme('auto')">{tr("Auto")}</button><button onclick="efrontierSetTheme('light')">{tr("Light")}</button><button onclick="efrontierSetTheme('dark')">{tr("Dark")}</button></div>
<h1>{_esc(title)}</h1>"""


def html_report(data: ChartData, *, extra_rows: dict | None = None, warnings: Sequence[str] = (),
                notes: dict[str, list[str]] | None = None, plotlyjs: str = "embed",
                analytics: Sequence | None = None, asset_stats: pd.DataFrame | None = None, explain: str = "") -> str:
    """A self-contained interactive HTML page: all charts, input and portfolio tables, warnings.

    ``explain`` is the ``<script>`` of ``glossary.script``, which explains the phrase under the pointer.
    """
    import plotly.offline as po

    f = data.frontier
    assets = list(f.assets)
    cfg = {"displaylogo": False, "responsive": True, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}

    def div(fig, div_id):
        return "" if fig is None else set_chart(fig).to_html(full_html=False, include_plotlyjs=False, div_id=div_id,
                                                             config=chart_config(cfg))

    charts = {
        "frontier": div(frontier_plotly(data), "frontier"),
        "weights": div(weights_plotly(data), "weights"),
        "risk": div(risk_plotly(data), "risk"),
        "corr": div(correlation_plotly(data), "corr"),
        "growth": div(growth_plotly(data), "growth"),
        "drawdown": div(drawdown_plotly(data), "drawdown"),
        "dsr": div(dsr_plotly(data), "dsr"),
        "robust": div(robust_plotly(data), "robust"),
        "dro_path": div(dro_path_plotly(data), "dro_path"),
        "dro_cv": div(dro_cv_plotly(data), "dro_cv"),
    }
    if plotlyjs == "cdn":
        lib = f'<script src="https://cdn.plot.ly/plotly-{po.get_plotlyjs_version()}.min.js" charset="utf-8"></script>'
    else:
        lib = f"<script>{po.get_plotlyjs()}</script>"
    extra = extra_rows or {}
    stats = asset_stats if asset_stats is not None else pd.DataFrame(index=assets)
    asset_rows = []
    for i, a in enumerate(assets):
        info = extra.get(a, {})
        st = stats.loc[a] if a in stats.index else pd.Series(dtype=float)
        asset_rows.append([
            a, shown(info.get("name", data.names.get(a, a))), info.get("source", ""), tr(info.get("currency", "")),
            _fmt(data.inputs.mu[i]), _fmt(data.inputs.vol[i]), _fmt(st.get("sharpe"), "num"),
            _fmt(st.get("max_drawdown")), _fmt(st.get("skewness"), "num"), tr(info.get("history", "")),
        ])
    metric_rows, weight_rows = [], []
    has_dsr = data.dsr is not None
    for a in analytics or []:
        h = a.history
        metric_rows.append([
            shown(a.label), _fmt(a.expected_return), _fmt(a.volatility), _fmt(a.sharpe, "num"), _fmt(a.var_95),
            _fmt(a.es_95),
            _fmt(a.diversification_ratio, "num"), _fmt(a.effective_n, "num"), _fmt(h.get("realised_cagr")),
            _fmt(h.get("max_drawdown")), _fmt(h.get("sortino"), "num"),
            *([tr(probability(a.dsr.get("dsr")))] if has_dsr else []),
            "" if a.within_constraints is None else _fmt(a.within_constraints, "bool"),
        ])
        weight_rows.append([shown(a.label), *[tr(number(a.weights[x], ".1%")) for x in assets]])
        weight_rows.append([tr("{portfolio}: risk", portfolio=shown(a.label)),
                            *[tr(number(a.risk_contributions[x], ".1%")) for x in assets]])
    front_dsr = [tr(probability(sc.dsr)) for sc in data.dsr.frontier] if has_dsr else []
    frontier_rows = [[_fmt(p.expected_return), _fmt(p.volatility), _fmt(p.sharpe, "num"),
                      *([front_dsr[i]] if has_dsr else []), *[tr(number(x, ".1%")) for x in p.weights]]
                     for i, p in enumerate(f.efficient)]
    warn_html = ""
    all_notes = [f"{k}: {tr(note)}" for k, ns in (notes or {}).items() for note in ns]
    if warnings or all_notes:
        items = "".join(f'<li><span class="icon">!</span>{_esc(tr(w))}</li>' for w in warnings)
        items += "".join(f"<li>{_esc(note)}</li>" for note in all_notes)
        warn_html = f'<h2>{tr("Warnings and data notes")}</h2><div class="card"><ul class="warn">{items}</ul></div>'
    history_html = ""
    if charts["growth"]:
        history_html = f"""<h2>{tr("Key portfolios over the estimation window")}</h2>
<p class="sub">{tr("Growth of 1 and drawdowns with fixed weights rebalanced every period. In-sample: the weights "
                   "were chosen with this same data, so these paths flatter the optimised portfolios.")}</p>
<div class="card">{charts["growth"]}</div><div class="card">{charts["drawdown"]}</div>"""
    metrics_html = ""
    if metric_rows:
        in_sample = tr("Realised CAGR, maximum drawdown and Sortino ratio are in-sample, and so is DSR, the deflated "
                       "Sharpe ratio.") if has_dsr else tr("Realised CAGR, maximum drawdown and Sortino ratio are "
                                                           "in-sample.")
        meaning = sentences(tr("VaR and ES: one-year 95% value at risk and expected shortfall under a normal model, "
                               "as losses (a negative value means a gain even in that bad case). Diversification "
                               "ratio: weighted asset volatility over portfolio volatility. Effective N: 1 / sum of "
                               "squared weights."), in_sample)
        heads = [tr("Portfolio"), tr("Return"), tr("Volatility"), tr("Sharpe"), tr("VaR 95%"), tr("ES 95%"), tr("Div. "
                                                                                                                "ratio"),
                 tr("Effective N"), tr("Realised CAGR"), tr("Max drawdown"), tr("Sortino"), *([tr("DSR")] if has_dsr else []),
                 tr("Within limits")]
        metrics_html = f"""<h2>{tr("Key portfolios")}</h2>
<p class="note">{meaning}</p>
<div class="card">{_table(heads, metric_rows)}</div>
<details><summary>{tr("Weights and risk contributions of the key portfolios")}</summary><div class="card">{_table([tr("Portfolio"), *assets], weight_rows)}</div></details>"""
    dsr_html = ""
    if charts["dsr"]:
        d = data.dsr
        notes_html = "".join(f'<p class="note">{_esc(tr(note))}</p>' for note in d.notes)
        about = tr("{verdict}. Probability that a portfolio's true Sharpe ratio beats SR0, the best that the same "
                   "search would show without skill, allowing for skewness and fat tails (Bailey and López de Prado, "
                   "2014). {settings}.", verdict=_esc(tr(d.verdict())), settings=_esc(dsr_subtitle(data)))
        dsr_html = f"""<h2>{tr("Deflated Sharpe ratio")}</h2>
<p class="sub">{about}</p>{notes_html}
<div class="card">{charts["dsr"]}</div>"""
    dro_html = ""
    if data.dro is not None:
        d = data.dro
        notes_html = "".join(f'<p class="note">{_esc(tr(note))}</p>' for note in d.notes)
        level = number(d.settings.cvar_level, ".0%")
        dro_rows = [[shown(a.label), _fmt(a.expected_return), _fmt(a.dro.get("worst_case_return")), _fmt(a.volatility),
                     _fmt(a.dro.get("worst_case_volatility")), _fmt(a.dro.get("cvar_period")),
                     _fmt(a.dro.get("worst_case_cvar_period")), _fmt(a.dro.get("worst_case_cost_period"))]
                    for a in analytics or [] if a.dro]
        dro_table = ""
        if dro_rows:
            about = tr("Worst case over the ball for each key portfolio. Return and volatility are a year, from the "
                       "run's estimates; CVaR {level} (the mean loss in the worst {share} of periods) and the cost "
                       "(mean loss + {weight} x CVaR) are per period, from the returns. The Wasserstein DRO "
                       "portfolio has the lowest worst-case cost within your limits.", level=level,
                       share=number(1 - d.settings.cvar_level, ".0%"), weight=number(d.settings.risk_aversion, "g"))
            heads = [tr("Portfolio"), tr("Return"), tr("Worst-case return"), tr("Volatility"), tr("Worst-case "
                                                                                                  "volatility"),
                     tr("CVaR {level}", level=level), tr("Worst-case CVaR"), tr("Worst-case cost")]
            dro_table = f"""<p class="note">{about}</p>
<div class="card">{_table(heads, dro_rows)}</div>"""
        robust_part = ""
        if charts["robust"]:
            robust_part = f"""<p class="sub">{tr("Robust mean-variance frontier (Blanchet, Chen and Zhou, 2022): "
                                                 "dashed, the worst-case return and volatility of each robust "
                                                 "portfolio over every distribution within the radius; dotted, where "
                                                 "the same portfolios sit under the run's estimates. The gap to the "
                                                 "efficient frontier is the price of robustness at this radius.")}</p>
<div class="card">{charts["robust"]}</div>"""
        cv_part = ""
        if charts["dro_cv"]:
            how = sentences(
                tr("How the radius was chosen: blocked {folds}-fold cross-validation. Each fold fits the portfolio "
                   "on the other blocks at every radius and scores it on its own block; the radius in use is the "
                   "mean of the folds' best radii. Values are the change in out-of-sample cost against radius 0, so "
                   "below zero robustness helped.", folds=d.cv.folds),
                tr("The axis stops at 2.5 times the deepest dip; double-click the chart to see all.")
                if cv_view(d)[2] is not None else "")
            cv_part = f"""<p class="sub">{how}</p>
<div class="card">{charts["dro_cv"]}</div>"""
        about = tr("{settings}. The portfolio with the best worst case of mean loss plus CVaR over every return "
                   "distribution within a Wasserstein distance of the history (Mohajerin Esfahani and Kuhn, 2018). "
                   "In-sample, like the history it is built on.", settings=_esc(dro_subtitle(d)))
        dro_html = f"""<h2>{tr("Wasserstein DRO (minimax)")}</h2>
<p class="sub">{about}</p>{notes_html}
{robust_part}
<p class="sub">{tr("Minimax weights as the radius grows: at 0 the historical mean-CVaR optimum, towards equal weight "
                   "as the ball widens.")}</p>
<div class="card">{charts["dro_path"]}</div>
{cv_part}
{dro_table}"""
    themes = json.dumps({"light": LIGHT, "dark": DARK})
    slots = json.dumps({"light": SLOTS_LIGHT + [OTHER_LIGHT], "dark": SLOTS_DARK + [OTHER_DARK]})
    corr_rows = [[a, *[tr(number(round(data.inputs.corr[i, j], 2) or 0.0, ".2f")) for j in range(len(assets))]]
                 for i, a in enumerate(assets)]
    asset_heads = [tr("Key"), tr("Name"), tr("Source"), tr("Currency"), tr("Expected return"), tr("Volatility"), tr("Sharpe"),
                   tr("Max drawdown"), tr("Skewness"), tr("History")]
    point_heads = [tr("Return"), tr("Volatility"), tr("Sharpe"), *([tr("DSR")] if has_dsr else []), *assets]
    foot = tr("{version}. Returns and volatilities are annualised. Expected returns estimated from history are "
              "noisy; treat the frontier as an estimate, not a forecast.", version=_esc(data.footnote))
    return f"""{page_head(data.title, _CSS, lib)}
<p class="sub">{_esc(data.subtitle)}</p>{explain_note() if explain else ""}
<div class="card">{charts["frontier"]}</div>
{dsr_html}
{dro_html}
<h2>{tr("Allocation along the efficient frontier")}</h2>
<p class="sub">{tr("Weights of each frontier portfolio, from the GMV (left) to the highest-return end (right). Hover "
                   "for exact weights.")}</p>
<div class="card">{charts["weights"]}</div>
<h2>{tr("Risk contributions along the efficient frontier")}</h2>
<p class="sub">{tr("Share of each frontier portfolio's variance that comes from each asset; compare with the weights "
                   "above.")}</p>
<div class="card">{charts["risk"]}</div>
{metrics_html}
<h2>{tr("Asset inputs")}</h2>
<div class="card">{_table(asset_heads, asset_rows, 4, nowrap=(9,))}</div>
<h2>{tr("Correlation matrix")}</h2>
<div class="card">{charts["corr"]}</div>
<details><summary>{tr("Correlation values as a table")}</summary><div class="card">{_table(["", *assets], corr_rows)}</div></details>
{history_html}
{warn_html}
<details><summary>{tr("Frontier points ({n})", n=len(f.efficient))}</summary><div class="card">{_table(point_heads, frontier_rows, 0)}</div></details>
<footer>{foot}</footer>
</main>
<script>{_THEME_JS % {"themes": themes, "slots": slots}}</script>
{explain}</body></html>
"""
