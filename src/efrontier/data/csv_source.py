"""Prices from local CSV files.

Symbol format: ``path/to/file.csv`` or ``path/to/file.csv#Column``. The date column is the first
column, or one named date / Date / timestamp / time. Without ``#Column`` the price column is the
first of Adj Close, Close, close, price, Price, value, or the only numeric column. Relative paths
are resolved against ``base_dir`` (the configuration file's folder when run from a config).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from ..errors import DataUnavailableError
from ..i18n import listing, msg
from .base import DataSource, PriceSeries, require_data

DATE_COLUMNS = ("date", "Date", "DATE", "timestamp", "Timestamp", "time", "Time")
PRICE_COLUMNS = ("Adj Close", "adj_close", "Close", "close", "price", "Price", "value", "Value")


class CSVSource(DataSource):
    name = "csv"
    cacheable = False

    def __init__(self, base_dir: str | Path | None = None):
        self.base_dir = Path(base_dir) if base_dir else Path.cwd()

    def resolve(self, symbol: str) -> tuple[Path, str | None]:
        path_part, _, column = symbol.partition("#")
        path = Path(path_part).expanduser()
        if not path.is_absolute():
            path = self.base_dir / path
        return path, (column or None)

    def fetch(self, symbol: str, start: date | None = None, end: date | None = None) -> PriceSeries:
        path, column = self.resolve(symbol)
        if not path.exists():
            raise DataUnavailableError(msg("csv file not found: {path}", path=path))
        frame = pd.read_csv(path)
        if frame.empty:
            raise DataUnavailableError(msg("csv file is empty: {path}", path=path))
        date_col = next((c for c in DATE_COLUMNS if c in frame.columns), frame.columns[0])
        if column is None:
            column = next((c for c in PRICE_COLUMNS if c in frame.columns), None)
            if column is None:
                numeric = [c for c in frame.columns if c != date_col and pd.api.types.is_numeric_dtype(frame[c])]
                if len(numeric) != 1:
                    raise DataUnavailableError(
                        msg("{name}: cannot tell which column holds prices; use '{name}#<column>' (numeric columns: "
                            "{numeric})", name=path.name, numeric=listing(numeric) if numeric else msg("none"))
                    )
                column = numeric[0]
        if column not in frame.columns:
            raise DataUnavailableError(msg("{name}: no column named '{column}'", name=path.name, column=column))
        index = pd.to_datetime(frame[date_col], utc=False, errors="coerce")
        series = pd.Series(pd.to_numeric(frame[column], errors="coerce").to_numpy(), index=index)
        series = series[series.index.notna()]
        result = PriceSeries(series, None, {"provider": "csv", "path": str(path), "column": column})
        return require_data(result.window(start, end), self.name, symbol)
