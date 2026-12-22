"""Data layer: price cache, currency conversion, CSV source, registry and references."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from conftest import FakeYahoo
from efrontier.assets import AssetRegistry, AssetSpec, parse_reference
from efrontier.data.base import DataSource, PriceSeries, utc_today
from efrontier.data.cache import PriceCache
from efrontier.data.csv_source import CSVSource
from efrontier.data.currency import CurrencyConverter, apply_fx, normalise_currency
from efrontier.data.fx import shipped_usd_per
from efrontier.errors import DataUnavailableError, InputError


class CountingSource(DataSource):
    name = "counting"

    def __init__(self, first="2020-01-01"):
        self.calls: list[tuple] = []
        self.first = first

    def fetch(self, symbol, start=None, end=None):
        self.calls.append((symbol, start, end))
        idx = pd.bdate_range(self.first, utc_today())
        return PriceSeries(pd.Series(np.arange(1, len(idx) + 1, dtype=float), idx), "USD").window(start, end)


def test_cache_reuses_and_refreshes(tmp_path):
    src = CountingSource()
    cache = PriceCache(tmp_path, ttl_hours=1)
    s1 = cache.get(src, "X", date(2021, 1, 1))
    s2 = cache.get(src, "X", date(2022, 1, 1), date(2023, 1, 1))
    assert len(src.calls) == 1  # second window is inside the first
    assert s2.first_date >= date(2022, 1, 1) and s2.last_date <= date(2023, 1, 1)
    assert s2.meta["from_cache"] is True
    cache.get(src, "X", date(2019, 1, 1))  # earlier start: refetch from the earlier date
    assert len(src.calls) == 2 and src.calls[-1][1] == date(2019, 1, 1)
    cache.get(src, "X", date(2019, 6, 1))  # asset starts in 2020, so 2019 is already covered
    assert len(src.calls) == 2
    cache.get(src, "X", date(2019, 6, 1), refresh=True)
    assert len(src.calls) == 3
    assert s1.prices.index.is_monotonic_increasing


def test_cache_expires(tmp_path):
    src = CountingSource()
    cache = PriceCache(tmp_path, ttl_hours=0)
    cache.get(src, "X", date(2021, 1, 1))
    cache.get(src, "X", date(2021, 1, 1))
    assert len(src.calls) == 2
    # a window that ended in the past stays valid after expiry
    cache.get(src, "X", date(2021, 1, 1), utc_today() - timedelta(days=30))
    assert len(src.calls) == 2


def test_a_new_download_replaces_its_whole_period(tmp_path):
    """A wrong price on a day without trading must not survive in the cache once the source has withdrawn it, while
    days that only the cache still has, from a source with a short history, are kept."""

    class Correcting(DataSource):
        name = "correcting"

        def __init__(self):
            days = pd.to_datetime(["2024-12-23", "2024-12-24", "2024-12-25", "2024-12-26"])
            self.prices = pd.Series([10.0, 11.0, 99.0, 12.0], days)

        def fetch(self, symbol, start=None, end=None):
            return PriceSeries(self.prices, "USD").window(start, end)

    src, cache = Correcting(), PriceCache(tmp_path, ttl_hours=0)  # expired at once: every call downloads again
    assert cache.get(src, "X").prices["2024-12-25"] == 99.0
    src.prices = pd.Series([11.5, 12.5], pd.to_datetime(["2024-12-24", "2024-12-26"]))  # the 23rd is out of reach now
    assert cache.get(src, "X").prices.to_dict() == {
        pd.Timestamp("2024-12-23"): 10.0, pd.Timestamp("2024-12-24"): 11.5, pd.Timestamp("2024-12-26"): 12.5}


def test_cache_keeps_dotted_symbols_apart(tmp_path):
    """SAP.DE and SAP.F share the text before the dot; each must keep its own cache file."""

    class Listed(DataSource):
        name = "listed"

        def fetch(self, symbol, start=None, end=None):
            level = {"SAP.DE": 100.0, "SAP.F": 200.0}[symbol]
            idx = pd.bdate_range("2023-01-02", periods=60)
            return PriceSeries(pd.Series(level, idx), "EUR").window(start, end)

    cache = PriceCache(tmp_path, ttl_hours=24)
    de = cache.get(Listed(), "SAP.DE")
    f = cache.get(Listed(), "SAP.F")
    assert de.prices.iloc[0] == 100.0 and f.prices.iloc[0] == 200.0
    assert cache.get(Listed(), "SAP.DE").prices.iloc[0] == 100.0  # from the cache, still its own
    names = sorted(x.name for x in (tmp_path / "listed").iterdir())
    assert len(names) == 4 and all("-" in n.rsplit(".", 1)[0] for n in names)  # digest kept


def test_cache_ignores_a_file_of_another_symbol(tmp_path):
    src = CountingSource()
    cache = PriceCache(tmp_path, ttl_hours=24)
    cache.get(src, "X")
    csv_path, meta_path = cache._paths(src.name, "X")
    other_csv, other_meta = cache._paths(src.name, "Y")
    other_csv.write_bytes(csv_path.read_bytes())
    other_meta.write_bytes(meta_path.read_bytes())  # metadata still names X
    assert cache.load(src.name, "Y") is None


def test_currency_normalisation():
    assert normalise_currency("GBp") == ("GBP", 0.01, "prices quoted in GBp were scaled to GBP")
    assert normalise_currency("USX") == ("USD", 0.01, "prices quoted in USX were scaled to USD")
    assert normalise_currency("USDT")[0] == "USD"
    assert normalise_currency("eur")[0] == "EUR"
    assert normalise_currency(None)[0] is None


def test_fx_conversion_forward_fills_weekends():
    prices = pd.Series([10.0, 11.0, 12.0], pd.to_datetime(["2024-01-05", "2024-01-06", "2024-01-08"]))
    fx = pd.Series([1.1, 1.2], pd.to_datetime(["2024-01-05", "2024-01-08"]))
    out = apply_fx(prices, fx)
    assert out.tolist() == pytest.approx([11.0, 12.1, 14.4])


def test_converter_uses_fx_series(tmp_path):
    conv = CurrencyConverter("USD", FakeYahoo(), PriceCache(tmp_path))
    raw = FakeYahoo().fetch("VWRL.L").prices
    out, iso, notes = conv.to_base(raw, "GBp")
    assert iso == "GBP"
    assert any("from GBP to USD" in n for n in notes)
    fx = shipped_usd_per("GBP")
    d = out.index.intersection(fx.index)[100]
    assert out[d] == pytest.approx(raw[d] * 0.01 * fx[d])
    same, iso2, _ = conv.to_base(raw, "USD")
    assert iso2 == "USD" and same.equals(raw)


def test_us_cents_need_no_fx(tmp_path):
    """Yahoo quotes CBOT wheat (KE=F, ZW=F) in USX; there is no USXUSD=X pair to fetch."""
    conv = CurrencyConverter("USD", FakeYahoo(), PriceCache(tmp_path))
    raw = FakeYahoo().fetch("SPY").prices
    out, iso, notes = conv.to_base(raw, "USX")
    assert iso == "USD"
    assert out.tolist() == pytest.approx((raw * 0.01).tolist())
    assert not any("=X" in n for n in notes)


def test_csv_source(tmp_path):
    p = tmp_path / "fund.csv"
    p.write_text("Date,Open,Close\n2024-01-02,1,10\n2024-01-03,1,11\n2024-01-04,1,12\n")
    src = CSVSource(tmp_path)
    s = src.fetch("fund.csv")
    assert s.prices.tolist() == [10.0, 11.0, 12.0]
    assert src.fetch("fund.csv#Open").prices.tolist() == [1.0, 1.0, 1.0]
    with pytest.raises(DataUnavailableError):
        src.fetch("missing.csv")


def test_registry_add_get_remove(tmp_path):
    reg = AssetRegistry(tmp_path / "registry.json")
    assert reg.get("spy").key == "SPY"          # built-in, case-insensitive
    assert reg.get("Gold").key == "GLD"         # alias
    spec = AssetSpec(key="TSLA", name="Tesla", provider="yahoo", symbol="TSLA", aliases=["tesla"])
    reg.add(spec)
    assert AssetRegistry(tmp_path / "registry.json").get("tesla").symbol == "TSLA"  # persisted
    with pytest.raises(InputError):
        reg.add(AssetSpec(key="TSLA", name="other", provider="binance", symbol="TSLAUSDT"))
    reg.add(spec)  # same source again: no error
    assert reg.remove("TSLA") and reg.get("TSLA") is None
    assert not reg.remove("SPY")  # built-ins cannot be removed


def test_parse_reference():
    r = parse_reference("yahoo:^GSPC")
    assert r.kind == "explicit" and r.spec.symbol == "^GSPC" and r.spec.key == "^GSPC"
    r = parse_reference("csv:data/my fund.csv#Close")
    assert r.spec.provider == "csv" and r.spec.key == "my_fund"
    assert parse_reference("Tesla").kind == "lookup"
    assert parse_reference({"query": "Emaar", "key": "EMAAR"}).key == "EMAAR"
    assert parse_reference({"provider": "binance", "symbol": "ETHUSDT", "key": "ETH2"}).spec.key == "ETH2"
    with pytest.raises(InputError):
        parse_reference({"query": "x", "provider_hint": "y"})
    with pytest.raises(InputError):
        parse_reference(42)
