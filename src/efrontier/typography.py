"""How text looks in each language: fonts, digits and direction, for the web app, the charts and the HTML pages.

The translated words come from ``i18n``. What is left is done here, in one place, so that no chart has to know about it:

* Arabic and Persian letters come from two open fonts that travel with the package (Noto Sans Arabic, Vazirmatn), as
  data inside the page. Chinese uses the reader's own system fonts, since a Chinese font weighs several megabytes.
* A chart library writes 0 to 9. In Persian a small font draws those as Persian digits, except inside names in Latin
  letters, so ``USD6`` stays ``USD6``.
* Arabic and Persian lines run from right to left even when they begin with a ticker or end with a bracket.
"""

from __future__ import annotations

import base64
import re
import textwrap
from collections.abc import Callable, Iterable
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from functools import lru_cache, wraps
from unicodedata import east_asian_width

from .errors import EfrontierError
from .i18n import FOLDER, FSI, LRM, PDI, RLI, RLM, Number, day, isolated, language, msg, plain, right_to_left, tr

FONTS = FOLDER / "fonts"
SYSTEM = "system-ui, -apple-system, Segoe UI, sans-serif"
CHINESE = "system-ui, -apple-system, PingFang SC, Microsoft YaHei, Noto Sans SC, sans-serif"
#: The characters taken from the fonts for Arabic script, with the marks that steer joining and direction.
SCRIPT = "U+0600-06FF,U+200C-200F,U+2066-2069,U+FDFC"
FILES = {"ar": "NotoSansArabic", "fa": "Vazirmatn"}
MORE = "efrontier zh more"  # the regular Chinese font under a second name, see _register
#: Charts are drawn from left to right everywhere. Their legends are mirrored for a language that runs from right to left,
#: and the words in them turned back, so that a mark stands to the right of its name and the first name at the right end.
RTL_CHARTS = """.js-plotly-plot, #js-plotly-tester { direction:ltr; }
.js-plotly-plot .legend .scrollbox, .js-plotly-plot .legendtext { scale:-1 1; transform-box:fill-box; transform-origin:center; }"""


def font(digits: bool = True, latin: str = "") -> str:
    """The font families for charts in the language in use, best first. ``digits=False`` is for text whose numbers are in
    the digits of the language already: there a 6 belongs to a name such as ``USD6``. ``latin`` is the family for Latin
    letters and digits, where the page has one."""
    code, own = language().code, f'"{latin}", ' if latin else ""
    if code in FILES:
        native = "efrontier digits, " if digits and language().native_digits else ""
        return f"{native}{own}efrontier {code}, {SYSTEM}"
    return own + (CHINESE if code == "zh" else SYSTEM)


@lru_cache(maxsize=None)
def _data(name: str) -> str:
    return base64.b64encode((FONTS / f"{name}.woff2").read_bytes()).decode()


def font_css(also: str | None = None) -> str:
    """The ``@font-face`` rules a page needs in the language in use.

    ``also`` names a font family that is on the page already, such as Streamlit's: its missing letters are added to
    it, so that everything drawn with that family has them, a canvas included.
    """
    lang = language()
    if lang.code not in FILES:
        return ""
    source = f'src:url(data:font/woff2;base64,{_data(FILES[lang.code])}) format("woff2")'
    rules = [f'@font-face{{font-family:"{name}";{source};font-weight:200 900;font-style:normal;unicode-range:{SCRIPT};}}'
             for name in (f"efrontier {lang.code}", also) if name]
    if lang.native_digits:
        rules.append(f'@font-face{{font-family:"efrontier digits";src:url(data:font/woff2;base64,{_data("PersianDigits")}) '
                     'format("woff2");font-weight:200 900;unicode-range:U+0025,U+002C,U+002E,U+0030-0039;}')
    return "\n".join(rules)


