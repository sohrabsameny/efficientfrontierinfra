"""Tables and charts of the web app, for languages in either direction.

Streamlit draws its tables on a canvas that begins at the left edge and writes 0 to 9. That suits English and
Chinese. For Arabic and Persian ``show_table`` writes an HTML table instead, from the same column settings: it begins at
the right edge, keeps the first column in place while the rest scrolls, and writes numbers in the language's digits.
``page.js`` sorts it by the heading that is clicked. A table for typing (``edit_table``) or for choosing a row stays
Streamlit's own, with its columns in the order of the language. ``show_chart`` gives a chart the fonts, the digits and the
button names of the language.
"""

from __future__ import annotations

import html
import math
import re
from datetime import date

import pandas as pd
import streamlit as st

from efrontier.glossary import glossary, tip
from efrontier.i18n import Number, day, language, number, plain, right_to_left, shown, tr
from efrontier.typography import chart_config, set_chart


def show_chart(fig, *, config: dict | None = None, where=st, **more):
    """A Plotly chart, in place of ``st.plotly_chart``. ``where`` is the column or container it goes into."""
    return where.plotly_chart(set_chart(fig), config=chart_config(config), **more)


def _in_language(frame: pd.DataFrame) -> pd.DataFrame:
    """The frame with its words in the language in use; numbers stay numbers."""
    out = frame.copy()
    for c in out.columns:
        if out[c].dtype == object or pd.api.types.is_string_dtype(out[c].dtype):
            out[c] = [shown(v) if isinstance(v, str) else v for v in out[c]]
    return out


def show_table(frame: pd.DataFrame, *, column_config: dict, alt: str, hide_index: bool | None = True, **more):
    """A table to read, in place of ``st.dataframe``."""
    rtl = language().rtl
    for c, cfg in column_config.items():
        percent = ((cfg or {}).get("type_config") or {}).get("format") == "percent"
        if percent and c in frame and pd.api.types.is_float_dtype(frame[c]):
            frame = frame.assign(**{c: frame[c].mask(frame[c].abs() < 0.00005, 0.0)})  # -0.00001% would read as -0%
    if language().code != "en":
        frame = _in_language(frame)
    if rtl and "on_select" not in more:
        st.html(_html(frame, column_config, alt, not hide_index))
        return None
    if rtl:
        more["column_order"] = _from_the_right(frame, column_config)
    return st.dataframe(frame, hide_index=hide_index, column_config=column_config, alt=alt, **more)


def edit_table(frame: pd.DataFrame, *, column_config: dict, **more):
    """A table to type in, in place of ``st.data_editor``."""
    if not language().rtl:
        return st.data_editor(frame, column_config=column_config, **more)
    named = not isinstance(frame.index, pd.RangeIndex) and not more.get("hide_index")
    if named:  # the names of the rows stand at the left edge unless they are a column of their own
        frame = frame.rename_axis(" ").reset_index()
        column_config = {" ": st.column_config.TextColumn("", disabled=True, help=tip("asset")), **column_config}
        more["hide_index"] = True
    more["column_order"] = _from_the_right(frame, column_config)
    out = st.data_editor(frame, column_config=column_config, **more)
    return out.set_index(" ").rename_axis(None) if named else out


def _from_the_right(frame: pd.DataFrame, column_config: dict) -> list:
    """The order of the columns, and what else makes a table on a canvas run from right to left."""
    for cfg in filter(None, column_config.values()):
        cfg["alignment"] = "right"
        if cfg.get("pinned"):  # a pinned column always stands at the left
            cfg["pinned"] = False
        if cfg.get("label"):
            cfg["label"] = right_to_left(cfg["label"])  # the canvas writes from left to right
    return [c for c in reversed(frame.columns) if column_config.get(c, {}) is not None]


# --------------------------------------------------------------------------- HTML


def _html(frame: pd.DataFrame, column_config: dict, alt: str, index: bool) -> str:
    if index:
        frame = frame.rename_axis("").reset_index()
    heads, columns = [], []
    for c in frame.columns:
        cfg = column_config.get(c, {})
        if cfg is None:  # hidden
            continue
        cfg, kind = dict(cfg), (dict(cfg).get("type_config") or {})
        label = str(cfg.get("label") if cfg.get("label") is not None else c)
        columns.append([_cell(v, kind) for v in frame[c]])
        entry, note = _tooltip(cfg.get("help") or "")
        marks = "".join(f" data-{k}={_quoted(v)}" for k, v in (("entry", entry), ("note", note)) if v)
        heads.append(f'<th scope="col"{marks}>{html.escape(label)}</th>')
    rows = "".join("<tr>" + "".join(cells) + "</tr>" for cells in zip(*columns))
    return (f'<div class="efrontier-table" tabindex="0"><table aria-label={_quoted(alt)}><thead><tr>'
            f'{"".join(heads)}</tr></thead><tbody>{rows}</tbody></table></div>')


def _quoted(text: str) -> str:
    return '"' + html.escape(text, quote=True) + '"'


def _tooltip(text: str) -> tuple[str, str]:
    """The glossary entry that a tooltip comes from, and its line about the numbers at hand, for the card of ``hover.js``."""
    m = re.match(r"\*\*([^\n]+)\*\*\n\n(?:\*(?!\*)(.+?)\*\n\n)?", text)
    if not m:
        return "", ""
    entry = next((e.id for e in glossary().values() if e.title == m.group(1) and e.paragraphs[0] in text), "")
    return entry, m.group(2) or ""


def _cell(value, kind: dict) -> str:
    """One cell. ``data-v`` is the plain value, for sorting."""
    if value is None or value is pd.NA or (isinstance(value, float) and math.isnan(value)):
        return "<td>–</td>"
    if kind.get("type") == "checkbox" or isinstance(value, bool):
        return f'<td data-v="{int(bool(value))}">{"✓" if value else "–"}</td>'
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        value = date.fromisoformat(value)
    if isinstance(value, date):  # a pandas time stamp too
        return f'<td data-v="{value.toordinal()}">{tr(day(value))}</td>'
    if isinstance(value, str):
        return f"<td>{html.escape(value)}</td>"
    try:
        x = float(value)
    except (TypeError, ValueError):
        return f"<td>{html.escape(str(value))}</td>"
    text = tr(formatted(x, kind.get("format")))
    if kind.get("type") == "progress":
        lo, hi = kind.get("min_value") or 0.0, kind.get("max_value") or 1.0
        share = min(max((x - lo) / ((hi - lo) or 1.0), 0.0), 1.0)
        return (f'<td data-v="{x}"><span class="efrontier-bar"><span style="width:{share:.1%}"></span></span> '
                f"{text}</td>")
    return f'<td data-v="{x}">{text}</td>'


def formatted(x: float, form: str | None) -> Number:
    """A number in one of Streamlit's column formats, written the English way."""
    if form == "percent":
        return number(x if abs(x) >= 0.00005 else 0.0, ".2%")
    if form == "localized":
        return number(round(x, 3), ",.10g")
    if form and "%" in form:
        return Number(form % (int(x) if "%d" in form else x))
    return number(int(x) if x == int(x) else round(x, 4), "")


def plain_text(cell: str) -> str:
    """What a reader sees in a piece of the HTML, for tests."""
    return plain(html.unescape(re.sub(r"<[^>]+>", "", cell))).strip()
