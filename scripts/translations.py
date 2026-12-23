"""What is still to translate, and what no longer has an original.

The web app's texts are translated in ``src/efrontier/locale/<language>.json`` (English text to translation), the glossary in
``src/efrontier/glossary/terms/<language>/`` and the guides in ``src/efrontier/docs/``. Run from the repository root::

    python scripts/translations.py              # what is missing or odd, for every language
    python scripts/translations.py fa           # for one language
    python scripts/translations.py --texts      # every English text, as JSON

The tests fail while this script has something to say.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "efrontier"
sys.path.insert(0, str(ROOT / "src"))

from efrontier import glossary  # noqa: E402
from efrontier.assets import BUILTIN  # noqa: E402
from efrontier.i18n import GUIDES, LANGUAGES, catalogue, guide_headings, speaking  # noqa: E402

MARKS = {"tr", "msg", "N_", "form"}
_PLACE = re.compile(r"(?<!%)\{(\w+)(?:\|[^{}]*)?\}")
_VALUE = re.compile(r"(?<!%)\{\w+\}")
_CHART = re.compile(r"%\{([^}|]*)[^}]*\}")


def texts() -> dict[str, str]:
    """Every English text of the package that a visitor can see, and the first file that has it."""
    out: dict[str, str] = {}
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in MARKS and node.args):
                for text in _constants(node.args[0]):
                    out.setdefault(text, str(path.relative_to(SRC)))
    shared = json.loads((SRC / "catalogue.json").read_text(encoding="utf-8"))["assets"]
    for name, notes in [*((a.name, a.notes) for a in BUILTIN), *((a["name"], a.get("notes")) for a in shared)]:
        for text in (name, notes):
            if text:
                out.setdefault(text, "catalogue.json")
    return {t: where for t, where in out.items() if _CHART.sub("", _VALUE.sub("", t)).strip("*")}  # punctuation and spaces differ too


def _constants(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        return _constants(node.body) + _constants(node.orelse)
    return []


def places(text: str) -> list[str]:
    """The names in braces of a text, each once, and the values of a chart."""
    return sorted(set(_PLACE.findall(text)) | set(_CHART.findall(text)))


def problems(code: str, known: dict[str, str] | None = None) -> list[str]:
    """What is wrong with the translations into one language."""
    known = known if known is not None else texts()
    have = catalogue(code)
    out = [f"not translated ({where}): {text!r}" for text, where in known.items() if not have.get(text)]
    out += [f"no such English text: {text!r}" for text in have if text not in known]
    for text in known:
        if have.get(text) and not set(places(have[text])) <= set(places(text)):
            out.append(f"a value that the English text does not have: {text!r} -> {have[text]!r}")
        elif have.get(text):
            lost = set(places(text)) - set(places(have[text])) - _counts(text)
            if lost:
                out.append(f"without {', '.join(sorted(lost))}: {text!r} -> {have[text]!r}")
    english = glossary.glossary()
    with speaking(code):
        for key, entry in glossary.glossary().items():
            if entry.paragraphs == english[key].paragraphs:
                out.append(f"glossary entry not translated: {key} ({english[key].topic})")
            elif len(entry.paragraphs) != len(english[key].paragraphs):
                out.append(f"glossary entry with other paragraphs than the English one: {key}")
    for guide in GUIDES:
        if not (SRC / "docs" / f"{guide}.{code}.md").is_file():
            out.append(f"guide not translated: {guide}")
    if len(guide_headings(code)) != len(guide_headings("en")):
        out.append("guides with other headings than the English ones")
    return out


def _counts(text: str) -> set[str]:
    """Values that only choose a word: a language without that plural may leave them out."""
    chosen = set(re.findall(r"\{(\w+)\|", text))
    shown = {m for m in re.findall(r"(?<!%)\{(\w+)\}", text)}
    return chosen - shown


def main(argv: list[str]) -> int:
    if "--texts" in argv:
        print(json.dumps(texts(), ensure_ascii=False, indent=1))
        return 0
    known, count = texts(), 0
    for code in argv or [c for c in LANGUAGES if c != "en"]:
        found = problems(code, known)
        count += len(found)
        print(f"{code}: {len(known)} texts, {len(found)} to look at")
        for line in found:
            print(f"  {line}")
    return 1 if count else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