def page_css() -> str:
    """The rules that a stand-alone HTML page adds in the language in use. An English page needs none."""
    lang = language()
    if lang.code == "en":
        return ""
    rules = [font_css(), f"body {{ font-family: {font(digits=False)}; }}"]
    if lang.rtl:
        rules.append(RTL_CHARTS + """
th, td { text-align:right; } th:first-child, td:first-child, td.l, th.l { text-align:right; }
ul.warn { padding-left:0; padding-right:20px; } .icon { margin-right:0; margin-left:4px; }
.theme { float:left; } .theme button { margin-left:0; margin-right:4px; }
code { direction:ltr; unicode-bidi:isolate; }""")
    if lang.native_digits:
        rules.append("th, td { font-variant-numeric:normal; }")  # Persian digits of one width stand too far apart
    return "\n".join(rules)


# --------------------------------------------------------------------------- Plotly

_PLACE = re.compile(r"%\{[^}]*\}")
_NUMBER = re.compile(r"%\{(?:[xyz]|customdata(?:\[\d+\])?|marker\.\w+):[^}]*\}")
_KEPT = re.compile(r"(<[^>]*>|%\{[^}]*\})")
_NAMED = re.compile(r"(?:[A-Za-z]\d*|[)}>]) $")  # a name that may be in Latin letters, before its value
_LATIN_WITH_DIGITS = re.compile(r"[A-Za-z][A-Za-z0-9&.,'’+/()=^\-]*(?: [A-Za-z0-9&.,'’+/()=^\-]+)*")
#: Date formats of the charts, where a language puts the parts in another order.
DATES = {"zh": {"%d %b %Y": "%Y年%b%-d日", "%b %Y": "%Y年%b"}}


def _line(text: str) -> str:
    """One line of chart text in the language in use."""
    lang = language()
    for old, new in DATES.get(lang.code, {}).items():
        text = text.replace(f"|{old}}}", f"|{new}}}")
    if not lang.rtl or not text.strip():
        return text
    if lang.native_digits:  # names in Latin letters keep their own digits
        text = "".join(part if _KEPT.fullmatch(part) else _LATIN_WITH_DIGITS.sub(
            lambda m: f'<span style="font-family:{SYSTEM}">{m[0]}</span>' if re.search(r"\d", m[0]) else m[0], part)
            for part in _KEPT.split(text))
    return right_to_left(_NUMBER.sub(lambda m: (RLM if _NAMED.search(text[: m.start()]) else "") + LRM + m[0], text))


def directed(text: str) -> str:
    """Chart text, line by line; what follows ``<extra>`` stays as it is."""
    if not isinstance(text, str) or not text:
        return text
    body, extra, rest = text.partition("<extra>")
    return "<br>".join(x if isolated(x) else _line(x) for x in body.split("<br>")) + extra + rest


def set_chart(fig):
    """Fonts, digits and direction of a Plotly figure in the language in use. English figures stay as they are."""
    lang = language()
    if lang.code == "en":
        return fig
    layout = fig.layout
    family = font(latin="" if layout.font.family else "Source Sans")  # a figure without a font has that of the web app
    fig.update_layout(font_family=family, hoverlabel_font_family=family)
    if lang.native_digits:
        fig.update_layout(separators=lang.decimal + lang.group)
    if layout.title and layout.title.text:
        layout.title.text = directed(layout.title.text)
        # The letters are taller than Latin ones, so the title keeps clear of a legend under it.
        fig.update_layout(title=dict(y=1, yref="container", yanchor="top", pad=dict(t=4)),
                          margin_t=(layout.margin.t or 80) + 6)
        if lang.rtl:
            fig.update_layout(title=dict(x=1, xanchor="right"))
    if lang.rtl and layout.legend.orientation == "h":
        fig.update_layout(legend_x=1, legend_xanchor="right")
    for axis in (*fig.select_xaxes(), *fig.select_yaxes()):
        if axis.title and axis.title.text:
            axis.title.text = directed(axis.title.text)
        for name in ("ticktext", "tickvals"):
            if axis[name] is not None:
                axis[name] = [directed(x) if isinstance(x, str) else x for x in axis[name]]
        if axis.categoryarray is not None:
            axis.categoryarray = [directed(x) for x in axis.categoryarray]
    for note in layout.annotations or ():
        note.text = directed(note.text)
    for menu in layout.updatemenus or ():
        for button in menu.buttons or ():
            button.label = directed(button.label)
    for trace in (*fig.data, *(t for frame in fig.frames or () for t in frame.data)):
        _set_trace(trace)
    for frame in fig.frames or ():
        for note in (frame.layout.annotations or ()) if frame.layout else ():
            note.text = directed(note.text)
    return fig


