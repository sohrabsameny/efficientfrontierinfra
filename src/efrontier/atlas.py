"""The DSR allocation atlas: the maximum-DSR mix of every rolling window in one interactive figure.

Left, sharing one time axis (one column per window, oldest first):

* **River**: each window's maximum-DSR weights, stacked in asset order. Ribbons join an asset's block
  in one window to its block in the next, so a ribbon that widens is an asset the search wanted more
  of. A hatched column is a window that could not be computed.
* **Curves**: each asset's weight window by window, one line per asset from a common zero, with a gap
  where the asset has no prices.
* **DSR**: one lollipop per window, the deflated Sharpe ratio of that window's mix, against the
  confidence line. A filled head passes and a hollow one does not; the head wears the colour of the
  window's largest holding.
* **Rebalancing**: what changed from the previous window, purchases above zero and sales below, in
  asset colours. The height above zero is the turnover.
* **Risk-free rate**: each window's average rate, shown only when it varies.
* **Coverage**: a filled dot where an asset's prices cover the window, a hollow one where they do not.

Right: for three long-only assets, the mix's path through the weight triangle (otherwise each
window's mix in risk-return space), lighter for older windows and larger for a higher DSR. Below it,
each asset's average weight and the number of windows it led.

Play walks a highlight band through the windows, the slider picks one, and every mark has a tooltip.
"""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from . import glossary
from .dsr import probability
from .i18n import day, dotted, language, listing, msg, number, shown, tr
from .plotting import (
    _CSS, DARK, LIGHT, MAX_SLOTS, OTHER_DARK, OTHER_LIGHT, SLOTS_DARK, SLOTS_LIGHT, _esc, explain_note, page_head,
)
from .rolling import RollingResult, WindowResult, whole_months
from .typography import chart_config, font, set_chart

BAR = 0.40  # column width, in window slots
INSET = 0.004  # keeps neighbouring ribbons apart, in weight units
STEPS = 16  # points along each ribbon edge
GUTTER = 2.3  # room right of the last column for direct labels, in window slots
HEADER = 22  # px between the top row's titles and the plots, for the highlighted window's readout
TINY = 5e-4  # weights below this count as nothing
CONFIG = {"displaylogo": False, "responsive": True, "modeBarButtonsToRemove": ["lasso2d", "select2d"],
          "toImageButtonOptions": {"filename": "dsr_through_time", "scale": 2}}


def _rgba(color: str, alpha: float) -> str:
    h = color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha:.3f})"


TIME_LIGHT = ("#d2d2d2", "#191919")  # older to more recent windows, on the light surface
TIME_DARK = ("#4a4a4a", "#efefef")


