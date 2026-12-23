"""Learning in the web app: cards that explain the phrase under the pointer, and the switch that turns them off.

Settings, figures and table columns have Streamlit's own tooltips, filled from the glossary with ``tip``. This
module covers the rest: tabs, menus, options, buttons, chart text, row names and terms inside a sentence. It
mounts ``glossary/hover.js`` as a component without any visible part of its own.
"""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import HOVER_JS, asset_entry, explain, glossary, payload, tip
from efrontier.i18n import tr
from efrontier.webapp.state import workspace

_JS = HOVER_JS.read_text(encoding="utf-8") + """
export default function (component) { return efrontierHover(component.data, component.parentElement); }
"""


def explain_asset(key: str) -> str:
    """The tooltip of an asset's column: its entry, or one made from the registry for an asset the visitor added."""
    spec = None if key in glossary() else workspace().registry.by_key(key)
    return asset_entry(spec).markdown() if spec else explain(key) or tip("asset")


def explain_on_hover() -> None:
    """The switch in the footer, and the hover cards while it is on."""
    if st.toggle(tr("Explain phrases on hover"), True, key="learn_on", persist_state="session", help=tip("explain_hover")):
        mine = [e for e in workspace().registry.entries(include_builtin=False) if e.key not in glossary()]
        cards = st.components.v2.component("efrontier_learn", html="<span></span>", js=_JS)
        cards(data=payload(asset_entry(e) for e in mine), key="learn_cards")