def _set_trace(trace) -> None:
    import numpy as np

    for name in ("name", "hovertemplate", "text", "hovertext", "x", "y", "customdata"):
        try:
            value = trace[name]
        except (KeyError, ValueError):
            continue
        if isinstance(value, str):
            trace[name] = directed(value)
        elif value is not None and not isinstance(value, (int, float)):
            cells = np.asarray(value, dtype=object)
            if any(isinstance(v, str) for v in cells.ravel()[:400]):
                flat = [directed(v) if isinstance(v, str) else v for v in cells.ravel()]
                trace[name] = np.array(flat, dtype=object).reshape(cells.shape)


#: Words of the chart library's own buttons, by language.
BUTTONS = {
    "ar": {"Download plot as a PNG": "تنزيل الرسم بصيغة PNG", "Download plot": "تنزيل الرسم", "Zoom": "تكبير",
           "Pan": "تحريك", "Box Select": "تحديد بمستطيل", "Lasso Select": "تحديد حر", "Zoom in": "تكبير",
           "Zoom out": "تصغير", "Autoscale": "ملاءمة تلقائية", "Reset axes": "إعادة ضبط المحاور",
           "Reset axis": "إعادة ضبط المحور", "Double-click to zoom back out": "انقر نقرًا مزدوجًا للرجوع إلى العرض الكامل",
           "Click to enter Plot title": "", "Taking snapshot - this may take a few seconds": "يجري التقاط الصورة وقد يستغرق ذلك ثوانيَ"},
    "zh": {"Download plot as a PNG": "下载为 PNG 图片", "Download plot": "下载图表", "Zoom": "缩放", "Pan": "平移",
           "Box Select": "框选", "Lasso Select": "套索选择", "Zoom in": "放大", "Zoom out": "缩小", "Autoscale": "自动缩放",
           "Reset axes": "重置坐标轴", "Reset axis": "重置坐标轴", "Double-click to zoom back out": "双击恢复原始视图",
           "Click to enter Plot title": "", "Taking snapshot - this may take a few seconds": "正在生成图片，可能需要几秒"},
    "fa": {"Download plot as a PNG": "دریافت نمودار به‌صورت PNG", "Download plot": "دریافت نمودار", "Zoom": "بزرگ‌نمایی",
           "Pan": "جابه‌جایی", "Box Select": "انتخاب کادری", "Lasso Select": "انتخاب آزاد", "Zoom in": "نزدیک‌تر",
           "Zoom out": "دورتر", "Autoscale": "اندازه خودکار", "Reset axes": "بازنشانی محورها",
           "Reset axis": "بازنشانی محور", "Double-click to zoom back out": "برای بازگشت به نمای کامل دوبار کلیک کنید",
           "Click to enter Plot title": "", "Taking snapshot - this may take a few seconds": "در حال گرفتن تصویر؛ چند ثانیه طول می‌کشد"},
}
_DAYS = {"ar": ["الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"],
         "zh": ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"],
         "fa": ["یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه"]}


