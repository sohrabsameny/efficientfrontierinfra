"""Sampling frequencies: detection from dates, ordering, resampling rules and periods per year."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .errors import InputError
from .i18n import msg

#: Frequencies a return series can be measured at, finest first.
ORDER = ("daily", "weekly", "monthly", "quarterly", "annual")
RANK = {f: i for i, f in enumerate(ORDER)}
#: The same as words for messages.
WORDS = {"daily": msg("daily"), "weekly": msg("weekly"), "monthly": msg("monthly"), "quarterly": msg("quarterly"),
         "annual": msg("annual")}
#: Return periods per year for fixed-length frequencies (daily is inferred from the dates).
PERIODS_PER_YEAR = {"weekly": 365.25 / 7.0, "monthly": 12.0, "quarterly": 4.0, "annual": 1.0}
#: Days a period's last observation may fall before the period end and still count as complete.
SLACK_DAYS = {"weekly": 1, "monthly": 4, "quarterly": 5, "annual": 7}
#: How old the last value of a live series can be: monthly and quarterly statistics (a home price
#: index, for example) are published weeks or months after the period they describe.
PUBLICATION_LAG_DAYS = {"daily": 30, "weekly": 30, "monthly": 135, "quarterly": 230, "annual": 500}


def detect_frequency(index: pd.DatetimeIndex) -> str:
    """Classify a date index by its median spacing: daily, weekly, monthly, quarterly or annual.

    Business-day data (gaps of one day plus weekends and holidays) counts as daily.
    """
    if len(index) < 3:
        return "daily"
    gaps = np.diff(pd.DatetimeIndex(index).sort_values().values).astype("timedelta64[D]").astype(float)
    med = float(np.median(gaps))
    if med <= 4.5:
        return "daily"
    if med <= 10:
        return "weekly"
    if med <= 45:
        return "monthly"
    if med <= 135:
        return "quarterly"
    return "annual"


def coarsest(freqs) -> str:
    return max(freqs, key=lambda f: RANK[f])


def resample_rule(frequency: str) -> str:
    """Pandas offset alias for the end of each period (handles the pandas 2.2 renames)."""
    if frequency == "weekly":
        return "W-FRI"
    new, old = {"monthly": ("ME", "M"), "quarterly": ("QE", "Q"), "annual": ("YE", "A")}[frequency]
    try:
        pd.tseries.frequencies.to_offset(new)
        return new
    except ValueError:  # pandas < 2.2
        return old


def periods_per_year(frequency: str, index: pd.DatetimeIndex | None = None) -> float:
    """Return periods per year: fixed for weekly and coarser, inferred from the dates for daily."""
    if frequency in PERIODS_PER_YEAR:
        return PERIODS_PER_YEAR[frequency]
    if index is None or len(index) < 2:
        raise InputError(msg("daily data needs at least two dates to infer the number of periods per year"))
    span_years = (index[-1] - index[0]).days / 365.25
    if span_years <= 0:
        raise InputError(msg("price history is too short to infer the number of periods per year"))
    return (len(index) - 1) / span_years
