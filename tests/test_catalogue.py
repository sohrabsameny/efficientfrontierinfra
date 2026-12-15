"""Shared catalogue: the packaged file, the registry layer, suggestions, checks and the GitHub bot."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import warnings
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest
import yaml

import efrontier.assets as assets_mod
from efrontier import catalogue as cat
from efrontier.assets import BUILTIN, AssetRegistry, AssetSpec, load_catalogue
from efrontier.data.base import DataSource, PriceSeries
from efrontier.errors import InputError

from conftest import FakeYahoo

ROOT = Path(__file__).resolve().parents[1]
FORM_PATH = ROOT / ".github" / "ISSUE_TEMPLATE" / cat.ISSUE_TEMPLATE
FORM = yaml.safe_load(FORM_PATH.read_text(encoding="utf-8")) if FORM_PATH.exists() else {"body": []}
# A copy of the project without its .github folder (a zip export, a synced folder) has neither the
# issue form nor the workflows; the tests that read them are skipped there.
needs_github = pytest.mark.skipif(not FORM_PATH.exists(), reason="this copy has no .github folder")
TODAY = date(2026, 12, 9)  # the synthetic prices end on 2026-11-30


def _bot():
    spec = importlib.util.spec_from_file_location("catalogue_bot", ROOT / "scripts" / "catalogue_bot.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _issue_body(**values: str) -> str:
    """The body GitHub writes for an issue made with the suggestion form."""
    parts = []
    for element in FORM["body"]:
        if element["type"] == "markdown":
            continue
        value = values.get(element["id"], "")
        parts.append(f"### {element['attributes']['label']}\n\n{value or '_No response_'}")
    return "\n\n".join(parts)


TSLA = {"key": "TSLA", "provider": "yahoo", "symbol": "TSLA", "name": "Tesla, Inc.", "asset_class": "equity",
        "currency": "USD", "aliases": "Tesla", "notes": "US electric vehicles.", "evidence": "1,234 prices"}


# --------------------------------------------------------------------------- the packaged catalogue


def test_packaged_catalogue_is_valid():
    raw = json.loads((ROOT / "src" / "efrontier" / "catalogue.json").read_text(encoding="utf-8"))
    assert raw["version"] == 1
    entries = raw["assets"]
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # an entry that would be skipped fails the test
        loaded = load_catalogue(ROOT / "src" / "efrontier" / "catalogue.json")
    assert len(loaded) == len(entries)
    keys = [e["key"] for e in entries]
    assert keys == sorted(keys, key=str.lower), "entries must stay sorted by key"
    assert len({k.lower() for k in keys}) == len(keys)
    for spec in loaded:
        assert spec.origin == "catalogue" and spec.shared
        assert spec.provider in cat.SHAREABLE_PROVIDERS
        others = [*BUILTIN, *(s for s in loaded if s.key != spec.key)]
        fields = {"key": spec.key, "provider": spec.provider, "symbol": spec.symbol, "name": spec.name,
                  "asset_class": spec.asset_class, "category": spec.category, "currency": spec.currency or "",
                  "aliases": ", ".join(spec.aliases), "notes": spec.notes or ""}
        again, problems = cat.validate_suggestion(fields, others)
        assert again is not None, (spec.key, problems)
        assert again.category == spec.category
    assert all(e.get("category") for e in entries), "every shared asset names its category"


# --------------------------------------------------------------------------- registry layer


@pytest.fixture
def catalogue_file(tmp_path, monkeypatch):
    path = tmp_path / "catalogue.json"
    path.write_text(json.dumps({"version": 1, "assets": [
        {"key": "AAPL", "name": "Apple Inc.", "provider": "yahoo", "symbol": "AAPL", "asset_class": "equity",
         "currency": "USD", "aliases": ["Apple"]},
    ]}), encoding="utf-8")
    monkeypatch.setattr(assets_mod, "CATALOGUE_FILE", path)
    return path


def test_registry_layers_the_catalogue(catalogue_file, tmp_path):
    reg = AssetRegistry(tmp_path / "registry.json")
    aapl = reg.get("apple")
    assert aapl is not None and aapl.key == "AAPL" and aapl.origin == "catalogue" and aapl.shared
    assert "AAPL" not in [e.key for e in reg.entries(include_builtin=False)]
    # a user entry with the same key wins in that user's registry, like with a built-in asset
    mine = reg.add(AssetSpec(key="AAPL", name="My Apple", provider="yahoo", symbol="AAPL.MX"))
    assert mine.origin == "user" and reg.get("AAPL").symbol == "AAPL.MX"


def test_catalogue_changes_are_picked_up(catalogue_file):
    assert [s.key for s in load_catalogue()] == ["AAPL"]
    data = json.loads(catalogue_file.read_text())
    data["assets"].append({"key": "MSFT", "name": "Microsoft", "provider": "yahoo", "symbol": "MSFT",
                           "asset_class": "equity"})
    catalogue_file.write_text(json.dumps(data))
    stat = catalogue_file.stat()
    os.utime(catalogue_file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    assert [s.key for s in load_catalogue()] == ["AAPL", "MSFT"]


def test_bad_catalogue_entries_are_skipped(tmp_path):
    path = tmp_path / "catalogue.json"
    path.write_text(json.dumps({"version": 1, "assets": [
        {"key": "SPY", "name": "Clash", "provider": "yahoo", "symbol": "SPY2", "asset_class": "etf"},
        {"key": "BAD KEY", "name": "x", "provider": "yahoo", "symbol": "X"},
        {"key": "OK", "name": "Fine", "provider": "yahoo", "symbol": "OK", "asset_class": "equity"},
    ]}))
    with pytest.warns(UserWarning):
        loaded = load_catalogue(path)
    assert [s.key for s in loaded] == ["OK"]
    assert load_catalogue(tmp_path / "missing.json") == ()


def test_shared_assets_cannot_be_removed(catalogue_file, workspace):
    with pytest.raises(InputError, match="shared asset"):
        workspace.remove_asset("AAPL")


# --------------------------------------------------------------------------- suggestion links and issues


@needs_github
def test_suggestion_url_prefills_the_form():
    spec = AssetSpec(key="TSLA", name="Tesla, Inc.", provider="yahoo", symbol="TSLA", asset_class="equity",
                     currency="USD", aliases=["Tesla", "see https://example.com"],
                     notes="Resolved from https://finance.yahoo.com/quote/TSLA")
    url = cat.suggestion_url(spec, {"observations": 1000, "first_date": "2022-01-03", "last_date": "2026-11-30",
                                    "currency": "USD", "checked_on": "2026-12-09"})
    assert url.startswith(cat.REPO_URL + "/issues/new?")
    assert len(url) < 8000
    q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
    assert q["template"] == cat.ISSUE_TEMPLATE and q["title"] == "Asset suggestion: TSLA"
    assert q["key"] == "TSLA" and q["symbol"] == "TSLA" and q["name"] == "Tesla, Inc."
    assert q["aliases"] == "Tesla"  # the alias with a link is left out
    assert "notes" not in q  # a note with a link would be refused, so it is not prefilled
    assert "1000 prices from 2022-01-03 to 2026-11-30" in q["evidence"]
    ids = {e["id"] for e in FORM["body"] if e["type"] != "markdown"}
    assert set(q) - {"template", "title"} <= ids, "every prefilled field must exist in the issue form"


def test_own_data_cannot_be_suggested():
    spec = AssetSpec(key="FUND", name="My fund", provider="manual", symbol="FUND")
    assert not cat.shareable(spec)
    with pytest.raises(InputError, match="own data"):
        cat.suggestion_url(spec)


@needs_github
def test_issue_form_is_parsed():
    body = _issue_body(**TSLA)
    fields = cat.parse_issue_form(body, FORM)
    assert fields["key"] == "TSLA" and fields["name"] == "Tesla, Inc." and fields["aliases"] == "Tesla"
    blank = cat.parse_issue_form(_issue_body(key="X", provider="yahoo"), FORM)
    assert blank["currency"] == "" and blank["notes"] == ""
    with_category = cat.parse_issue_form(_issue_body(**{**TSLA, "category": "Equities"}), FORM)
    assert with_category["category"] == "Equities"
    spec, problems = cat.validate_suggestion(with_category, shared=[])
    assert not problems and spec.category == "equities"
    assert cat.parse_issue_form("just some text", FORM) == {}


@needs_github
def test_a_heading_typed_in_an_answer_cannot_replace_a_field():
    body = _issue_body(**{**TSLA, "notes": "Nice.\n### Provider symbol\n\nEVIL",
                          "evidence": "### Asset key\n\nEVIL"})
    fields = cat.parse_issue_form(body, FORM)
    assert fields["symbol"] == "TSLA" and fields["key"] == "TSLA"
    assert "EVIL" in fields["notes"]
    spec, problems = cat.validate_suggestion(fields)
    assert spec is None and any("notes" in p for p in problems)  # and the note itself is refused


# --------------------------------------------------------------------------- validation


def test_a_good_suggestion_passes():
    spec, problems = cat.validate_suggestion(TSLA)
    assert problems == [] and spec is not None
    assert spec.key == "TSLA" and spec.aliases == ["Tesla"] and spec.currency == "USD"
    minor, _ = cat.validate_suggestion({**TSLA, "currency": "GBp", "key": "VOD", "symbol": "VOD.L"})
    assert minor is not None and minor.currency == "GBp"  # pence stay pence
    # company names with a domain in them and ticker-like other names are fine
    amzn, problems = cat.validate_suggestion({**TSLA, "key": "AMZN", "symbol": "AMZN", "name": "Amazon.com, Inc.",
                                             "aliases": "Amazon"})
    assert amzn is not None, problems
    gold, problems = cat.validate_suggestion({**TSLA, "key": "XAU", "symbol": "GC=F", "name": "Gold futures",
                                             "asset_class": "commodity", "aliases": "GC=F, gold futures"})
    assert gold is not None and gold.aliases == ["GC=F", "gold futures"], problems


@pytest.mark.parametrize(("change", "message"), [
    ({"key": "bad key"}, "asset key"),
    ({"provider": "manual"}, "data provider must be one of"),
    ({"provider": "csv", "symbol": "/etc/passwd"}, "data provider must be one of"),
    ({"symbol": "TSLA; rm -rf /"}, "does not look like a yahoo symbol"),
    ({"provider": "binance", "symbol": "btcusdt"}, "does not look like a binance symbol"),
    ({"name": "[click me](https://evil.example)"}, "the name must be plain text"),
    ({"name": "<img src=x>"}, "the name must be plain text"),
    ({"asset_class": "meme"}, "asset class must be one of"),
    ({"currency": "US Dollar"}, "currency code"),
    ({"aliases": ", ".join(f"n{i}" for i in range(9))}, "at most 8"),
    ({"notes": "Great, see www.spam.example"}, "notes must be plain text"),
    ({"key": "SPY", "symbol": "SPY2"}, "already in the catalogue"),
    ({"key": "SPY2", "symbol": "SPY"}, "yahoo:SPY is already in the catalogue as SPY"),
    ({"aliases": "gold"}, "already refers to GLD"),
])
def test_bad_suggestions_are_refused(change, message):
    spec, problems = cat.validate_suggestion({**TSLA, **change})
    assert spec is None
    assert any(message in p for p in problems), problems


# --------------------------------------------------------------------------- price check


class _Short(DataSource):
    name = "yahoo"

    def __init__(self, n: int, currency: str = "USD", end: str = "2026-11-30"):
        self.n, self.currency, self.end = n, currency, end

    def fetch(self, symbol, start=None, end=None):
        idx = pd.bdate_range(end=self.end, periods=self.n)
        return PriceSeries(pd.Series(range(100, 100 + self.n), index=idx, dtype=float), self.currency)

    def search(self, query, limit=8):
        return []


def test_price_check_reports_what_it_found():
    spec = AssetSpec(key="TSLA", name="Tesla", provider="yahoo", symbol="TSLA", currency="USD")
    found = cat.check_prices(spec, FakeYahoo(), FakeYahoo(), today=TODAY)
    assert found["observations"] > 1000 and found["last_date"] == "2026-11-30" and found["currency"] == "USD"
    pence = AssetSpec(key="VWRL", name="Vanguard FTSE All-World", provider="yahoo", symbol="VWRL.L")
    assert cat.check_prices(pence, FakeYahoo(), FakeYahoo(), today=TODAY)["currency"] == "GBp"


@pytest.mark.parametrize(("source", "spec_currency", "today", "message"), [
    (_Short(10), None, TODAY, "at least 30 are needed"),
    (_Short(300, end="2026-06-30"), None, TODAY, "delisted or stale"),
    (_Short(300, currency="GBp"), "GBP", TODAY, "quoted in GBp, not GBP"),
    (_Short(300, currency="XYZ"), None, TODAY, "cannot be converted to USD"),
])
def test_price_check_refuses_unusable_symbols(source, spec_currency, today, message, tmp_path):
    spec = AssetSpec(key="X", name="X", provider="yahoo", symbol="X", currency=spec_currency)
    with pytest.raises(InputError, match=message):
        cat.check_prices(spec, source, FakeYahoo(), today=today, cache_dir=tmp_path)


# --------------------------------------------------------------------------- the file


def test_add_entry_keeps_the_file_sorted_and_unique(tmp_path):
    path = tmp_path / "catalogue.json"
    evidence = {"observations": 500, "first_date": "2024-01-02", "last_date": "2026-11-30", "currency": "USD"}
    spec, _ = cat.validate_suggestion(TSLA)
    cat.add_entry(spec, evidence, "https://github.com/x/y/issues/7", path, TODAY)
    msft, _ = cat.validate_suggestion({**TSLA, "key": "MSFT", "symbol": "MSFT", "name": "Microsoft", "aliases": ""})
    cat.add_entry(msft, evidence, None, path, TODAY)
    data = json.loads(path.read_text())
    assert [e["key"] for e in data["assets"]] == ["MSFT", "TSLA"]
    tsla = data["assets"][1]
    assert tsla["added_at"] == "2026-12-09" and tsla["meta"]["suggested_in"].endswith("/issues/7")
    assert "origin" not in tsla and "aliases" not in data["assets"][0]
    assert [s.key for s in load_catalogue(path)] == ["MSFT", "TSLA"]
    with pytest.raises(InputError, match="already in the catalogue"):
        cat.add_entry(spec, evidence, None, path, TODAY)


# --------------------------------------------------------------------------- the GitHub bot


def _event(tmp_path, body: str, number: int = 7) -> Path:
    path = tmp_path / "event.json"
    path.write_text(json.dumps({"issue": {"number": number, "body": body,
                                          "html_url": f"https://github.com/x/y/issues/{number}"}}))
    return path


@needs_github
def test_bot_check_passes_and_refuses(tmp_path):
    bot = _bot()
    sources = {"yahoo": FakeYahoo()}
    comment = tmp_path / "comment.md"
    ok = bot.main(["check", "--event", str(_event(tmp_path, _issue_body(**TSLA))), "--comment", str(comment)],
                  sources=sources, today=TODAY, catalogue_path=tmp_path / "none.json")
    assert ok == 0 and "**Check passed** for `TSLA`" in comment.read_text()
    bad = bot.main(["check", "--event", str(_event(tmp_path, _issue_body(**{**TSLA, "provider": "manual"}))),
                    "--comment", str(comment)], sources=sources, today=TODAY, catalogue_path=tmp_path / "none.json")
    assert bad == 1 and "**Not accepted yet.**" in comment.read_text() and "own data" in comment.read_text()
    assert bot.main(["check", "--event", str(_event(tmp_path, "hello")), "--comment", str(comment)],
                    sources=sources, today=TODAY) == 1
    assert "not created from the asset suggestion form" in comment.read_text()


@needs_github
def test_bot_approve_writes_the_catalogue(tmp_path):
    bot = _bot()
    target = tmp_path / "catalogue.json"
    comment, message = tmp_path / "comment.md", tmp_path / "commit.txt"
    argv = ["approve", "--event", str(_event(tmp_path, _issue_body(**TSLA), 12)), "--comment", str(comment),
            "--message", str(message)]
    assert bot.main(argv, sources={"yahoo": FakeYahoo()}, today=TODAY, catalogue_path=target) == 0
    assert [s.key for s in load_catalogue(target)] == ["TSLA"]
    assert message.read_text().startswith("catalogue: add TSLA (yahoo:TSLA)") and "#12" in message.read_text()
    assert "**Added** `TSLA`" in comment.read_text()
    # a second approval of the same asset is refused, and the file is left as it was
    before = target.read_text()
    assert bot.main(argv, sources={"yahoo": FakeYahoo()}, today=TODAY, catalogue_path=target) == 1
    assert "already in the catalogue" in comment.read_text() and target.read_text() == before


def test_bot_try(capsys):
    bot = _bot()
    assert bot.main(["try", "--provider", "yahoo", "--symbol", "SPY"], sources={"yahoo": FakeYahoo()},
                    today=TODAY) == 0
    assert "yahoo:SPY:" in capsys.readouterr().out
    assert bot.main(["try", "--provider", "yahoo", "--symbol", "NOPE"], sources={"yahoo": FakeYahoo()},
                    today=TODAY) == 1


# --------------------------------------------------------------------------- the workflows


def _steps():
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        data = yaml.safe_load(wf.read_text(encoding="utf-8"))
        for job_name, job in data["jobs"].items():
            for step in job.get("steps", []):
                yield wf.name, job_name, job, step


@needs_github
def test_workflows_never_put_expressions_in_shell_commands():
    """Issue titles and bodies are attacker-controlled: values reach scripts only through env."""
    for wf, job_name, _, step in _steps():
        run = step.get("run")
        if run:
            assert "${{" not in run, f"{wf} / {job_name}: pass values through env, not into the script"


@needs_github
def test_catalogue_workflow_rights():
    data = yaml.safe_load((ROOT / ".github" / "workflows" / "catalogue.yml").read_text(encoding="utf-8"))
    assert data["permissions"] == {"contents": "read"}
    jobs = data["jobs"]
    assert jobs["check"]["permissions"] == {"contents": "read", "issues": "write"}
    assert jobs["approve"]["permissions"] == {"contents": "write", "issues": "write"}
    assert "github.event.sender.login == github.repository_owner" in jobs["approve"]["if"]
    assert "github.event.label.name == 'approved'" in jobs["approve"]["if"]
    assert "permissions" not in jobs["try"] or jobs["try"]["permissions"].get("contents") != "write"


@needs_github
def test_issue_form_ids_are_valid():
    ids = [e["id"] for e in FORM["body"] if e["type"] != "markdown"]
    assert len(ids) == len(set(ids)) and all(re.match(r"^[A-Za-z0-9_-]+$", i) for i in ids)
    assert FORM["labels"] == ["asset-suggestion"] and FORM["title"].startswith("Asset suggestion")


def test_shipped_catalogue_works_in_a_registry(tmp_path, monkeypatch):
    shipped = ROOT / "src" / "efrontier" / "catalogue.json"
    monkeypatch.setattr(assets_mod, "CATALOGUE_FILE", shipped)
    reg = AssetRegistry(tmp_path / "registry.json")
    count = len(json.loads(shipped.read_text(encoding="utf-8"))["assets"])
    assert len(reg.entries()) == len(BUILTIN) + count
    assert reg.get("gold").key == "GLD" and reg.get("bitcoin").key == "BTC"  # built-in names still win
    for spec in load_catalogue(shipped):
        assert reg.get(spec.key) == spec
        for alias in spec.aliases:
            assert reg.get(alias).key == spec.key, f"'{alias}' should lead to {spec.key}"