def chart_config(config: dict | None = None) -> dict:
    """The options of a Plotly chart, with its buttons and dates in the language in use."""
    lang = language()
    if lang.code == "en":
        return dict(config or {})
    months = [f"{m}月" for m in lang.months] if lang.code == "zh" else list(lang.months)
    form = {"days": _DAYS[lang.code], "shortDays": _DAYS[lang.code], "months": months, "shortMonths": months,
            "date": "%Y/%m/%d", "decimal": lang.decimal, "thousands": lang.group}
    if lang.code == "zh":
        form.update(year="%Y年", month="%Y年%b", dayMonth="%b%-d日", dayMonthYear="%Y年%b%-d日")
    return {**(config or {}), "locale": lang.code, "locales": {lang.code: {"dictionary": BUTTONS[lang.code], "format": form}}}


# --------------------------------------------------------------------------- matplotlib


@lru_cache(maxsize=None)
def _register() -> bool:
    """Makes the packaged fonts known to matplotlib. True when matplotlib shapes Arabic script on its own."""
    import matplotlib
    from matplotlib import font_manager

    known = font_manager.fontManager
    for path in sorted(FONTS.glob("*.[ot]tf")):
        known.addfont(str(path))
    # The bold Chinese font has the characters of the package's own texts. Any other one in a title is drawn as in a text.
    regular = next(f for f in known.ttflist if f.name == "efrontier zh" and f.weight == 400)
    known.ttflist += [replace(regular, name=MORE, weight=weight) for weight in (400, 700)]
    return tuple(int(x) for x in matplotlib.__version__.split(".")[:2]) >= (3, 11)


@contextmanager
def png_fonts():
    """matplotlib's fonts for the language in use."""
    import matplotlib

    code = language().code
    if code == "en":
        yield
        return
    _register()
    families = [f"efrontier {code}"]
    if code == "zh":  # then the reader's own fonts, for rare characters
        families += ["PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", "Noto Sans SC", "SimHei", MORE]
    known = {f.name for f in matplotlib.font_manager.fontManager.ttflist}
    with matplotlib.rc_context({"font.family": [f for f in families if f in known] + ["DejaVu Sans"]}):
        yield


def png_text(text: str) -> str:
    """Text for a PNG chart: from right to left where the language is, and shaped where matplotlib cannot do it."""
    if not language().rtl or not isinstance(text, str) or not text.strip():
        return text
    if _register():
        return "\n".join(line if line.startswith("\u200f") else "\u200f" + line for line in text.split("\n"))
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
    except ImportError as exc:
        raise EfrontierError(msg("PNG charts in Arabic and Persian need matplotlib 3.11 or newer, or the packages "
                                 "arabic-reshaper and python-bidi")) from exc
    shape = arabic_reshaper.ArabicReshaper({"delete_harakat": False}).reshape
    return "\n".join(plain(get_display(shape(_embedded(line)), base_dir="R")) for line in text.split("\n"))


def _embedded(text: str) -> str:
    """The marks around a part of a line in the older form that python-bidi knows. A name such as ``PSR(0)`` gets them too."""
    text = re.sub(r"[A-Za-z][\w.^]*\([^()\u0600-\u06ff]*\)", "\u202a\\g<0>\u202c", text)
    text = re.sub(f"{FSI}(?=[^A-Za-z\u0600-\u06ff{PDI}]*[\u0600-\u06ff])", "\u202b", text)
    return text.translate({ord(FSI): "\u202a", 0x2066: "\u202a", ord(RLI): "\u202b", ord(PDI): "\u202c"})


#: Pieces of a Chinese text between which a line may end: never before a closing mark, after an opening one or in a word.
_PIECE = re.compile(r"[（“‘《]*(?:[!-~]+|.)[），。、；：？！”’》…]*\s*", re.S)


def _room(text: str) -> float:
    """The room a text takes in a PNG chart, in Latin letters."""
    lang = language()
    if lang.code == "zh":
        return sum(1.8 if east_asian_width(c) in "WF" else 1 for c in text)
    return len(plain(text)) * (0.8 if lang.rtl else 1)


