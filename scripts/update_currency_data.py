"""Rebuild the exchange-rate and short-term-rate histories that ship with the package.

Run ``python scripts/update_currency_data.py`` from the repository root. It reads public series from
FRED and writes ``src/efrontier/data/fx_history.csv`` and ``src/efrontier/data/cash_rates.csv``.
The app does not depend on it being run often: days after the last shipped rate come from Yahoo.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from efrontier.data.fred import BASE_URL, parse_csv  # noqa: E402

START = "1986-01-01"
FX = {"EURUSD": "DEXUSEU", "GBPUSD": "DEXUSUK", "USDJPY": "DEXJPUS", "USDCNY": "DEXCHUS"}
EUR_SWITCH = pd.Timestamp("2019-10-01")  # first day of the euro short-term rate on FRED


def main() -> int:
    def get(series_id: str) -> pd.Series:
        # not FredSource: it keeps positive prices only, and interest rates have been negative
        answer = requests.get(BASE_URL, params={"id": series_id}, timeout=60)
        answer.raise_for_status()
        s = parse_csv(answer.text, series_id)
        print(f"{series_id}: {len(s)} values, {s.index[0].date()} to {s.index[-1].date()}")
        return s[s.index >= START]

    fx = pd.DataFrame({k: get(v) for k, v in FX.items()})
    call, estr = get("IRSTCI01EZM156N"), get("ECBESTRVOLWGTTRMDMNRT")
    rates = pd.DataFrame({
        "USD": get("DTB3"), "GBP": get("IUDSOIA"), "JPY": get("IRSTCI01JPM156N"), "CNY": get("IR3TIB01CNM156N"),
        "EUR": pd.concat([call[call.index < EUR_SWITCH], estr[estr.index >= EUR_SWITCH]]),
    })[["USD", "CNY", "JPY", "EUR", "GBP"]].round(4)
    for name, frame in (("fx_history.csv", fx), ("cash_rates.csv", rates)):
        path = ROOT / "src" / "efrontier" / "data" / name
        frame.sort_index().dropna(how="all").to_csv(path, index_label="date", date_format="%Y-%m-%d", lineterminator="\n")
        print(f"wrote {path} ({len(frame)} rows, {path.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
