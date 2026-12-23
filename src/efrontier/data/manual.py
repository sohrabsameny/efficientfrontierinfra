"""Your own data: price or return series from CSV, Excel, pasted text or a table.

Use this for anything the market-data sources do not cover: a private fund, an unlisted
company, a model portfolio, a property index, or prices you already have. The flow is

    read_table(...)   ->  a raw table from a file, bytes, text or a DataFrame
    parse_series(...) ->  a clean, dated price series (returns become a price index from 100)
    ManualStore       ->  storage, one CSV per asset key (on disk, or in memory for web sessions)
    ManualSource      ->  the "manual" data source the pipeline reads from

Dates: ISO dates (2024-01-31) are safest. With day/month orders such as 01/02/2024 the order is
detected from the data when possible; pass ``dayfirst`` to decide explicitly.
Numbers: decimal points or decimal commas, thousands separators, currency signs, % signs and
accounting negatives such as (1.5) are understood.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..errors import DataUnavailableError, InputError
from ..frequency import PERIODS_PER_YEAR, WORDS, detect_frequency, resample_rule
from ..i18n import Text, day, language, listing, msg, number, reason, tr
from .base import DataSource, PriceSeries, normalise_prices
from .cache import _atomic_write

VALUE_KINDS = ("prices", "returns_pct", "returns")
KIND_LABELS = {"prices": msg("prices or index levels"), "returns_pct": msg("returns in percent"),
               "returns": msg("returns as decimals")}
#: Column names that say what a column holds, in the languages of the web app, best first.
DATE_NAMES = ("date", "datetime", "time", "timestamp", "period", "month", "day", "as_of", "asof",
              "التاريخ", "تاريخ", "تاریخ", "日期", "时间", "交易日期")
PRICE_NAMES = ("adj close", "adj_close", "adjclose", "close", "price", "nav", "value", "level", "index",
               "سعر الإغلاق", "الإغلاق", "إغلاق", "السعر", "سعر", "القيمة", "قيمة", "المستوى",
               "قیمت پایانی", "بسته شدن", "پایانی", "قیمت", "ارزش", "خالص ارزش دارایی", "سطح", "شاخص",
               "复权收盘价", "收盘价", "收盘", "价格", "单位净值", "净值", "数值", "点位")
RETURN_NAMES = ("return", "returns", "return_pct", "ret", "r", "performance", "perf", "value",
                "العائد", "عائد", "العوائد", "الأداء", "القيمة", "بازده", "بازدهی", "عملکرد", "ارزش",
                "收益率", "回报率", "收益", "涨跌幅", "数值")
MAX_ROWS = 200_000
MIN_ROWS = 3


@dataclass
class ParsedSeries:
    """A validated series ready to store, with what was understood from the input."""

    prices: pd.Series
    kind: str
    frequency: str
    date_column: str
    value_column: str
    rows_read: int
    warnings: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        s = self.prices
        rets = s.pct_change().dropna()
        ppy = PERIODS_PER_YEAR.get(self.frequency)
        if ppy is None:
            span = max((s.index[-1] - s.index[0]).days / 365.25, 1e-9)
            ppy = (len(s) - 1) / span
        return {
            "first_date": s.index[0].date().isoformat(),
            "last_date": s.index[-1].date().isoformat(),
            "observations": int(len(s)),
            "frequency": self.frequency,
            "input": KIND_LABELS[self.kind],
            "date_column": self.date_column,
            "value_column": self.value_column,
            "annualised_return": float(rets.mean() * ppy) if len(rets) else None,
            "annualised_volatility": float(rets.std() * np.sqrt(ppy)) if len(rets) > 1 else None,
            "total_return": float(s.iloc[-1] / s.iloc[0] - 1.0),
        }

    def summary_lines(self) -> list[Text]:
        """The summary in a few readable lines."""
        s = self.summary()
        lines = [
            msg("{n} {frequency} values, {start} to {end}", n=s["observations"], frequency=WORDS[s["frequency"]],
                start=day(s["first_date"]), end=day(s["last_date"])),
            msg("read as {kind} (date column '{dates}', value column '{values}')", kind=s["input"],
                dates=s["date_column"], values=s["value_column"]),
            msg("total return {value}", value=number(s["total_return"], ".2%")),
        ]
        if s["annualised_return"] is not None and s["annualised_volatility"] is not None:
            lines.append(msg("annualised mean return {mu}, volatility {vol}", mu=number(s["annualised_return"], ".2%"),
                             vol=number(s["annualised_volatility"], ".2%")))
        return lines

    def summary_text(self) -> str:
        """The summary in English, for the command line."""
        return "\n".join(f"  {line}" for line in self.summary_lines())


# --------------------------------------------------------------------------- reading


def _sniff_separator(sample: str) -> str | None:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        for sep in ("\t", ";", "|", ","):
            if sep in sample:
                return sep
        return None  # whitespace-separated


def _read_text(text: str) -> pd.DataFrame:
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if not lines:
        raise InputError(msg("no data rows found (lines starting with # are treated as comments)"))
    body = "\n".join(lines)
    sep = _sniff_separator("\n".join(lines[:50]))
    kwargs = {"sep": sep, "engine": "python", "skipinitialspace": True} if sep else {"sep": r"\s+", "engine": "python"}
    frame = pd.read_csv(io.StringIO(body), dtype=str, **kwargs)
    # header-less data: the "header" row already holds a date
    first = str(frame.columns[0]).strip()
    if _looks_like_date(first):
        frame = pd.read_csv(io.StringIO(body), dtype=str, header=None, **kwargs)
        frame.columns = ["date", *[f"value{i}" if i > 1 else "value" for i in range(1, frame.shape[1])]]
    return frame


def _looks_like_date(text: str) -> bool:
    if not re.search(r"\d", text) or len(text) > 40:
        return False
    if re.fullmatch(r"[-+]?\d+([.,]\d+)?", text) and not re.fullmatch(r"(19|20)\d{6}", text):
        return False
    return not pd.isna(pd.to_datetime(text, errors="coerce", format="mixed"))


def read_table(data, filename: str | None = None, sheet: str | int | None = None) -> pd.DataFrame:
    """Read a table from a DataFrame, a Series, a path, uploaded bytes or pasted text.

    ``filename`` (for bytes) or the path suffix decides the format: .xlsx/.xlsm/.xls are read as
    Excel (``sheet`` picks the sheet, default the first); anything else as delimited text with
    the separator detected (comma, semicolon, tab, pipe or spaces).
    """
    if isinstance(data, pd.DataFrame):
        return data.copy()
    if isinstance(data, pd.Series):
        return data.rename("value").rename_axis("date").reset_index()
    name = (filename or "").lower()
    raw: bytes | str
    if isinstance(data, Path):
        if not data.exists():
            raise InputError(msg("file not found: {path}", path=data))
        name, raw = data.name.lower(), data.read_bytes()
    else:
        raw = data
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        try:
            payload = raw if isinstance(raw, bytes) else raw.encode()
            return pd.read_excel(io.BytesIO(payload), sheet_name=sheet if sheet is not None else 0)
        except ImportError as exc:
            raise InputError(msg("reading Excel files needs openpyxl: pip install openpyxl")) from exc
        except ValueError as exc:
            raise InputError(msg("cannot read the Excel file: {reason}", reason=reason(exc))) from exc
    text = raw.decode("utf-8-sig", errors="replace") if isinstance(raw, bytes) else str(raw)
    return _read_text(text)


# --------------------------------------------------------------------------- parsing


#: Digits and signs of other scripts, and invisible marks, for ``str.translate``.
_WESTERN = {
    **{ord(c): str(i) for digits in ("۰۱۲۳۴۵۶۷۸۹", "٠١٢٣٤٥٦٧٨٩", "０１２３４５６７８９") for i, c in enumerate(digits)},
    **str.maketrans("٫٪％．，－＋／（）", ".%%.,-+/()"), 0x066C: None,  # the last one is the Arabic thousands separator
    **{i: None for i in (0x200C, 0x200E, 0x200F, 0x061C, 0x202A, 0x202B, 0x202C, *range(0x2066, 0x206A))},
}


def _western(values: pd.Series) -> pd.Series:
    """Text with the digits 0 to 9, whatever script it was typed in."""
    return values.astype(str).str.translate(_WESTERN).str.strip()


def parse_numbers(values: pd.Series) -> pd.Series:
    """Numbers from text: decimal points or commas, thousands separators, %, currency signs, (1.5), and the digits of
    Persian and Arabic."""
    if pd.api.types.is_numeric_dtype(values):
        return pd.to_numeric(values, errors="coerce").astype(float)
    s = _western(values)
    s = s.str.replace(r"\s+", "", regex=True).str.replace(chr(0x2212), "-", regex=False)  # spaces, typographic minus
    s = s.str.replace(r"[%$€£¥₹]|AED|USD|EUR|GBP", "", regex=True)
    neg = s.str.match(r"^\(.*\)$")
    s = s.str.replace(r"^\((.*)\)$", r"\1", regex=True)
    has_dot = s.str.contains(".", regex=False).any()
    has_comma = s.str.contains(",", regex=False).any()
    if has_comma and not has_dot:
        s = s.str.replace(",", ".", regex=False)  # decimal comma
    elif has_comma and has_dot:
        both = s.str.contains(",", regex=False) & s.str.contains(".", regex=False)
        european = bool(both.any()) and (s[both].str.rfind(",") > s[both].str.rfind(".")).mean() > 0.5
        if european:
            s = s.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
        else:
            s = s.str.replace(",", "", regex=False)
    out = pd.to_numeric(s, errors="coerce")
    out[neg] = -out[neg]
    return out.astype(float)


def _order_score(dates: pd.Series) -> tuple[float, float]:
    """How plausible a parse is: share of rows in sorted order (higher is better), then gap spread."""
    d = pd.Series(pd.DatetimeIndex(dates.dropna()))
    if len(d) < 3:
        return 1.0, 0.0
    steps = d.diff().dropna()
    monotonic = max(float((steps > pd.Timedelta(0)).mean()), float((steps < pd.Timedelta(0)).mean()))
    gaps = np.abs(steps.dt.days.to_numpy(dtype=float))
    spread = float(np.median(np.abs(gaps - np.median(gaps))))
    return monotonic, -spread


def parse_dates(values: pd.Series, dayfirst: bool | None = None) -> tuple[pd.Series, str | None]:
    """Dates from text, numbers (20240131) or Excel; returns (dates, note on the order chosen)."""
    if pd.api.types.is_datetime64_any_dtype(values):
        out = pd.to_datetime(values)
        return (out.dt.tz_localize(None) if out.dt.tz is not None else out), None
    s = _western(values)
    s = s.str.replace(r"^(\d{4})年(\d{1,2})月(\d{1,2})日$", r"\1-\2-\3", regex=True)
    s = s.str.replace(r"^(\d{4})-(\d)-", r"\1-0\2-", regex=True).str.replace(r"^(\d{4}-\d\d)-(\d)$", r"\1-0\2", regex=True)
    if s.str.fullmatch(r"(19|20)\d{6}").mean() > 0.9:
        return pd.to_datetime(s, format="%Y%m%d", errors="coerce"), None
    iso = pd.to_datetime(s, format="ISO8601", errors="coerce")
    if iso.notna().mean() > 0.9:
        return iso, None
    if dayfirst is not None:
        return pd.to_datetime(s, dayfirst=dayfirst, format="mixed", errors="coerce"), None
    a = pd.to_datetime(s, dayfirst=False, format="mixed", errors="coerce")
    b = pd.to_datetime(s, dayfirst=True, format="mixed", errors="coerce")
    if a.notna().sum() != b.notna().sum():
        return (a, None) if a.notna().sum() > b.notna().sum() else (b, None)
    if a.equals(b):
        return a, None
    # both orders parse: keep the one whose dates come out in sequence, then the more regular one
    score_a, score_b = _order_score(a), _order_score(b)
    if score_b > score_a:
        return b, msg("dates read as day/month/year (that order puts the rows in sequence)")
    if score_a > score_b:
        return a, msg("dates read as month/day/year (that order puts the rows in sequence)")
    return a, msg("dates are ambiguous and were read as month/day/year; choose day first if that is wrong")


def _norm(name: str) -> str:
    plain = str(name).replace("\u200c", " ").translate({0x064A: "ی", 0x0643: "ک"})  # one form of Arabic yeh and kaf
    return re.sub(r"\s+", " ", plain.strip().lower())


def _pick_date_column(frame: pd.DataFrame) -> str:
    for col in frame.columns:
        if _norm(col) in map(_norm, DATE_NAMES):
            return col
    for col in frame.columns:
        parsed, _ = parse_dates(frame[col].head(200))
        if parsed.notna().mean() >= 0.9 and not pd.api.types.is_float_dtype(frame[col]):
            return col
    raise InputError(msg("no date column found; name it 'date' or choose it explicitly"))


def _pick_value_column(frame: pd.DataFrame, date_col: str, kind: str) -> str:
    names = PRICE_NAMES if kind == "prices" else RETURN_NAMES
    others = [c for c in frame.columns if c != date_col]
    for wanted in names:
        for col in others:
            if _norm(col) == _norm(wanted):
                return col
    numeric = [c for c in others if parse_numbers(frame[c]).notna().mean() >= 0.9]
    if len(numeric) == 1:
        return numeric[0]
    if not numeric:
        raise InputError(msg("no numeric value column found next to the dates"))
    raise InputError(
        msg("several numeric columns found ({columns}); choose the value column explicitly", columns=listing(numeric))
    )


def parse_series(
    table: pd.DataFrame,
    *,
    date_column: str | None = None,
    value_column: str | None = None,
    kind: str = "prices",
    dayfirst: bool | None = None,
) -> ParsedSeries:
    """Validate a table and turn it into a dated price series.

    ``kind`` says what the values are: ``prices`` (prices, NAVs or index levels), ``returns_pct``
    (periodic returns in percent, 1.5 means 1.5%) or ``returns`` (decimals, 0.015 means 1.5%).
    Returns are compounded into a price index that starts at 100 one period before the first
    return, so no return is lost.
    """
    if kind not in VALUE_KINDS:
        raise InputError(msg("{name} must be one of {choices}", name="values", choices=listing(VALUE_KINDS)))
    frame = table.copy()
    frame.columns = [str(c).strip() for c in frame.columns]
    if len(frame) > MAX_ROWS:
        raise InputError(msg("{n} rows is more than the {most} supported", n=len(frame), most=MAX_ROWS))
    if frame.shape[1] < 2:
        raise InputError(msg("the table needs a date column and a value column"))
    dcol = date_column or _pick_date_column(frame)
    vcol = value_column or _pick_value_column(frame, dcol, kind)
    for col in (dcol, vcol):
        if col not in frame.columns:
            raise InputError(msg("no column named '{column}'; columns are: {names}", column=col,
                                 names=listing(frame.columns)))
    if dcol == vcol:
        raise InputError(msg("the date column and the value column must differ"))
    dates, note = parse_dates(frame[dcol], dayfirst)
    values = parse_numbers(frame[vcol])
    ok = dates.notna() & values.notna()
    warnings = [note] if note else []
    bad = int((~ok).sum())
    if ok.sum() < MIN_ROWS:
        raise InputError(msg("only {n} rows have a readable date and value; at least {least} are needed",
                             n=int(ok.sum()), least=MIN_ROWS))
    if bad > 0.2 * len(frame):
        raise InputError(
            msg("{bad} of {n} rows have an unreadable date or value; check the column choice and the date format",
                bad=bad, n=len(frame))
        )
    if bad:
        warnings.append(msg("{bad} rows with an unreadable date or value were skipped", bad=bad))
    series = pd.Series(values[ok].to_numpy(dtype=float), index=pd.DatetimeIndex(dates[ok]).normalize()).sort_index()
    dupes = series.index.duplicated(keep="last")
    if dupes.any():
        warnings.append(msg("{n} duplicate dates found; the last value of each date was kept", n=int(dupes.sum())))
        series = series[~dupes]
    if kind == "prices":
        nonpos = series[series <= 0]
        if len(nonpos):
            raise InputError(
                msg("prices must be positive; the first problem is {value} on {date}. If these are returns, choose "
                    "returns in percent or as decimals", value=nonpos.iloc[0], date=day(nonpos.index[0]))
            )
        prices = series
    else:
        r = series / 100.0 if kind == "returns_pct" else series
        if kind == "returns" and float(r.abs().median()) > 0.2:
            warnings.append(msg("typical returns are above 20% per period; if the numbers are percentages choose "
                                "returns in percent"))
        if (r <= -1).any():
            first = r[r <= -1]
            raise InputError(msg("a return of -100% or worse on {date} would wipe the asset out",
                                 date=day(first.index[0])))
        gaps = np.diff(series.index.values).astype("timedelta64[D]").astype(float)
        step = pd.Timedelta(float(np.median(gaps)) if len(gaps) else 1.0, unit="D")
        base_date = series.index[0] - step
        levels = 100.0 * np.cumprod(1.0 + r.to_numpy())
        prices = pd.concat([pd.Series([100.0], index=[base_date]), pd.Series(levels, index=series.index)])
    prices = normalise_prices(prices)
    return ParsedSeries(prices, kind, detect_frequency(prices.index), str(dcol), str(vcol), int(len(frame)), warnings)


# --------------------------------------------------------------------------- storage and source


def _safe(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9._=^+-]+", "_", key)


class ManualStore:
    """One CSV (date, close) per asset key in a folder."""

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def path(self, key: str) -> Path:
        return self.root / f"{_safe(key)}.csv"

    def save(self, key: str, prices: pd.Series) -> None:
        frame = normalise_prices(prices).rename("close").to_frame()
        _atomic_write(self.path(key), frame.to_csv(date_format="%Y-%m-%d", float_format="%.10g"))

    def load(self, key: str) -> pd.Series:
        p = self.path(key)
        if not p.exists():
            raise DataUnavailableError(msg("no stored data for your asset '{key}' (expected {path})", key=key, path=p))
        frame = pd.read_csv(p, parse_dates=["date"])
        return frame.set_index("date")["close"]

    def delete(self, key: str) -> bool:
        p = self.path(key)
        if p.exists():
            p.unlink()
            return True
        return False

    def keys(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.csv")) if self.root.exists() else []


class MemoryManualStore:
    """In-memory store, one per web-app session (nothing is written to disk)."""

    def __init__(self):
        self._data: dict[str, pd.Series] = {}

    def save(self, key: str, prices: pd.Series) -> None:
        self._data[key] = normalise_prices(prices)

    def load(self, key: str) -> pd.Series:
        if key not in self._data:
            raise DataUnavailableError(msg("no stored data for your asset '{key}' in this session", key=key))
        return self._data[key].copy()

    def delete(self, key: str) -> bool:
        return self._data.pop(key, None) is not None

    def keys(self) -> list[str]:
        return sorted(self._data)


class ManualSource(DataSource):
    """The data source behind ``provider: manual`` assets (symbol = asset key)."""

    name = "manual"
    cacheable = False

    def __init__(self, store: ManualStore | MemoryManualStore):
        self.store = store

    def fetch(self, symbol, start=None, end=None) -> PriceSeries:
        return PriceSeries(self.store.load(symbol), None, {"provider": "manual"}).window(start, end)


# --------------------------------------------------------------------------- templates

_TEMPLATE_DATES = pd.date_range("2024-01-31", periods=12, freq=resample_rule("monthly"))


def template_csv(kind: str = "prices") -> str:
    """A small, clearly illustrative CSV to fill in. Comment lines start with # and are in the language in use."""
    if kind not in VALUE_KINDS:
        raise InputError(msg("{name} must be one of {choices}", name="values", choices=listing(VALUE_KINDS)))
    head = [
        "" if language().code == "en" else "\ufeff",  # tells Excel that the file is UTF-8
        "# " + tr("efrontier template. Replace the example rows with your own data."),
        "# " + tr("One row per date (ISO dates such as 2024-01-31 are safest), oldest or newest first."),
    ]
    head[:2] = [head[0] + head[1]]
    rng = np.random.default_rng(7)
    rets = rng.normal(0.006, 0.03, len(_TEMPLATE_DATES))
    if kind == "prices":
        head.append("# " + tr("Values: prices, NAVs or index levels in the asset's currency. Example values are "
                              "illustrative."))
        levels = 100 * np.cumprod(1 + rets)
        rows = [f"{d.date().isoformat()},{v:.2f}" for d, v in zip(_TEMPLATE_DATES, levels)]
        return "\n".join(head + ["date,close", *rows]) + "\n"
    if kind == "returns_pct":
        head.append("# " + tr("Values: returns for each period in percent (1.25 means +1.25%). Example values are "
                              "illustrative."))
        rows = [f"{d.date().isoformat()},{100 * r:.2f}" for d, r in zip(_TEMPLATE_DATES, rets)]
        return "\n".join(head + ["date,return_pct", *rows]) + "\n"
    head.append("# " + tr("Values: returns for each period as decimals (0.0125 means +1.25%). Example values are "
                          "illustrative."))
    rows = [f"{d.date().isoformat()},{r:.4f}" for d, r in zip(_TEMPLATE_DATES, rets)]
    return "\n".join(head + ["date,return", *rows]) + "\n"