def _mix(a: str, b: str, f: float) -> str:
    """The colour a fraction ``f`` of the way from ``a`` to ``b`` (both hex)."""
    ca = [int(a.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    f = min(1.0, max(0.0, f))
    return "#" + "".join(f"{round(x + (y - x) * f):02x}" for x, y in zip(ca, cb))


def _finite(x: float | None, default: float = 0.0) -> float:
    return float(x) if x is not None and math.isfinite(x) else default


def _num(x: float | None, fmt: str = ".2f") -> str:
    return tr("n/a") if x is None or not math.isfinite(x) else tr(number(x, fmt))


def _tick(w: WindowResult) -> str:
    if w.monthly or w.start.year == w.end.year:
        return f"{tr(day(w.start, '%b %Y'))}<br>{tr(day(w.end, '%b %Y'))}"
    return f"{tr(number(w.start.year))}<br>{tr(number(w.end.year))}"


def _verdict(w: WindowResult) -> str:
    dsr = probability(w.dsr)
    return tr("DSR {dsr}, passes", dsr=dsr) if w.passes else tr("DSR {dsr}, does not pass", dsr=dsr)


def _spread(ys: Sequence[float], gap: float, top: float) -> list[float]:
    """Positions for labels at ``ys`` (ascending), at least ``gap`` apart and not above ``top``."""
    placed: list[float] = []
    for y in ys:
        placed.append(max(y, placed[-1] + gap) if placed else y)
    if placed and placed[-1] > top:
        placed[-1] = top
        for q in range(len(placed) - 2, -1, -1):
            placed[q] = min(placed[q], placed[q + 1] - gap)
    return placed


def _weights_text(labels: Sequence[str], row: np.ndarray, k: int = 4) -> str:
    order = [j for j in np.argsort(-np.abs(row), kind="stable") if abs(row[j]) >= TINY]
    parts = [f"{_esc(labels[j])} {tr(number(row[j], '.0%'))}" for j in order[:k]]
    if len(order) > k:
        parts.append(tr("+{n} more", n=len(order) - k))
    return dotted(parts) if parts else tr("nothing held")


class _Series:
    """The series the atlas draws: one per asset, or seven of them plus Other when there are more than eight."""

    def __init__(self, result: RollingResult, dark: bool):
        keys = list(result.assets)
        n = len(result.windows)
        w = np.array([[win.weights.get(k, 0.0) if win.ok else 0.0 for k in keys] for win in result.windows],
                     dtype=float).reshape(n, len(keys))
        members = [[k] for k in keys]
        labels = list(keys)
        folded = False
        if len(keys) > MAX_SLOTS:
            order = np.argsort(-np.abs(w).max(axis=0), kind="stable")
            keep = sorted(order[: MAX_SLOTS - 1].tolist())
            rest = [i for i in range(len(keys)) if i not in keep]
            members = [[keys[i]] for i in keep] + [[keys[i] for i in rest]]
            labels = [keys[i] for i in keep] + [tr("Other ({n})", n=len(rest))]
            w = np.column_stack([w[:, keep], w[:, rest].sum(axis=1)])
            folded = True
        slots = SLOTS_DARK if dark else SLOTS_LIGHT
        self.labels = labels
        self.members = members
        self.folded = folded
        self.colors = [(OTHER_DARK if dark else OTHER_LIGHT) if folded and j == len(labels) - 1 else slots[j]
                       for j in range(len(labels))]
        self.names = [tr(listing(shown(result.names.get(k, k)) for k in m)) if len(m) <= 3 else
                      tr("{n} smaller holdings", n=len(m)) for m in members]
        self.w = w
        # Stacking as Plotly's relative bar mode does it: positives upwards from zero, negatives downwards.
        self.lo = np.zeros_like(w)
        self.hi = np.zeros_like(w)
        for i in range(n):
            up = down = 0.0
            for j in range(w.shape[1]):
                v = w[i, j]
                if v >= 0:
                    self.lo[i, j], self.hi[i, j] = up, up + v
                    up += v
                else:
                    self.lo[i, j], self.hi[i, j] = down + v, down
                    down += v

    def listed(self, win: WindowResult, j: int) -> bool:
        return any(k in win.assets for k in self.members[j])


def _ribbon(x0: float, x1: float, top0: float, top1: float, bot0: float, bot1: float) -> tuple[list, list]:
    """A closed band between two columns whose edges ease in and out (smoothstep)."""
    t = np.linspace(0.0, 1.0, STEPS)
    s = t * t * (3.0 - 2.0 * t)
    xs = x0 + (x1 - x0) * t
    top = top0 + (top1 - top0) * s
    bot = bot0 + (bot1 - bot0) * s
    return [*xs, *xs[::-1], xs[0]], [*top, *bot[::-1], top[0]]


def _empty(message: str, dark: bool, height: int = 320):
    import plotly.graph_objects as go

    t = DARK if dark else LIGHT
    fig = go.Figure()
    fig.add_annotation(text=_esc(message), x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
                       font=dict(color=t["ink2"], size=14))
    fig.update_layout(template="none", height=height, paper_bgcolor=t["surface"], plot_bgcolor=t["surface"],
                      font=dict(family=font(), color=t["ink"]), xaxis=dict(visible=False), yaxis=dict(visible=False))
    return fig


def atlas_plotly(result: RollingResult, *, dark: bool = False, highlight: int | None = None, animate: bool = True):
    """The interactive atlas of ``result``; ``highlight`` is the index of the window shown first (default: the latest computed)."""
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    t = DARK if dark else LIGHT
    windows = result.windows
    n = len(windows)
    done = [i for i, w in enumerate(windows) if w.ok]
    if not done:
        reasons = sorted({w.error or "" for w in windows} - {""})
        return _empty(tr("No window could be computed: {reason}", reason=reasons[0]) if reasons else
                      tr("No window could be computed"), dark)
    s = _Series(result, dark)
    m = len(s.labels)
    long_only = bool((s.w[done] >= -1e-9).all())
    simplex = m == 3 and long_only and not s.folded
    rf = np.array([w.rf for w in windows], dtype=float)
    show_rf = float(np.nanmax(rf) - np.nanmin(rf)) > 1e-6
    sel = highlight if highlight is not None and 0 <= highlight < n else done[-1]
    leader = {i: int(np.argmax(s.w[i])) for i in done}
    conf = float(result.confidence)
    months = whole_months(result.settings.years)
    rtl = language().rtl

    lanes = ["river", "curves", "dsr", "pulse", *(["rf"] if show_rf else []), "coverage"]
    lane_px = {"river": 280, "curves": 200, "dsr": 118, "pulse": 104, "rf": 68, "coverage": 18 * m + 20}
    specs, titles = [], []
    for r, lane in enumerate(lanes):
        right = None
        if r == 0:
            right = {"type": "ternary" if simplex else "xy", "rowspan": 2}
        elif r == 2:
            right = {"type": "xy", "rowspan": len(lanes) - 2}
        specs.append([{"type": "xy"}, right])
    lane_titles = {
        "river": tr("Maximum-DSR mix per {n}-month window", n=months) if months is not None else
        tr("Maximum-DSR mix per {n}-year window", n=number(result.settings.years, "g")),
        "curves": tr("Each asset's weight, window by window (a gap where it has no prices)"),
        "dsr": tr("Deflated Sharpe ratio of that mix"),
        "pulse": tr("Change from the previous window: bought above zero, sold below"),
        "rf": tr("Risk-free rate: {source}", source=result.rf_source),
        "coverage": tr("Price history: filled where the asset covers the window"),
    }
    journey_title = tr("Path of the mix") if simplex else tr("Return against volatility")  # short: a narrow column
    for r, lane in enumerate(lanes):
        titles.append(lane_titles[lane])
        if r == 0:
            titles.append(journey_title)
        elif r == 2:
            titles.append(tr("Weights across windows"))
    plot_h = sum(lane_px[lane] for lane in lanes)
    spacing_px = 46
    height = plot_h + spacing_px * (len(lanes) - 1) + 78 + HEADER + 132
    fig = make_subplots(
        rows=len(lanes), cols=2, specs=specs, subplot_titles=titles, column_widths=[0.71, 0.29],
        row_heights=[lane_px[lane] for lane in lanes], horizontal_spacing=0.075,
        vertical_spacing=spacing_px / (plot_h + spacing_px * (len(lanes) - 1)),
    )
    row = {lane: r + 1 for r, lane in enumerate(lanes)}
    x_end = n - 1 + 0.5 + GUTTER
    labels = [tr(w.label) for w in windows]
    surface, ink, ink2, grid, axis = t["surface"], t["ink"], t["ink2"], t["grid"], t["axis"]
    hover_bg = dict(bgcolor=surface, bordercolor=axis, font=dict(color=ink, family=font(), size=12))

    # ---------------------------------------------------------------- river
    ribbon_alpha = 0.22 if dark else 0.24
    for j in range(m):
        xs: list = []
        ys: list = []
        for i in done:
            k = i + 1
            if k >= n or not windows[k].ok:
                continue
            if abs(s.w[i, j]) < TINY and abs(s.w[k, j]) < TINY:
                continue
            top0, bot0 = s.hi[i, j] - INSET, s.lo[i, j] + INSET
            top1, bot1 = s.hi[k, j] - INSET, s.lo[k, j] + INSET
            if top0 < bot0:
                top0 = bot0 = (s.hi[i, j] + s.lo[i, j]) / 2
            if top1 < bot1:
                top1 = bot1 = (s.hi[k, j] + s.lo[k, j]) / 2
            px, py = _ribbon(i + BAR / 2, k - BAR / 2, top0, top1, bot0, bot1)
            xs += [*px, None]
            ys += [*py, None]
        if xs:
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", fill="toself", fillcolor=_rgba(s.colors[j], ribbon_alpha),
                                     line=dict(width=0), hoverinfo="skip", showlegend=False, legendgroup=s.labels[j]),
                          row=1, col=1)
    failed = [i for i in range(n) if not windows[i].ok]
    fig.add_trace(go.Bar(
        x=failed or [None], y=[1.0] * len(failed) or [None], width=BAR, name=tr("Not computed"),
        marker=dict(color=surface, line=dict(color=axis, width=1),
                    pattern=dict(shape="/", fgcolor=axis, bgcolor=surface, size=7, solidity=0.18)),
        customdata=[[labels[i], _esc(tr(windows[i].error))] for i in failed],
        hovertemplate="<b>%{customdata[0]}</b><br>" + tr("Not computed: %{customdata[1]}") + "<extra></extra>",
        showlegend=bool(failed), legendrank=1000), row=1, col=1)
    for j in range(m):
        cd = [[labels[i], _verdict(windows[i]), _esc(s.names[j])] for i in done]
        fig.add_trace(go.Bar(
            x=done, y=s.w[done, j], width=BAR, name=s.labels[j], legendgroup=s.labels[j], legendrank=j,
            marker=dict(color=s.colors[j], line=dict(color=surface, width=1.5)), customdata=cd,
            hovertemplate=("<b>%{fullData.name}</b>" + language().dot + "%{customdata[0]}<br>%{customdata[2]}<br>" + tr("Weight %{y:.1%}")
                           + "<br>%{customdata[1]}<extra></extra>")), row=1, col=1)
    # direct labels right of the latest computed column, nudged apart
    last = done[-1]
    marks = sorted(((float((s.lo[last, j] + s.hi[last, j]) / 2), j) for j in range(m) if abs(s.w[last, j]) >= 0.03))
    y_min, y_max = float(s.lo[done].min()), float(max(1.0, s.hi[done].max()))
    placed = _spread([y for y, _ in marks], 0.07 * (y_max - y_min), y_max)
    for (y, j), yp in zip(marks, placed):
        fig.add_annotation(x=last + BAR / 2 + 0.25, y=yp, xref="x", yref="y", xanchor="left", showarrow=False,
                           text=_marked(s, last, j),
                           font=dict(size=11, color=ink))

    # ---------------------------------------------------------------- weight curves
    r = row["curves"]
    verdicts = [_verdict(w) if w.ok else "" for w in windows]
    for j in range(m):
        ys = [float(s.w[i, j]) if windows[i].ok and s.listed(windows[i], j) else None for i in range(n)]
        fig.add_trace(go.Scatter(
            x=list(range(n)), y=ys, mode="lines+markers", name=s.labels[j], legendgroup=s.labels[j], showlegend=False,
            connectgaps=False, line=dict(color=s.colors[j], width=2.2),
            marker=dict(size=6, color=s.colors[j], line=dict(color=surface, width=1.2)),
            customdata=[[labels[i], verdicts[i]] for i in range(n)],
            hovertemplate="<b>%{fullData.name}</b>" + language().dot + "%{customdata[0]}<br>" + tr("Weight %{y:.1%}")
            + "<br>%{customdata[1]}<extra></extra>"),
            row=r, col=1)
    curve_lo, curve_hi = min(0.0, float(s.w[done].min())), max(1.0, float(s.w[done].max()))
    marks = sorted((float(s.w[last, j]), j) for j in range(m) if s.listed(windows[last], j))
    for (y, j), yp in zip(marks, _spread([y for y, _ in marks], 0.12 * (curve_hi - curve_lo), curve_hi)):
        fig.add_annotation(x=last + 0.25, y=yp, xref=f"x{_axis(fig, r)}", yref=f"y{_axis(fig, r)}", xanchor="left",
                           showarrow=False, font=dict(size=11, color=ink), text=_marked(s, last, j))
    ring_curves = len(fig.data)
    fig.add_trace(_curve_cursor(go, s, windows, sel, ink), row=r, col=1)

    # ---------------------------------------------------------------- DSR lane
    r = row["dsr"]
    fig.add_trace(go.Scatter(x=[-0.6, n - 0.4], y=[conf, conf], mode="lines", line=dict(color=ink2, width=1, dash="dash"),
                             hoverinfo="skip", showlegend=False), row=r, col=1)
    stem_x, stem_y = [], []
    for i in done:
        stem_x += [i, i, None]
        stem_y += [0.0, windows[i].dsr, None]
    fig.add_trace(go.Scatter(x=stem_x, y=stem_y, mode="lines", line=dict(color=axis, width=2), hoverinfo="skip",
                             showlegend=False), row=r, col=1)
    for passed in (True, False):
        idx = [i for i in done if bool(windows[i].passes) == passed]
        if not idx:
            continue
        cd = []
        for i in idx:
            w = windows[i]
            cd.append([labels[i], _verdict(w), _num(w.sharpe), _num(w.sr0), tr(probability(w.psr0)),
                       tr(number(w.rf, ".2%")), tr(number(w.observations, ",")), _esc(s.labels[leader[i]])])
        fig.add_trace(go.Scatter(
            x=idx, y=[windows[i].dsr for i in idx], mode="markers", showlegend=False, customdata=cd,
            marker=dict(size=12 if passed else 11, symbol="circle" if passed else "circle-open",
                        color=[s.colors[leader[i]] for i in idx], line=dict(color=surface if passed else None, width=2 if passed else 2.4)),
            hovertemplate="<br>".join([
                "<b>%{customdata[0]}</b>" + language().dot + "%{customdata[1]}",
                tr("Realised Sharpe %{customdata[2]} a year; luck alone reaches %{customdata[3]}"),
                tr("PSR(0) %{customdata[4]} · largest holding %{customdata[7]}"),
                tr("Risk-free %{customdata[5]} · %{customdata[6]} returns")]) + "<extra></extra>"), row=r, col=1)
    for rank, (name, symbol) in enumerate(((tr("Passes at {confidence}", confidence=number(conf, ".0%")), "circle"),
                                           (tr("Does not pass"), "circle-open"))):
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=name, legendrank=500 + rank,
                                 marker=dict(size=10, symbol=symbol, color=ink2, line=dict(width=2, color=ink2 if symbol.endswith("open") else surface))),
                      row=r, col=1)
    fig.add_annotation(x=n - 0.4, y=conf, xref=f"x{_axis(fig, r)}", yref=f"y{_axis(fig, r)}", xanchor="left", yanchor="middle",
                       showarrow=False, text=tr("{confidence} confidence", confidence=number(conf, ".0%")),
                       font=dict(size=11, color=ink2))
    ring_dsr = len(fig.data)
    fig.add_trace(_dsr_ring(go, windows, sel, ink), row=r, col=1)

    # ---------------------------------------------------------------- rebalancing pulse
    r = row["pulse"]
    turnover = result.turnover()
    prev_of: dict[int, int] = {}
    for a, b in zip(done, done[1:]):
        prev_of[b] = a
    moves = [i for i in done if i in prev_of]
    top_change = 0.0
    for j in range(m):
        d = [float(s.w[i, j] - s.w[prev_of[i], j]) for i in moves]
        cd = [[labels[i], labels[prev_of[i]], tr(number(turnover[i], ".0%"))] for i in moves]
        fig.add_trace(go.Bar(x=moves, y=d, width=BAR, showlegend=False, legendgroup=s.labels[j], name=s.labels[j],
                             marker=dict(color=s.colors[j], line=dict(color=surface, width=1)), customdata=cd,
                             hovertemplate="<br>".join([
                                 "<b>%{fullData.name}</b> %{y:+.1%}", tr("%{customdata[0]} against %{customdata[1]}"),
                                 tr("Change in the whole mix %{customdata[2]}")]) + "<extra></extra>"), row=r, col=1)
    if moves:
        ups = [sum(max(0.0, s.w[i, j] - s.w[prev_of[i], j]) for j in range(m)) for i in moves]
        downs = [sum(max(0.0, s.w[prev_of[i], j] - s.w[i, j]) for j in range(m)) for i in moves]
        top_change = max(max(ups), max(downs), 0.05)
        big = moves[int(np.argmax(ups))]
        fig.add_annotation(x=big, y=max(ups), xref=f"x{_axis(fig, r)}", yref=f"y{_axis(fig, r)}", yanchor="bottom",
                           showarrow=False, text=tr("{share} changed", share=number(turnover[big], ".0%")),
                           font=dict(size=11, color=ink2))
        avg = float(np.mean([turnover[i] for i in moves]))
        fig.add_annotation(x=n - 0.4, y=0, xref=f"x{_axis(fig, r)}", yref=f"y{_axis(fig, r)}", xanchor="left",
                           showarrow=False, text=tr("average {share}", share=number(avg, ".0%")),
                           font=dict(size=11, color=ink2))
    pulse_range = [-top_change * 1.25, top_change * 1.35]

    # ---------------------------------------------------------------- risk-free rate
    if show_rf:
        r = row["rf"]
        fig.add_trace(go.Scatter(x=list(range(n)), y=rf, mode="lines+markers", line=dict(color=ink2, width=1.5),
                                 marker=dict(size=4, color=ink2), fill="tozeroy", fillcolor=_rgba(ink2, 0.12),
                                 customdata=labels, showlegend=False,
                                 hovertemplate="<b>%{customdata}</b><br>" + tr("Risk-free rate %{y:.2%}")
                                 + "<extra></extra>"), row=r, col=1)

    # ---------------------------------------------------------------- coverage strip
    r = row["coverage"]
    for listed in (True, False):
        xs, ys, colors, cd = [], [], [], []
        for i, w in enumerate(windows):
            for j in range(m):
                if s.listed(w, j) != listed:
                    continue
                xs.append(i)
                ys.append(s.labels[j])
                colors.append(s.colors[j] if listed else axis)
                why = [msg("{asset}: {reason}", asset=k, reason=w.missing[k]) for k in s.members[j] if k in w.missing]
                cd.append([labels[i], tr("listed") if listed else
                           _esc(tr("not listed ({reasons})", reasons=listing(why, "; "))) if why else tr("not listed")])
        if xs:
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", showlegend=False, customdata=cd,
                                     marker=dict(size=8 if listed else 7, symbol="circle" if listed else "circle-open",
                                                 color=colors, line=dict(width=1.6 if not listed else 0)),
                                     hovertemplate="<b>%{y}</b>" + language().dot + "%{customdata[0]}<br>%{customdata[1]}<extra></extra>"),
                          row=r, col=1)

    # ---------------------------------------------------------------- journey
    ramp = TIME_DARK if dark else TIME_LIGHT
    when = {i: _mix(ramp[0], ramp[1], i / max(n - 1, 1)) for i in range(n)}
    sizes = [8 + 14 * _finite(windows[i].dsr) for i in done]
    symbols = ["circle" if windows[i].passes else "circle-open" for i in done]
    hover = ["<br>".join([f"<b>{labels[i]}</b>", _weights_text(s.labels, s.w[i]), _verdict(windows[i]),
                          tr("Return {mu} · volatility {vol}", mu=number(windows[i].expected_return, ".1%"),
                             vol=number(windows[i].volatility, ".1%"))]) for i in done]
    ends = [done[0], done[-1]] if len(done) > 1 else [done[0]]
    segments = [(i, i + 1) for i in done if i + 1 < n and windows[i + 1].ok]
    width = {k: 1.0 + 2.6 * k / max(n - 1, 1) for k in range(n)}  # the path thickens towards the latest window
    if simplex:
        flat = {i: (float(s.w[i, 2] + s.w[i, 0] / 2), float(s.w[i, 0] * 0.866)) for i in done}  # B at (0,0), C at (1,0)

        def place(i: int) -> str:
            dx, dy = flat[i][0] - 0.5, flat[i][1] - 0.2887  # away from the triangle's centre...
            if float(np.max(s.w[i])) >= 0.85:  # ...but towards it next to a corner, whose title sits outside
                dx, dy = -dx, -dy
            vert = "top" if dy > 0 else "bottom"
            return f"{vert} {'right' if dx > 0.08 else 'left' if dx < -0.08 else 'center'}"

        for i, k in segments:
            fig.add_trace(go.Scatterternary(a=s.w[[i, k], 0], b=s.w[[i, k], 1], c=s.w[[i, k], 2], mode="lines",
                                            line=dict(color=when[k], width=width[k]), hoverinfo="skip", showlegend=False),
                          row=1, col=2)
        fig.add_trace(go.Scatterternary(
            a=s.w[done, 0], b=s.w[done, 1], c=s.w[done, 2], mode="markers", showlegend=False, text=hover,
            hovertemplate="%{text}<extra></extra>",
            marker=dict(size=sizes, symbol=symbols, color=[when[i] for i in done], line=dict(width=1.8, color=surface))),
            row=1, col=2)
        fig.add_trace(go.Scatterternary(
            a=s.w[ends, 0], b=s.w[ends, 1], c=s.w[ends, 2], mode="text", text=[labels[i] for i in ends],
            textposition=[place(i) for i in ends], textfont=dict(size=11, color=ink2), hoverinfo="skip", showlegend=False,
            cliponaxis=False),
            row=1, col=2)
        ring_journey = len(fig.data)
        fig.add_trace(_journey_ring(go, s, windows, sel, ink, simplex=True), row=1, col=2)
        axis_style = dict(tickmode="array", tickvals=[0.25, 0.5, 0.75], showticklabels=False, gridcolor=grid,
                          linecolor=axis, showgrid=True, ticks="", min=0)
        corner = {j: dict(text=f"<span style='color:{s.colors[j]}'>■</span> {_esc(s.labels[j])}",
                          font=dict(size=12, color=ink)) for j in range(3)}
        fig.update_layout(ternary=dict(sum=1, bgcolor=surface, aaxis=dict(title=corner[0], **axis_style),
                                       baxis=dict(title=corner[1], **axis_style), caxis=dict(title=corner[2], **axis_style)))
    else:
        for i, k in segments:
            fig.add_trace(go.Scatter(x=[windows[i].volatility, windows[k].volatility],
                                     y=[windows[i].expected_return, windows[k].expected_return], mode="lines",
                                     line=dict(color=when[k], width=width[k]), hoverinfo="skip", showlegend=False), row=1, col=2)
        fig.add_trace(go.Scatter(x=[windows[i].volatility for i in done], y=[windows[i].expected_return for i in done],
                                 mode="markers", showlegend=False, text=hover, hovertemplate="%{text}<extra></extra>",
                                 marker=dict(size=sizes, symbol=symbols, color=[when[i] for i in done],
                                             line=dict(width=1.8, color=surface))), row=1, col=2)
        cx = float(np.mean([windows[i].volatility for i in done]))
        cy = float(np.mean([windows[i].expected_return for i in done]))

        def away(i: int) -> str:
            w = windows[i]
            return f"{'top' if w.expected_return >= cy else 'bottom'} {'right' if w.volatility >= cx else 'left'}"

        fig.add_trace(go.Scatter(x=[windows[i].volatility for i in ends], y=[windows[i].expected_return for i in ends],
                                 mode="text", text=[labels[i] for i in ends], hoverinfo="skip", showlegend=False,
                                 textposition=[away(i) for i in ends], textfont=dict(size=11, color=ink2),
                                 cliponaxis=False), row=1, col=2)
        ring_journey = len(fig.data)
        fig.add_trace(_journey_ring(go, s, windows, sel, ink, simplex=False), row=1, col=2)
        # no axis titles: the subplot title names both axes, and the x title would run into the board's title
        fig.update_xaxes(tickformat=".0%", nticks=5, row=1, col=2)
        fig.update_yaxes(tickformat=".0%", nticks=6, row=1, col=2)

    # ---------------------------------------------------------------- weight board
    values = s.w[done]
    avg = values.mean(axis=0)
    led = np.bincount([leader[i] for i in done], minlength=m)
    for j in range(m):
        v = values[:, j]
        q1, q3 = np.percentile(v, [25, 75])
        label = s.labels[j]
        fig.add_trace(go.Scatter(x=[v.min(), v.max()], y=[label, label], mode="lines", hoverinfo="skip", showlegend=False,
                                 line=dict(color=_rgba(s.colors[j], 0.45), width=1.5)), row=3, col=2)
        fig.add_trace(go.Scatter(x=[q1, q3], y=[label, label], mode="lines", hoverinfo="skip", showlegend=False,
                                 line=dict(color=_rgba(s.colors[j], 0.30), width=12)), row=3, col=2)
        fig.add_trace(go.Scatter(
            x=v, y=[label] * len(v), mode="markers", showlegend=False, customdata=[labels[i] for i in done],
            marker=dict(symbol="line-ns", size=13, color=_rgba(s.colors[j], 0.75), line=dict(width=1.6, color=_rgba(s.colors[j], 0.75))),
            hovertemplate=f"<b>{_esc(label)}</b>{language().dot}%{{customdata}}<br>" + tr("Weight %{x:.1%}") + "<extra></extra>"), row=3, col=2)
        fig.add_trace(go.Scatter(
            x=[avg[j]], y=[label], mode="markers", showlegend=False,
            marker=dict(size=13, color=s.colors[j], line=dict(color=surface, width=2)),
            hovertemplate="<br>".join([
                f"<b>{_esc(label)}</b>{language().dot}{_esc(s.names[j])}", tr("Average weight %{x:.1%}"),
                tr("Middle half {low} to {high} · range {least} to {most}", low=number(q1, ".0%"),
                   high=number(q3, ".0%"), least=number(v.min(), ".0%"), most=number(v.max(), ".0%")),
                tr("Largest holding in {led} of {n} windows", led=int(led[j]), n=len(done))]) + "<extra></extra>"),
            row=3, col=2)
    board_ticks = [f"<b>{_esc(lab)}</b><br><span style='font-size:10px;color:{ink2}'>"
                   + tr("avg {weight} · led {n}", weight=number(a, ".0%"), n=int(c)) + "</span>"
                   for lab, a, c in zip(s.labels, avg, led)]
    ring_board = len(fig.data)
    fig.add_trace(_board_cursor(go, s, windows, sel, ink), row=3, col=2)

    # ---------------------------------------------------------------- axes and layout
    axis_common = dict(gridcolor=grid, linecolor=axis, zeroline=False, tickfont=dict(size=10, color=ink2),
                       showline=False)
    fig.update_xaxes(**axis_common)
    fig.update_yaxes(**axis_common)
    widest = max(len(line) for w in windows for line in _tick(w).split("<br>"))
    every = max(1, math.ceil(n * (widest * 6.2 + 12) / 720))  # about 720 px for the time axis
    ticks = [i for i in range(n) if (n - 1 - i) % every == 0]
    for lane in lanes:
        rr = row[lane]
        fig.update_xaxes(range=[-0.6, x_end], showgrid=False, showticklabels=lane == "coverage", tickmode="array",
                         tickvals=ticks, ticktext=[_tick(windows[i]) for i in ticks], ticks="", tickangle=0, row=rr, col=1,
                         tickfont=dict(size=9.5, color=ink2),
                         **({} if rr == 1 else {"matches": "x"}))
    fig.update_yaxes(range=[min(0.0, y_min - 0.02), y_max + 0.02], tickformat=".0%", tickvals=[0, 0.25, 0.5, 0.75, 1.0],
                     row=row["river"], col=1)
    fig.update_yaxes(range=[curve_lo - 0.05, curve_hi + 0.06], tickformat=".0%", tickvals=[0, 0.25, 0.5, 0.75, 1.0],
                     row=row["curves"], col=1)
    fig.update_yaxes(range=[0, 1.06], tickformat=".0%", tickvals=[0, 0.5, 1.0], row=row["dsr"], col=1)
    fig.update_yaxes(range=pulse_range, tickformat=".0%", zeroline=True, zerolinecolor=axis, zerolinewidth=1,
                     nticks=4, row=row["pulse"], col=1)
    if show_rf:
        fig.update_yaxes(range=[0, float(np.nanmax(rf)) * 1.25 + 1e-4], tickformat=".0%", nticks=3, row=row["rf"], col=1)
    fig.update_yaxes(type="category", categoryorder="array", categoryarray=s.labels, showgrid=False,
                     tickfont=dict(size=10, color=ink2), row=row["coverage"], col=1)
    lo_w, hi_w = float(min(0.0, values.min())), float(max(1.0, values.max()))
    fig.update_xaxes(range=[lo_w - 0.04, hi_w + 0.04], tickformat=".0%", tickvals=[0, 0.5, 1.0], row=3, col=2)
    fig.update_yaxes(type="category", categoryorder="array", categoryarray=s.labels, showgrid=False, tickmode="array",
                     tickvals=s.labels, ticktext=board_ticks, tickfont=dict(size=11, color=ink), row=3, col=2)

    # subplot titles: where a line of text starts, ink
    for a in fig.layout.annotations:
        if a.text in titles:
            a.update(font=dict(size=12.5, color=ink), xanchor="right" if rtl else "left", x=_title_x(fig, a)[rtl])
            if a.text in (titles[0], journey_title):  # the top row's titles sit above the readout line
                a.update(yshift=HEADER)

    if simplex:  # room for the corner titles, once the subplot title has its place
        dx = fig.layout.ternary.domain.x
        fig.layout.ternary.domain.x = [dx[0] + 0.035, dx[1] - 0.04]
    river_y = fig.layout.yaxis.domain
    bottom_y = getattr(fig.layout, f"yaxis{_axis(fig, row['coverage'])}").domain
    static = list(fig.layout.annotations)
    fig.update_layout(
        template="none", height=height, font=dict(family=font(), color=ink, size=12), barmode="relative", bargap=0,
        paper_bgcolor=surface, plot_bgcolor=surface, hovermode="closest", hoverlabel=hover_bg,
        margin=dict(l=58, r=24, t=78 + HEADER, b=132),
        legend=dict(orientation="h", x=0, xanchor="left", y=1 + (34 + HEADER) / plot_h, yanchor="bottom", traceorder="normal",
                    itemclick=False, itemdoubleclick=False, font=dict(size=11, color=ink2)),
        shapes=[_band(sel, bottom_y[0], river_y[1], ink)],
        annotations=static + [_readout(s, windows, sel, ink, ink2)],
    )
    if animate and n > 1:
        frames = []
        for i in range(n):
            frames.append(go.Frame(
                name=str(i), traces=[ring_curves, ring_dsr, ring_journey, ring_board],
                data=[_curve_cursor(go, s, windows, i, ink), _dsr_ring(go, windows, i, ink),
                      _journey_ring(go, s, windows, i, ink, simplex=simplex), _board_cursor(go, s, windows, i, ink)],
                layout=dict(shapes=[_band(i, bottom_y[0], river_y[1], ink)],
                            annotations=static + [_readout(s, windows, i, ink, ink2)])))
        fig.frames = frames
        x0 = fig.layout.xaxis.domain[0]
        x1 = fig.layout.xaxis.domain[1]
        step = dict(frame=dict(duration=0, redraw=True), mode="immediate", transition=dict(duration=0))
        fig.update_layout(
            updatemenus=[dict(
                type="buttons", direction="left", showactive=False, x=x0, y=0, xanchor="left", yanchor="top",
                pad=dict(t=56, r=8), bgcolor=surface, bordercolor=axis, font=dict(size=11, color=ink),
                buttons=[dict(label=tr("▶ Play"), method="animate",
                              args=[None, dict(frame=dict(duration=850, redraw=True), transition=dict(duration=0),
                                               mode="immediate", fromcurrent=False)]),
                         dict(label="❚❚", method="animate", args=[[None], dict(frame=dict(duration=0, redraw=False),
                                                                             mode="immediate")])])],
            sliders=[dict(
                active=sel, x=x0 + 0.105, len=(x1 - x0) - 0.105, y=0, yanchor="top", pad=dict(t=50, b=0),
                currentvalue=dict(visible=False), ticklen=3, tickwidth=1, tickcolor=axis, bgcolor=grid,
                activebgcolor=ink2, bordercolor=axis, borderwidth=0, font=dict(size=1, color=surface), minorticklen=0,
                steps=[dict(method="animate", label="", args=[[str(i)], step]) for i in range(n)])],
        )
    return fig


