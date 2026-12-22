"""On-disk price cache: one CSV of closes and one JSON metadata file per (provider, symbol).

A cached series is reused when it covers the requested window:

* start: the cache was filled by a request that started at or before the requested start (if the
  provider had no earlier data, the asset simply starts later), or by a full-history request;
* end: for windows ending today or yesterday the cache must be younger than ``ttl_hours``; for
  windows ending earlier it must have been fetched after the window ended.

Otherwise the source is queried again from the earlier of the two starts up to today. The result
replaces the cache for that period; days before it that only the cache has are kept.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from .base import DataSource, PriceSeries, utc_today


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=path.suffix)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


class PriceCache:
    def __init__(self, root: str | Path, ttl_hours: float = 12.0):
        self.root = Path(root)
        self.ttl = timedelta(hours=ttl_hours)

    def _paths(self, provider: str, symbol: str) -> tuple[Path, Path]:
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", symbol)[:80] or "symbol"
        digest = hashlib.sha1(symbol.encode("utf-8")).hexdigest()[:8]
        stem = f"{safe}-{digest}"
        # Append the extensions: Path.with_suffix would cut a symbol such as SAP.DE at its dot and
        # drop the digest, so SAP.DE and SAP.F would share one file.
        folder = self.root / provider
        return folder / f"{stem}.csv", folder / f"{stem}.json"

    def load(self, provider: str, symbol: str) -> tuple[PriceSeries, dict] | None:
        csv_path, meta_path = self._paths(provider, symbol)
        if not (csv_path.exists() and meta_path.exists()):
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("symbol") != symbol or meta.get("provider") != provider:
                return None  # another symbol's file: refetch rather than trust it
            frame = pd.read_csv(csv_path, parse_dates=["date"])
        except (OSError, ValueError, KeyError):
            return None
        series = PriceSeries(frame.set_index("date")["close"], meta.get("currency"), meta.get("provider_meta", {}))
        return series, meta

    def save(self, provider: str, symbol: str, series: PriceSeries, requested_start: date | None, full_history: bool) -> None:
        csv_path, meta_path = self._paths(provider, symbol)
        frame = series.prices.rename("close").to_frame()
        frame.index.name = "date"
        meta = {
            "provider": provider,
            "symbol": symbol,
            "currency": series.currency,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "requested_start": requested_start.isoformat() if requested_start else None,
            "full_history": full_history,
            "first_date": series.first_date.isoformat() if series.first_date else None,
            "last_date": series.last_date.isoformat() if series.last_date else None,
            "provider_meta": _jsonable(series.meta),
        }
        _atomic_write(csv_path, frame.to_csv(date_format="%Y-%m-%d"))
        _atomic_write(meta_path, json.dumps(meta, indent=2, default=str))

    def _covers(self, meta: dict, start: date | None, end: date | None) -> bool:
        fetched_at = datetime.fromisoformat(meta["fetched_at"])
        if start is None:
            start_ok = bool(meta.get("full_history"))
        else:
            req = meta.get("requested_start")
            start_ok = bool(meta.get("full_history")) or (req is not None and date.fromisoformat(req) <= start)
        if not start_ok:
            return False
        today = utc_today()
        if end is None or end >= today - timedelta(days=1):
            return datetime.now(timezone.utc) - fetched_at < self.ttl
        return fetched_at.date() > end

    def get(
        self,
        source: DataSource,
        symbol: str,
        start: date | None = None,
        end: date | None = None,
        refresh: bool = False,
    ) -> PriceSeries:
        if not source.cacheable:
            return source.fetch(symbol, start, end)
        cached = None if refresh else self.load(source.name, symbol)
        if cached is not None:
            series, meta = cached
            try:
                if self._covers(meta, start, end):
                    out = series.window(start, end)
                    out.meta["from_cache"] = True
                    return out
            except (KeyError, ValueError):
                pass
        prev_meta = cached[1] if cached else {}
        full = start is None or bool(prev_meta.get("full_history"))
        fetch_start = None if full else start
        if not full and prev_meta.get("requested_start"):
            fetch_start = min(start, date.fromisoformat(prev_meta["requested_start"]))  # type: ignore[type-var]
        fresh = source.fetch(symbol, fetch_start, None)
        merged = fresh.prices
        if cached is not None and len(merged):
            # The new download replaces its whole period, so a wrong price that the source has withdrawn goes too.
            # Only older days are kept, for sources with a short history (CoinGecko's free plan: one year).
            old = cached[0].prices
            merged = pd.concat([old[old.index < merged.index[0]], merged])
        result = PriceSeries(merged, fresh.currency or (cached[0].currency if cached else None), fresh.meta)
        self.save(source.name, symbol, result, fetch_start, full)
        out = result.window(start, end)
        out.meta["from_cache"] = False
        return out


def _jsonable(obj):
    try:
        json.dumps(obj)
        return obj
    except TypeError:
        return json.loads(json.dumps(obj, default=str))
