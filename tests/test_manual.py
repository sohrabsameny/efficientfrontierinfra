"""Your own data: reading, parsing, storing, bundles, and use in a run."""

import io
import json

import numpy as np
import pandas as pd
import pytest

from efrontier.config import parse_config
from efrontier.data.manual import (
    MemoryManualStore,
    parse_dates,
    parse_numbers,
    parse_series,
    read_table,
    template_csv,
)
from efrontier.errors import DataUnavailableError, InputError
from efrontier.pipeline import Workspace, run


def _monthly_csv(n=48, start="2021-01-31", sep=",", decimal=".", value=100.0, growth=0.006, seed=3):
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start, periods=n, freq="ME")
    rows = []
    for d in dates:
        value *= 1 + growth + 0.03 * rng.standard_normal()
        rows.append(f"{d.date().isoformat()}{sep}{f'{value:.4f}'.replace('.', decimal)}")
    return f"date{sep}nav\n" + "\n".join(rows) + "\n"


# --------------------------------------------------------------------------- numbers and dates


def test_parse_numbers_formats():
    s = pd.Series(["1.5", "1,5", "1,234.5", "1.234,5", "12%", "$1,000", "(2.5)", "−3.25", "€ 7", "x"])
    out = parse_numbers(s.iloc[[0]])
    assert out.iloc[0] == 1.5
    assert parse_numbers(pd.Series(["1,5", "2,25"])).tolist() == [1.5, 2.25]  # decimal comma
    assert parse_numbers(pd.Series(["1,234.5", "2,000.25"])).tolist() == [1234.5, 2000.25]
    assert parse_numbers(pd.Series(["1.234,5", "2.000,25"])).tolist() == [1234.5, 2000.25]
    assert parse_numbers(pd.Series(["12%", "-3.5%"])).tolist() == [12.0, -3.5]
    assert parse_numbers(pd.Series(["$1,000", "(2.5)", "−3.25", "€ 7"])).tolist() == [1000.0, -2.5, -3.25, 7.0]
    assert np.isnan(parse_numbers(pd.Series(["x", "1"])).iloc[0])


def test_parse_dates_formats_and_order():
    iso, note = parse_dates(pd.Series(["2024-01-31", "2024-02-29"]))
    assert note is None and iso.iloc[1] == pd.Timestamp("2024-02-29")
    compact, _ = parse_dates(pd.Series(["20240131", "20240229", "20240331"]))
    assert compact.iloc[2] == pd.Timestamp("2024-03-31")
    dotted, _ = parse_dates(pd.Series(["31.01.2024", "29.02.2024", "31.03.2024"]))
    assert dotted.iloc[0] == pd.Timestamp("2024-01-31")
    # both orders parse; only day-first puts these rows in sequence
    seq, note = parse_dates(pd.Series(["01/02/2024", "02/02/2024", "03/02/2024", "04/02/2024", "05/02/2024", "01/03/2024"]))
    assert seq.iloc[0] == pd.Timestamp("2024-02-01") and "day/month" in note
    # both orders give a regular series (daily or monthly): ambiguous, and said so
    amb, note = parse_dates(pd.Series(["03/04/2024", "04/04/2024", "05/04/2024", "06/04/2024"]))
    assert "ambiguous" in note
    forced, note = parse_dates(pd.Series(["03/04/2024", "04/04/2024"]), dayfirst=False)
    assert forced.iloc[0] == pd.Timestamp("2024-03-04") and note is None


# --------------------------------------------------------------------------- reading tables


def test_read_table_separators_comments_and_no_header():
    t = read_table("# my fund\n# another comment\ndate;nav\n2024-01-31;1,5\n2024-02-29;1,6\n", "x.csv")
    assert list(t.columns) == ["date", "nav"] and len(t) == 2
    t = read_table("date\tclose\n2024-01-31\t10\n2024-02-29\t11\n")
    assert list(t.columns) == ["date", "close"]
    t = read_table("2024-01-31,10\n2024-02-29,11\n2024-03-31,12\n")
    assert list(t.columns) == ["date", "value"] and len(t) == 3
    t = read_table(b"\xef\xbb\xbfdate,close\n2024-01-31,10\n", "bom.csv")  # UTF-8 byte order mark
    assert list(t.columns) == ["date", "close"]


