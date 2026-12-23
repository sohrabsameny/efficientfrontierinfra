"""The language of the web app: how it is chosen, the switch in the header, and what the page itself needs to know.

A page view speaks the language that the visitor picked, else the one in the address (``?lang=fa``), else the one a
cookie remembers from an earlier visit, else the browser's, else English. ``page.js`` sets the direction of the page, adds
the style sheet and the fonts, translates Streamlit's own words and sorts the tables of ``display.py``.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from pathlib import Path

import streamlit as st

from efrontier.glossary import tip
from efrontier.i18n import LANGUAGES, N_, best_language, catalogue, language, set_language, speaking, tr
from efrontier.typography import RTL_CHARTS, font_css

COOKIE = "efrontier_language"
PAGE_JS = Path(__file__).with_name("page.js")
PAGE_CSS = Path(__file__).with_name("page.css")
_JS = PAGE_JS.read_text(encoding="utf-8") + """
export default function mounted(component) {
  const { guess } = component.data, kept = (document.cookie.match(/(?:^|; )efrontier_language=(\\w+)/) || [])[1];
  if (guess && kept && kept !== guess) component.setTriggerValue("kept", kept);  // see _kept
  return efrontierPage(component.data);
}
"""


def choose_language() -> None:
    """Sets the language of this page view. Comes before anything is shown."""
    state = st.session_state
    asked = st.query_params.get("lang", "")
    if asked in LANGUAGES and state.get("_language_asked") != asked:
        state["_language_asked"] = state["language"] = asked
        state["_language_guessed"] = False
    if state.get("language") not in LANGUAGES:
        saved = st.context.cookies.get(COOKIE)
        state["_language_guessed"] = saved not in LANGUAGES
        state["language"] = best_language(st.context.locale) if state["_language_guessed"] else saved
    set_language(state["language"])
    state["_language_shown"] = state["language"]


def _picked() -> None:
    state = st.session_state
    state["_language_picked"], state["_language_guessed"] = True, False
    if "lang" in st.query_params:
        st.query_params["lang"] = state["_language_asked"] = state["language"]
    _keep_choices(state.get("_language_shown", "en"), state["language"])


def _kept() -> None:
    """The page has found the choice of an earlier visit. Community Cloud withholds the cookie from the app, so that the
    language is a guess at first, but not from the page."""
    state = st.session_state
    kept, guessed = state["page_language"]["kept"], state.get("_language_guessed")
    state["_language_guessed"] = False
    if guessed and kept in LANGUAGES:
        state["language"] = kept
        _keep_choices(state.get("_language_shown", "en"), kept)


def _keep_choices(before: str, now: str) -> None:
    """The page knows the choice in a list, and the open tab, by its text. That text is about to change, so every choice is
    set again by its value; else each list would fall back to its first option."""
    state = st.session_state
    tabs = state.get("_tabs", {})
    for key in list(state):
        value = state[key]
        if key.startswith("_") or key == "language":
            continue
        if key in tabs:
            with speaking(before):
                name = next((n for n in tabs[key] if tr(n) == value), None)
            if name:
                with speaking(now):
                    state[key] = tr(name)
        elif isinstance(value, (str, int, float, date, list, tuple)) and not isinstance(value, bool):  # a bool may be a button
            state[key] = value


def tabs(names: Iterable[str], key: str) -> list:
    """Tabs with English ``names``, shown in the language in use. The open one stays open when the language changes."""
    names = tuple(names)
    st.session_state.setdefault("_tabs", {})[key] = names
    return st.tabs([tr(n) for n in names], key=key, on_change="rerun")


def language_switch() -> None:
    """The choice of language, in the header. Every language stands there in its own script."""
    with st.container(key="efrontier_language"):
        st.selectbox("Language · اللغة · 语言 · زبان", list(LANGUAGES), format_func=lambda c: LANGUAGES[c].name, key="language",
                     label_visibility="collapsed", on_change=_picked, help=tip("language"))


def dress_page() -> None:
    """The page's direction, style, fonts and Streamlit's own words in the language in use."""
    lang = language()
    css = PAGE_CSS.read_text(encoding="utf-8")
    if lang.code != "en":
        css = "\n".join([font_css(also="Source Sans"), css, RTL_CHARTS if lang.rtl else ""])
    words = catalogue(lang.code)
    page = st.components.v2.component("efrontier_page", html="<span></span>", js=_JS)
    page(key="page_language", on_kept_change=_kept, data={
        "code": "zh-Hans" if lang.code == "zh" else lang.code, "rtl": lang.rtl, "css": css,
        "guess": lang.code if st.session_state.get("_language_guessed") else "",
        "digits": [*lang.digits, lang.decimal, lang.group, lang.percent, "−"] if lang.native_digits else [],
        "cookie": f"{COOKIE}={lang.code}" if st.session_state.get("_language_picked") else "",
        "words": {w: words[w] for w in STREAMLIT if words.get(w, w) != w},
        "patterns": [[text, words[text]] for text in STREAMLIT_PATTERNS if text in words],
    })


#: Streamlit's own words that visitors of this app can meet. They are translated like any other text of the app.
STREAMLIT = (
    N_("No results"), N_("No options to select"), N_("Choose an option"), N_("Choose options"), N_("Select all"), N_("Clear all"),
    N_("Clear value"), N_("Upload"), N_("Drag and drop a file here"), N_("Add files"), N_("Browse files"),
    N_("Drag and drop file here"), N_("20MB"), N_("Increment"), N_("Decrement"), N_("Show password"), N_("Hide password"),
    N_("Invalid input."), N_("Enter"),
    N_("Fullscreen"), N_("Close fullscreen"), N_("Download as CSV"), N_("Search"), N_("Show/hide columns"), N_("Add row"),
    N_("Delete row(s)"), N_("Clear selection"), N_("Close Search"), N_("Previous Result"), N_("Next Result"),
    N_("Sort ascending"), N_("Sort descending"), N_("Format"), N_("Autosize"), N_("Pin column"), N_("Unpin column"),
    N_("Hide column"), N_("Copy column name"), N_("Automatic"), N_("Localized"), N_("Plain"), N_("Compact"), N_("Dollar"),
    N_("Euro"), N_("Yen"), N_("Percent"), N_("Scientific"), N_("Accounting"), N_("Loading..."), N_("Copy to clipboard"),
    N_("Copied"), N_("Rerun"), N_("Running..."), N_("Stop"), N_("Print"), N_("Theme"), N_("System"), N_("Light"), N_("Dark"),
    N_("Main menu"), N_("Record screen"), N_("Settings"), N_("About"), N_("Made with Streamlit v"), N_("Close"), N_("Dismiss"),
    N_("Cancel"), N_("Skip to main content"),
    N_("Scroll tabs left"), N_("Scroll tabs right"), N_("Connecting"), N_("Please wait..."), N_("Empty"), N_("None"), N_("yyyy"),
    N_("mm"), N_("dd"), N_("Choose date"), N_("Previous month"), N_("Next month"),
    N_("Number is above the allowed range."), N_("Number is below the allowed range."), N_("App pages"), N_("Open"), N_("Help"),
    N_("Link to heading"), N_("Selected values"), N_("file upload"), N_("Show toolbar"),
    # the buttons that Community Cloud adds to the header
    N_("Share"), N_("favorite"), N_("edit"), N_("source"),
    # recording the screen, from the menu
    N_("Cancel recording"), N_("Stop recording"), N_("Record a screencast"),
    N_("This will record a video with the contents of your screen, so you can easily share what you're seeing with others."),
    N_("Also record audio"), N_("Press"), N_("any time to stop recording."), N_("Start recording!"),
    N_("Due to limitations with some browsers, this feature is only supported on recent desktop versions of Chrome, Firefox, and Edge."),
    N_("Next steps"), N_("Preview your video below:"), N_("Save video to disk"), N_("This video is encoded in the"), N_("WebM format"),
    N_(", which is only supported by newer video players. You can also play it by dragging the file directly into your browser."),
    N_("Share your video with the world on Twitter, LinkedIn, YouTube, or just plain email!"),
    # a lost connection, and an address without a page
    N_("Connection error"), N_("Streamlit server is not responding. Are you connected to the internet?"), N_("Page not found"),
    N_("The page that you have requested does not seem to exist. Running the app's main page."),
)
#: Those with something of their own inside.
STREAMLIT_PATTERNS = (
    N_("{size} per file • {types}"), N_("{size} per file"), N_("Press {key} to apply"), N_("Press {key} to submit form"),
    N_("Select {n} matches"),
    N_("Help for {name}"), N_("Remove {name}"), N_("{n} options available."), N_("Choose date, {name}"),
    N_("year, {name}"), N_("month, {name}"), N_("day, {name}"), N_("{action}: {name}"), N_("{n} more"), N_("Step {n}"),
    N_("Shortcut {key}"),
    N_("You can only select up to {n} options. Remove an option first."),
    N_("Number is above the allowed range. Please enter a value less than or equal to {high}."),
    N_("Number is below the allowed range. Please enter a value greater than or equal to {low}."),
    N_("Number is outside the allowed range. Please enter a value between {low} and {high}."),
    N_("You have requested page /{page}, but no corresponding file was found in the app's pages/ directory. Running the app's main page."),
)