def _axis(fig, row: int, col: int = 1) -> str:
    """The suffix of the x/y axis names of a subplot ('' for the first)."""
    name = fig.get_subplot(row, col).xaxis.plotly_name  # xaxis, xaxis2, ...
    return name[len("xaxis"):]


def _title_x(fig, annotation) -> tuple[float, float]:
    """The edges of the subplot whose title ``annotation`` is (titles start centred over their subplot)."""
    layout = fig.layout
    keys = layout.to_plotly_json()
    domains = [getattr(layout, k).domain for k in keys if k.startswith("xaxis")]
    if "ternary" in keys:
        domains.append(layout.ternary.domain.x)
    best, dist = (annotation.x, annotation.x), 1e9
    for d in domains:
        if d is None:
            continue
        gap = abs((d[0] + d[1]) / 2 - annotation.x)
        if gap < dist:
            best, dist = (d[0], d[1]), gap
    return best


def _marked(s: _Series, i: int, j: int) -> str:
    """The label of one asset beside its mark: a square in its colour, its name and its weight."""
    return f"<span style='color:{s.colors[j]}'>■</span> {_esc(s.labels[j])} {tr(number(s.w[i, j], '.0%'))}"


def _band(i: int, y0: float, y1: float, ink: str) -> dict:
    return dict(type="rect", xref="x", yref="paper", x0=i - 0.5, x1=i + 0.5, y0=y0 - 0.006, y1=y1 + 0.004,
                fillcolor=_rgba(ink, 0.06), line=dict(width=0), layer="below")


