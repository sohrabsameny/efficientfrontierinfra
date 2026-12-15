#!/usr/bin/env python3
"""GitHub Actions helper for the shared catalogue: check, approve or try an asset suggestion.

Run by ``.github/workflows/catalogue.yml``. It reads the issue from the event file that GitHub
provides (never from text on the command line), writes the comment to post into a file, and exits
with 0 when the suggestion passes, 1 when it does not (the comment says why) and 2 on an
unexpected error.

    python scripts/catalogue_bot.py check   --event "$GITHUB_EVENT_PATH" --comment comment.md
    python scripts/catalogue_bot.py approve --event "$GITHUB_EVENT_PATH" --comment comment.md --message commit.txt
    python scripts/catalogue_bot.py try     --provider yahoo --symbol AAPL
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Mapping

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from efrontier import catalogue as cat  # noqa: E402
from efrontier.assets import AssetSpec, make_key  # noqa: E402
from efrontier.data import default_sources  # noqa: E402
from efrontier.data.base import DataSource  # noqa: E402
from efrontier.errors import EfrontierError  # noqa: E402

FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / cat.ISSUE_TEMPLATE


def review(issue: Mapping[str, Any], sources: Mapping[str, DataSource], form: Mapping[str, Any],
           shared: list[AssetSpec] | None = None, today: date | None = None,
           ) -> tuple[AssetSpec | None, dict | None, list[str]]:
    """Parse, validate and price-check the suggestion in ``issue``: (spec, evidence, problems)."""
    fields = cat.parse_issue_form(str(issue.get("body") or ""), form)
    if not fields:
        return None, None, ["this issue was not created from the asset suggestion form"]
    spec, problems = cat.validate_suggestion(fields, shared)
    if spec is None:
        return None, None, problems
    with tempfile.TemporaryDirectory() as tmp:
        try:
            evidence = cat.check_prices(spec, sources[spec.provider], sources.get("yahoo"), today=today,
                                        cache_dir=Path(tmp))
        except EfrontierError as exc:
            return spec, None, [str(exc)]
    return spec, evidence, []


def _listing(problems: list[str]) -> str:
    return "\n".join(f"- {p}" for p in problems)


def passed_comment(spec: AssetSpec, evidence: Mapping[str, Any]) -> str:
    return (f"**Check passed** for `{spec.key}` (`{spec.source_ref}`, {spec.asset_class}, "
            f"{spec.category_label.lower()}): "
            f"{cat.evidence_text(evidence)}.\n\n"
            "The maintainer can add the `approved` label to put it in the shared catalogue. Every visitor of the "
            "app sees it after the next deployment.")


def rejected_comment(problems: list[str]) -> str:
    return ("**Not accepted yet.**\n\n" + _listing(problems)
            + "\n\nEdit the issue to fix this; the check runs again after each edit.")


def added_comment(spec: AssetSpec, evidence: Mapping[str, Any]) -> str:
    return (f"**Added** `{spec.key}` (`{spec.source_ref}`) to the shared catalogue: {cat.evidence_text(evidence)}. "
            "The app picks it up when it redeploys from the commit below, usually within a few minutes.")


def approve_failed_comment(problems: list[str]) -> str:
    return ("**Could not add this asset.**\n\n" + _listing(problems)
            + "\n\nThe `approved` label was removed. Fix the issue, then add the label again.")


def main(argv: list[str] | None = None, sources: Mapping[str, DataSource] | None = None,
         today: date | None = None, catalogue_path: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("check", "approve"):
        p = sub.add_parser(name)
        p.add_argument("--event", required=True, help="path of the GitHub event JSON")
        p.add_argument("--comment", required=True, help="file to write the comment to")
        p.add_argument("--form", default=str(FORM), help="issue form the suggestion was made with")
        if name == "approve":
            p.add_argument("--message", required=True, help="file to write the commit message to")
    t = sub.add_parser("try", help="check one symbol without an issue")
    t.add_argument("--provider", required=True, choices=list(cat.SHAREABLE_PROVIDERS))
    t.add_argument("--symbol", required=True)
    args = parser.parse_args(argv)
    sources = sources if sources is not None else default_sources()

    if args.cmd == "try":
        try:
            spec = AssetSpec(key=make_key(args.symbol), name=args.symbol, provider=args.provider,
                             symbol=args.symbol, origin="catalogue")
            with tempfile.TemporaryDirectory() as tmp:
                evidence = cat.check_prices(spec, sources[args.provider], sources.get("yahoo"), today=today,
                                            cache_dir=Path(tmp))
        except EfrontierError as exc:
            print(f"not usable: {exc}")
            return 1
        print(f"{spec.source_ref}: {cat.evidence_text(evidence)}")
        return 0

    event = json.loads(Path(args.event).read_text(encoding="utf-8"))
    issue = event.get("issue") or {}
    form = yaml.safe_load(Path(args.form).read_text(encoding="utf-8"))
    shared = None
    if catalogue_path is not None:
        from efrontier.assets import BUILTIN, load_catalogue
        shared = [*BUILTIN, *load_catalogue(catalogue_path)]
    spec, evidence, problems = review(issue, sources, form, shared, today)
    out = Path(args.comment)

    if args.cmd == "check":
        if problems or spec is None or evidence is None:
            out.write_text(rejected_comment(problems), encoding="utf-8")
            return 1
        out.write_text(passed_comment(spec, evidence), encoding="utf-8")
        return 0

    # approve
    if problems or spec is None or evidence is None:
        out.write_text(approve_failed_comment(problems), encoding="utf-8")
        return 1
    try:
        cat.add_entry(spec, evidence, issue.get("html_url"), catalogue_path, today)
    except EfrontierError as exc:
        out.write_text(approve_failed_comment([str(exc)]), encoding="utf-8")
        return 1
    out.write_text(added_comment(spec, evidence), encoding="utf-8")
    number = issue.get("number")
    Path(args.message).write_text(
        f"catalogue: add {spec.key} ({spec.source_ref})\n\n"
        + (f"Suggested in #{number} and approved by the maintainer.\n" if number else ""),
        encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - report anything unexpected as an internal error
        print(f"internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(2)