def test_read_table_excel_round_trip():
    pytest.importorskip("openpyxl")
    frame = pd.DataFrame({"Date": pd.date_range("2022-01-31", periods=30, freq="ME"), "NAV": np.linspace(100, 130, 30)})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame({"a": [1]}).to_excel(xw, sheet_name="notes", index=False)
        frame.to_excel(xw, sheet_name="prices", index=False)
    parsed = parse_series(read_table(buf.getvalue(), "fund.xlsx", sheet="prices"))
    assert parsed.frequency == "monthly" and len(parsed.prices) == 30
    assert parsed.date_column == "Date" and parsed.value_column == "NAV"


# --------------------------------------------------------------------------- parsing series


def test_prices_and_frequency():
    p = parse_series(read_table(_monthly_csv(sep=";", decimal=",")))
    assert p.kind == "prices" and p.frequency == "monthly" and len(p.prices) == 48
    assert p.value_column == "nav" and not p.warnings
    q = parse_series(pd.DataFrame({"when": pd.date_range("2020-03-31", periods=12, freq="QE"), "level": range(10, 22)}))
    assert q.frequency == "quarterly"


def test_returns_are_compounded_from_a_base_point():
    rows = pd.DataFrame({"date": pd.date_range("2024-01-31", periods=3, freq="ME"), "return_pct": [10.0, -10.0, 5.0]})
    p = parse_series(rows, kind="returns_pct")
    assert len(p.prices) == 4 and p.prices.iloc[0] == 100.0
    assert p.prices.index[0] < pd.Timestamp("2024-01-31")
    assert np.allclose(p.prices.to_numpy(), [100.0, 110.0, 99.0, 103.95])
    d = parse_series(rows.assign(return_pct=[0.10, -0.10, 0.05]).rename(columns={"return_pct": "ret"}), kind="returns")
    assert np.allclose(d.prices.to_numpy(), p.prices.to_numpy())


def test_parse_errors_and_warnings():
    frame = pd.DataFrame({"date": pd.date_range("2024-01-31", periods=5, freq="ME"), "close": [1, 2, -3, 4, 5]})
    with pytest.raises(InputError, match="prices must be positive"):
        parse_series(frame)
    with pytest.raises(InputError, match="-100%"):
        parse_series(frame.assign(close=[1, 2, -100, 4, 5]), kind="returns_pct")
    with pytest.raises(InputError, match="at least 3"):
        parse_series(frame.head(2))
    bad = frame.assign(close=["1", "x", "y", "4", "5"])
    with pytest.raises(InputError, match="unreadable"):
        parse_series(bad)
    with pytest.raises(InputError, match="several numeric columns"):
        parse_series(frame.assign(close=[1, 2, 3, 4, 5], other=[5, 4, 3, 2, 1]).rename(columns={"close": "a"}))
    p = parse_series(pd.DataFrame({"date": ["2024-01-31", "2024-02-29", "2024-02-29", "2024-03-31"], "close": [1, 2, 3, 4]}))
    assert any("duplicate" in w for w in p.warnings) and p.prices.loc["2024-02-29"] == 3
    p = parse_series(pd.DataFrame({"date": pd.date_range("2024-01-31", periods=4, freq="ME"), "ret": [5, 3, 0.5, 4]}),
                     kind="returns")
    assert any("percentages" in w for w in p.warnings)


@pytest.mark.parametrize("kind", ["prices", "returns_pct", "returns"])
def test_templates_parse(kind):
    p = parse_series(read_table(template_csv(kind)), kind=kind)
    assert p.frequency == "monthly" and len(p.prices) in (12, 13)
    assert "illustrative" in template_csv(kind)