def _filled(pieces: Iterable[str], width: float, between: str = "") -> list[str]:
    lines: list[str] = []
    for piece in pieces:
        longer = f"{lines[-1]}{between}{piece}" if lines else piece
        if lines and _room(longer.rstrip()) <= width:
            lines[-1] = longer
        else:
            lines.append(piece)
    return lines


def wrapped(text: str, width: float) -> str:
    """Text for a PNG chart in lines that take the room of ``width`` Latin letters at most, broken between words."""
    if language().code == "zh":
        return "\n".join(line.strip() for line in _filled(_PIECE.findall(text), width)) or text
    return "\n".join(textwrap.wrap(text, int(width / _room("x")), break_long_words=False)) or text


def wrapped_parts(text: str, width: float) -> str:
    """The same for a line made by ``dotted``, broken between its parts. A long part is broken only in Chinese."""
    dot = language().dot
    lines = _filled(text.split(dot), width, dot)
    return "\n".join(wrapped(x, width) if language().code == "zh" and _room(x) > width else x for x in lines)


def set_png(fig) -> None:
    """Texts, ticks and distances of a PNG chart in the language in use. English charts stay as they are."""
    from matplotlib.text import Text

    lang = language()
    if lang.code == "en":
        return
    _set_ticks(fig)
    if len(fig.texts) > 1:  # letters are taller than Latin ones: the line under the title moves down where it is close
        title, below = fig.texts[:2]
        lowest = title.get_position()[1] - 1.6 * title.get_fontsize() / 72 / fig.get_figheight()
        below.set_y(min(below.get_position()[1], lowest))
    if any("\n" in ax.get_ylabel() for ax in fig.axes):  # two lines beside an axis need more room too
        for ax in fig.axes:
            x, y, width, height = ax.get_position().bounds
            ax.set_position((x + 0.015, y, width - 0.015, height))
    if lang.rtl:  # the titles start at the right
        for text in fig.texts:
            x, _ = text.get_position()
            text.set_x(1.0 - x if x > 0.5 else 0.96)
            text.set_ha("left" if text.get_ha() == "right" else "right")
    for text in fig.findobj(Text):
        text.set_text(png_text(text.get_text()))
        if "\n" in text.get_text():
            text.set_linespacing(1.0 if lang.rtl and _register() else 1.5)  # the fonts for Arabic script have tall lines


def _set_ticks(fig) -> None:
    """The dates and numbers that matplotlib writes along an axis itself."""
    from matplotlib.dates import AutoDateFormatter
    from matplotlib.ticker import Formatter, ScalarFormatter

    class Translated(Formatter):
        def __init__(self, own: Formatter, words: Callable[[str], str]):
            self.own, self.words = own, words

        def set_axis(self, axis):
            super().set_axis(axis)
            self.own.set_axis(axis)

        def set_locs(self, locs):
            self.own.set_locs(locs)

        def __call__(self, x, pos=None):
            return self.words(self.own(x, pos))

    def date_words(text: str) -> str:
        if not re.fullmatch(r"\d{4}-\d\d(-\d\d)?", text):  # a year
            return tr(Number(text)) + ("年" if language().code == "zh" else "")
        whole = len(text) == 10
        return tr(day(date.fromisoformat(text if whole else f"{text}-01"), "%d %b %Y" if whole else "%b %Y"))

    for axis in (a for ax in fig.axes for a in (ax.xaxis, ax.yaxis)):
        own = axis.get_major_formatter()
        if isinstance(own, AutoDateFormatter):
            axis.set_major_formatter(Translated(own, date_words))
        elif isinstance(own, ScalarFormatter) and language().native_digits:
            axis.set_major_formatter(Translated(own, lambda text: tr(Number(text))))
        elif not _register():  # it would draw a mark for the direction as a letter
            axis.set_major_formatter(Translated(own, plain))


def in_png(draw: Callable) -> Callable:
    """Draws a PNG chart with the fonts of the language in use."""

    @wraps(draw)
    def run(*args, **kwargs):
        with png_fonts():
            return draw(*args, **kwargs)

    return run