def _readout(s: _Series, windows: Sequence[WindowResult], i: int, ink: str, ink2: str) -> dict:
    w = windows[i]
    label = _esc(tr(w.label))
    if w.ok:
        gap = "   –   " if language().native_digits else "   ·   "
        text = f"<b>{label}</b>   {_weights_text(s.labels, s.w[i])}{gap}{_verdict(w)}"
    else:
        text = f"<b>{label}</b>   {_esc(tr('not computed: {reason}', reason=w.error))}"
    # its own line under the river's title, so it never runs into the title on a narrow screen
    rtl = language().rtl
    return dict(text=text, xref="x domain", yref="y domain", x=int(rtl), y=1.0, xanchor="right" if rtl else "left", yanchor="bottom",
                yshift=4, showarrow=False, font=dict(size=12, color=ink), name="readout")


def _dsr_ring(go, windows: Sequence[WindowResult], i: int, ink: str):
    w = windows[i]
    y = [w.dsr] if w.ok else [None]
    return go.Scatter(x=[i], y=y, mode="markers", hoverinfo="skip", showlegend=False,
                      marker=dict(size=22, symbol="circle-open", color=ink, line=dict(width=1.6)))


def _curve_cursor(go, s: _Series, windows: Sequence[WindowResult], i: int, ink: str):
    """Rings on every asset's curve at the highlighted window."""
    w = windows[i]
    ys = [float(s.w[i, j]) if w.ok and s.listed(w, j) else None for j in range(len(s.labels))]
    return go.Scatter(x=[i] * len(ys), y=ys, mode="markers", hoverinfo="skip", showlegend=False,
                      marker=dict(size=13, symbol="circle-open", color=ink, line=dict(width=1.6)))


