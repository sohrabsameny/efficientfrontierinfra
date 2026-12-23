"""Glossary: every term of the app, by topic or by search. The same texts as the tooltips and the hover cards."""

from __future__ import annotations

import streamlit as st

from efrontier.glossary import TOPICS, glossary, search, tip
from efrontier.i18n import tr

entries = glossary()
st.title(tr("Glossary"), help=tip("glossary"))
st.caption(tr("{n} terms, each explained in at least two short paragraphs with a link to read more. The same texts "
              "appear when the pointer rests on a phrase anywhere in the app. Read a topic from top to bottom as a "
              "short course, or search for a word.", n=len(entries)))
c1, c2 = st.columns(2, gap="large")
query = c1.text_input(tr("Search the glossary"), key="glossary_query", placeholder=tr("Sharpe ratio, wash sale, "
                                                                                      "basis point ..."),
                      help=tip("glossary", tr("Leave it empty to read a topic. The search covers names, "
                                              "abbreviations and the texts.")))
topic = c2.selectbox(tr("Topic"), list(TOPICS), format_func=lambda k: tr(TOPICS[k]), key="glossary_topic", persist_state="session",
                     help=tip("glossary", tr("Topics run from the frontier itself to finding your way in the app.")))

if query.strip():
    found = search(query)
    heading = tr("{n} {n|result|results}", n=len(found))
    if not found:
        st.info(tr("Nothing found. Try a shorter word, or read a topic."), icon=":material/search_off:")
else:
    found = [e for e in entries.values() if e.topic == topic]
    heading = tr(TOPICS[topic])
if found:
    st.subheader(heading, anchor=False, help=tip("glossary"))
    st.markdown("\n\n".join(f"#### {e.title}\n\n{e.markdown(title=False)}" for e in found))
