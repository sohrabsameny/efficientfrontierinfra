"""Makes the font files in ``src/efrontier/locale/fonts`` from the original fonts.

Needed only after a new text uses a Chinese character that the package has not had before (a test says so), or for a newer
version of a font. Wants ``pip install fonttools brotli`` and three downloads, all under the SIL Open Font License::

    python scripts/fonts.py --vazirmatn DIR --arabic FILE --chinese REGULAR.ttc BOLD.ttc

* ``DIR``: the unpacked npm package ``vazirmatn`` (33.003).
* ``FILE``: Noto Sans Arabic with a weight axis, such as ``noto-sans-arabic-arabic-wght-normal.woff2`` of the npm package
  ``@fontsource-variable/noto-sans-arabic``.
* the two collections: ``NotoSansCJK-Regular.ttc`` and ``NotoSansCJK-Bold.ttc`` of https://github.com/notofonts/noto-cjk.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

LOCALE = Path(__file__).resolve().parent.parent / "src" / "efrontier" / "locale"
OUT = LOCALE / "fonts"
#: The letters, marks, digits and punctuation of Arabic and Persian.
SCRIPT = ("U+0600-061C,U+061E-065F,U+066A-0670,U+0671,U+0679,U+067E,U+0686,U+0688,U+0691,U+0698,U+06A9,U+06AF,U+06BE,U+06C0-06C3,"
          "U+06CC,U+06D2-06D5,U+06F0-06F9,U+200C-200F,U+2010-2011,U+2066-2069,U+FDFC,U+25CC")
WEIGHTS = ((400, "Regular"), (700, "Bold"))


def cut(font, target: Path, unicodes: list[int], features: tuple[str, ...] = ("*",), drop: tuple[str, ...] = ()) -> None:
    """Writes ``font`` with nothing but ``unicodes``."""
    from fontTools import subset

    options = subset.Options(layout_features=list(features), name_IDs=["*"], notdef_outline=True, hinting=False)
    options.drop_tables += ["DSIG", *drop]
    options.flavor = "woff2" if target.suffix == ".woff2" else None
    font.flavor = options.flavor
    part = subset.Subsetter(options)
    part.populate(unicodes=unicodes)
    part.subset(font)
    subset.save_font(font, str(target), options)
    print(f"{target.name}: {target.stat().st_size:,} bytes, {len(font.getBestCmap()):,} characters")


def name(font, family: str, weight: int, style: str) -> None:
    """A family name of its own, so that matplotlib never takes another version of the font."""
    for i, value in {1: family, 2: style, 4: f"{family} {style}", 6: f"{family.replace(' ', '-')}-{style}"}.items():
        font["name"].setName(value, i, 3, 1, 0x409)
    for i in (16, 17, 21, 22):
        font["name"].removeNames(nameID=i)
    bold = weight == 700
    font["OS/2"].usWeightClass = weight
    font["OS/2"].fsSelection = (font["OS/2"].fsSelection & ~0x61) | (0x20 if bold else 0x40)
    font["head"].macStyle = int(bold)


def shorter_lines(font) -> None:
    """Lines of 1.5 em in place of 2.1, as in Vazirmatn. The letters fit, and tables and charts keep their distances."""
    em, os2, hhea = font["head"].unitsPerEm, font["OS/2"], font["hhea"]
    up, down = round(1.02 * em), round(0.48 * em)
    hhea.ascent, hhea.descent, hhea.lineGap = up, -down, 0
    os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap, os2.usWinAscent, os2.usWinDescent = up, -down, 0, up, down


def arabic_script(vazirmatn: Path, arabic: Path) -> None:
    from fontTools.subset import parse_unicodes
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    misc, letters = vazirmatn / "misc", parse_unicodes(SCRIPT)
    cut(TTFont(misc / "Non-Latin/fonts/variable/Vazirmatn-NL[wght].ttf"), OUT / "Vazirmatn.woff2", letters)
    font = TTFont(arabic)
    shorter_lines(font)
    cut(font, OUT / "NotoSansArabic.woff2", letters)
    digits = TTFont(misc / "UI-Farsi-Digits-Non-Latin/fonts/ttf/Vazirmatn-UI-FD-NL-Regular.ttf")
    known, persian = digits.getBestCmap(), {**{0x30 + i: 0x6F0 + i for i in range(10)}, 0x2E: 0x66B, 0x2C: 0x66C, 0x25: 0x66A}
    for table in digits["cmap"].tables:
        if table.isUnicode():
            table.cmap.update({latin: known[own] for latin, own in persian.items()})
    cut(digits, OUT / "PersianDigits.woff2", [*persian, 0x20, 0x2B, 0x2D, 0xD7, 0x2212])
    for weight, style in WEIGHTS:  # for PNG charts
        font = TTFont(misc / f"UI-Non-Latin/fonts/ttf/Vazirmatn-UI-NL-{style}.ttf")
        name(font, "efrontier fa", weight, style)
        cut(font, OUT / f"Vazirmatn-{style}.ttf", letters)
        font = instancer.instantiateVariableFont(TTFont(arabic), {"wght": weight})
        shorter_lines(font)
        name(font, "efrontier ar", weight, style)
        cut(font, OUT / f"NotoSansArabic-{style}.ttf", letters)


def common_characters() -> set[str]:
    """The 3,755 characters that the national standard GB 2312 lists as the most common ones."""
    pairs = (bytes((high, low)) for high in range(0xB0, 0xD8) for low in range(0xA1, 0xFF))
    return {pair.decode("gb2312", errors="ignore") for pair in pairs} - {""}


def chinese(regular: Path, bold: Path) -> None:
    """For PNG charts: the characters of the package's own texts, and in the regular weight the common ones that a visitor
    may type."""
    from fontTools.ttLib import TTCollection

    used = set("".join(json.loads((LOCALE / "zh.json").read_text(encoding="utf-8")).values())) - {"▶", "\n"}
    signs = {chr(c) for c in (*range(0x20, 0x7F), *range(0xA1, 0x100), 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026,
                              0x20AC, 0x2212)} | set("、。〈〉《》「」『』【】〔〕（），．：；？！％～｜＋－＝／＆＠＃＊")
    for (weight, style), path, characters in zip(WEIGHTS, (regular, bold), (used | common_characters() | signs, used | signs)):
        fonts = {f["name"].getDebugName(4).removesuffix(" Bold"): f for f in TTCollection(path).fonts}
        font, narrow = fonts["Noto Sans CJK SC"], fonts["Noto Sans CJK JP"].getBestCmap()[0xB7]
        for table in font["cmap"].tables:
            if table.isUnicode() and table.format != 14:
                table.cmap[0xB7] = narrow  # the dot between two parts of a line, not as wide as a character
        name(font, "efrontier zh", weight, style)
        cut(font, OUT / f"NotoSansSC-{style}.otf", [ord(c) for c in characters], ("kern", "palt", "locl"),
            ("vhea", "vmtx", "VORG", "GPOS", "GSUB", "BASE"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--vazirmatn", type=Path)
    parser.add_argument("--arabic", type=Path)
    parser.add_argument("--chinese", type=Path, nargs=2, metavar=("REGULAR", "BOLD"))
    args = parser.parse_args()
    if bool(args.vazirmatn) != bool(args.arabic) or not (args.arabic or args.chinese):
        parser.error("give --chinese, or --vazirmatn and --arabic together, or all three")
    if args.arabic:
        arabic_script(args.vazirmatn, args.arabic)
    if args.chinese:
        chinese(*args.chinese)


if __name__ == "__main__":
    main()