def _board_cursor(go, s: _Series, windows: Sequence[WindowResult], i: int, ink: str):
    """The highlighted window's weight on each row of the weight board: a short ink bar."""
    ok = windows[i].ok
    return go.Scatter(x=[float(v) for v in s.w[i]] if ok else [None] * len(s.labels), y=s.labels, mode="markers",
                      hoverinfo="skip", showlegend=False,
                      marker=dict(symbol="line-ns", size=22, color=ink, line=dict(width=2.6, color=ink)))


def _journey_ring(go, s: _Series, windows: Sequence[WindowResult], i: int, ink: str, *, simplex: bool):
    w = windows[i]
    marker = dict(size=26, symbol="circle-open", color=ink, line=dict(width=1.6))
    if simplex:
        a, b, c = (s.w[i] if w.ok else (None, None, None))
        return go.Scatterternary(a=[a], b=[b], c=[c], mode="markers", hoverinfo="skip", showlegend=False, marker=marker)
    return go.Scatter(x=[w.volatility if w.ok else None], y=[w.expected_return if w.ok else None], mode="markers",
                      hoverinfo="skip", showlegend=False, marker=marker)


# --------------------------------------------------------------------------- standalone page


def atlas_html(result: RollingResult, *, title: str | None = None, plotlyjs: str = "embed") -> str:
    """A self-contained HTML page: the atlas in light and dark, the summary and every window as a table."""
    import plotly.offline as po

    def div(dark: bool) -> str:
        fig = set_chart(atlas_plotly(result, dark=dark))
        # auto_play off: Plotly would otherwise start the animation on load, without redrawing the bars
        return fig.to_html(full_html=False, include_plotlyjs=False, div_id=f"atlas-{'dark' if dark else 'light'}",
                           config=chart_config(CONFIG), auto_play=False)

    lib = (f'<script src="https://cdn.plot.ly/plotly-{po.get_plotlyjs_version()}.min.js" charset="utf-8"></script>'
           if plotlyjs == "cdn" else f"<script>{po.get_plotlyjs()}</script>")
    s = result.settings
    title = title or tr("Maximum-DSR portfolio through time")
    rows = []
    turnover = result.turnover()
    for w, ch in zip(result.windows, turnover):
        weights = dotted(f"{_esc(k)} {tr(number(w.weights.get(k, 0.0), '.1%'))}" for k in result.assets
                             if abs(w.weights.get(k, 0.0)) >= TINY) if w.ok else _esc(tr(w.error))
        passes = tr("yes") if w.passes else tr("no")
        rows.append(
            f"<tr><td>{_esc(tr(w.label))}</td><td class='l'>{weights}</td>"
            f"<td>{tr(probability(w.dsr)) if w.ok else ''}</td><td>{passes if w.ok else ''}</td>"
            f"<td>{_num(w.sharpe) if w.ok else ''}</td><td>{_num(w.sr0) if w.ok else ''}</td>"
            f"<td>{tr(number(w.rf, '.2%'))}</td><td>{'' if ch is None else tr(number(ch, '.0%'))}</td>"
            f"<td class='l'>{_esc(tr(listing(w.missing)))}</td></tr>")
    warn = "".join(f"<li>{_esc(tr(x))}</li>" for x in result.warnings)
    sub = _esc(tr("{assets}. {years}-year windows, {step} year apart, back {depth} years; risk-free rate: {source}. "
                  "{summary}.", assets=listing(result.assets), years=number(s.years, "g"), step=number(s.step, "g"),
                  depth=number(s.depth, "g"), source=result.rf_source, summary=result.summary()))
    heads = "".join(f'<th{side}>{x}</th>' for x, side in (
        (tr("Window"), ""), (tr("Weights"), ' class="l"'), (tr("DSR"), ""), (tr("Passes"), ""), (tr("Sharpe"), ""),
        (tr("Luck alone"), ""), (tr("Risk-free"), ""), (tr("Change"), ""), (tr("Not listed"), ' class="l"')))
    style = _CSS + """
.only-dark { display:none; }
@media (prefers-color-scheme: dark) { :root:where(:not([data-theme="light"])) .only-dark { display:block; }
  :root:where(:not([data-theme="light"])) .only-light { display:none; } }
:root[data-theme="dark"] .only-dark { display:block; } :root[data-theme="dark"] .only-light { display:none; }
:root[data-theme="light"] .only-dark { display:none; } :root[data-theme="light"] .only-light { display:block; }
"""
    note = tr("Each window's weights are the best mix in hindsight over that window, not a forecast. A filled DSR "
              "head means the mix's Sharpe ratio beats what the same search reaches on luck alone, at the stated "
              "confidence.")
    return f"""{page_head(title, style, lib)}
<p class="sub">{sub}</p>{explain_note()}
<div class="card only-light">{div(False)}</div>
<div class="card only-dark">{div(True)}</div>
<p class="note">{note}</p>
{f'<h2>{tr("Warnings")}</h2><ul class="warn">{warn}</ul>' if warn else ''}
<h2>{tr("Every window")}</h2>
<div class="card scroll"><table><tr>{heads}</tr>
{''.join(rows)}</table></div>
<footer>{tr("Made with efrontier. Returns and Sharpe ratios are annualised; the DSR is a probability.")}</footer>
</main>
<script>
function efrontierSetTheme(mode) {{
  const root = document.documentElement;
  if (mode === 'auto') root.removeAttribute('data-theme'); else root.setAttribute('data-theme', mode);
  document.getElementById('theme-label').textContent = (window.efrontierThemes || {{}})[mode] || mode;
  for (const id of ['atlas-light', 'atlas-dark']) {{
    const el = document.getElementById(id);
    if (el && el.offsetParent !== null && window.Plotly) Plotly.Plots.resize(el);
  }}
}}
window.addEventListener('load', () => efrontierSetTheme('auto'));
</script>
{glossary.script(page="through_time")}</body></html>"""