# --------------------------------------------------------------------------- workspace


def test_add_use_and_remove_manual_asset(workspace):
    spec, parsed = workspace.add_manual_asset("MYFUND", _monthly_csv(), name="My fund", filename="f.csv", currency="eur")
    assert spec.provider == "manual" and spec.currency == "EUR" and spec.meta["input"] == "prices"
    assert workspace.registry.get("myfund").key == "MYFUND"
    with pytest.raises(InputError, match="already used"):
        workspace.add_manual_asset("MYFUND", _monthly_csv())
    with pytest.raises(InputError, match="built-in"):
        workspace.add_manual_asset("SPY", _monthly_csv())
    with pytest.raises(InputError, match="invalid asset key"):
        workspace.add_manual_asset("my fund!", _monthly_csv())
    cfg = parse_config({"assets": ["SPY", "AGG", "MYFUND"], "period": {"start": "2021-01-01", "end": "2025-01-31"},
                        "estimation": {"frequency": "weekly"}, "frontier": {"points": 20}})
    res = run(cfg, workspace=workspace, write_outputs=False)
    assert res.estimation.diagnostics["frequency"] == "monthly"
    assert any("monthly data" in w for w in res.warnings)  # weekly was asked for
    assert any("from EUR to USD" in n for n in res.data_notes["MYFUND"])
    assert workspace.remove_asset("MYFUND") is True
    assert workspace.registry.get("MYFUND") is None
    with pytest.raises(DataUnavailableError):
        workspace.manual_store.load("MYFUND")
    with pytest.raises(InputError, match="built-in"):
        workspace.remove_asset("SPY")


def test_bundle_round_trip_and_atomic_import(workspace, tmp_path, fake_yahoo):
    workspace.add_manual_asset("FUND_A", _monthly_csv(seed=1), currency="USD")
    workspace.add_manual_asset("FUND_B", _monthly_csv(seed=2), kind="prices")
    bundle = workspace.export_bundle()
    assert bundle["format"] == "efrontier-assets" and set(bundle["series"]) == {"FUND_A", "FUND_B"}
    other = Workspace(tmp_path / "other", sources={"yahoo": fake_yahoo})
    assert other.import_bundle(json.dumps(bundle)) == ["FUND_A", "FUND_B"]
    a1 = workspace.manual_store.load("FUND_A")
    a2 = other.manual_store.load("FUND_A")
    assert np.allclose(a1.to_numpy(), a2.to_numpy())
    # a bad second entry leaves the target unchanged
    third = Workspace(tmp_path / "third", sources={"yahoo": fake_yahoo})
    broken = json.loads(json.dumps(bundle))
    broken["series"]["FUND_B"][3][1] = -1.0
    with pytest.raises(InputError, match="non-positive"):
        third.import_bundle(broken)
    assert third.registry.entries(include_builtin=False) == []
    with pytest.raises(InputError, match="already exists"):
        other.import_bundle(dict(bundle, assets=[dict(bundle["assets"][0], symbol="OTHER")]))
    with pytest.raises(InputError, match="not an efrontier"):
        other.import_bundle({"assets": []})


def test_ephemeral_workspace_keeps_nothing_on_disk(tmp_path, fake_yahoo):
    ws = Workspace.ephemeral(tmp_path / "cache", sources={"yahoo": fake_yahoo, "csv": object()})
    assert "csv" not in ws.sources and "manual" in ws.sources
    assert isinstance(ws.manual_store, MemoryManualStore) and not ws.persistent
    ws.add_manual_asset("MINE", _monthly_csv())
    assert ws.registry.get("MINE") is not None
    assert not any((tmp_path).glob("**/registry.json")) and not any(tmp_path.glob("**/manual"))
    fresh = Workspace.ephemeral(tmp_path / "cache", sources={"yahoo": fake_yahoo})
    assert fresh.registry.get("MINE") is None  # another session sees nothing
