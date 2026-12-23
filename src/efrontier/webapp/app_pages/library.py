"""Your assets: preview, remove, export, import and share the assets you added."""

from __future__ import annotations

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from efrontier import __version__
from efrontier import catalogue as cat
from efrontier.assets import CATEGORIES
from efrontier.errors import EfrontierError
from efrontier.glossary import tip
from efrontier.i18n import day, listing, msg, sentences, shown, tr
from efrontier.plotting import DARK, LIGHT
from efrontier.webapp.components import dark_mode, share_link
from efrontier.webapp.state import PUBLIC, page_path, privacy_note, queue_asset, workspace
from efrontier.webapp.display import show_chart, show_table

ws = workspace()
COLUMNS = {"key": (tr("Key"), "key"), "name": (tr("Name"), "name"), "category": (tr("Category"), "category"),
           "type": (tr("Type"), "type"), "source": (tr("Source"), "source"), "currency": (tr("Priced in"), "priced_in"),
           "added": (tr("Added"), "added_date"), "from": (tr("From@@origin"), "origin"), "aliases": (tr("Aliases"), "aliases")}


def columns(frame: pd.DataFrame) -> dict:
    return {c: st.column_config.Column(COLUMNS[c][0], help=tip(COLUMNS[c][1])) for c in frame.columns}


st.title(tr("Your assets"), help=tip("your_assets"))
st.caption(privacy_note())

mine = ws.registry.entries(include_builtin=False)
if not mine:
    st.info(tr("You have not added any assets yet."), icon=":material/info:")
    st.page_link(page_path("add_assets"), label=tr("Add an asset"), icon=":material/add_circle:")
else:
    frame = pd.DataFrame([{
        "key": e.key, "name": e.name, "category": e.category_label, "type": e.instrument_type, "source": e.source_ref,
        "currency": e.currency or "", "added": str(e.added_at)[:10] if getattr(e, "added_at", None) else "",
    } for e in mine])
    event = show_table(frame, key="lib_table", on_select="rerun", selection_mode="single-row",
                         column_config=columns(frame), alt=tr("Assets you added"))
    rows = event.selection.rows if event is not None else []
    if not rows:
        st.caption(tr("Select a row to preview the asset's prices, use it, suggest it for the shared catalogue or "
                      "remove it."))
    else:
        spec = mine[rows[0]]
        series = None
        with st.container(border=True):
            st.markdown(f"**{spec.key}** · {shown(spec.name)} · {spec.source_ref}")
            try:
                with st.spinner(tr("Loading prices...")):
                    _, series = ws.series_of(spec.key)
            except EfrontierError as exc:
                st.error(tr(exc), icon=":material/error:")
            else:
                s = series.summary()
                span = {"n": s["observations"], "first": day(s["first_date"]), "last": day(s["last_date"])}
                st.caption(tr("{n} prices, {first} to {last}, in {currency}", **span, currency=series.currency)
                           if series.currency else tr("{n} prices, {first} to {last}", **span))
                t = DARK if dark_mode() else LIGHT
                fig = go.Figure(go.Scatter(x=series.prices.index, y=series.prices.values, mode="lines",
                                           line=dict(color=t["series1"], width=2), name=spec.key))
                fig.update_layout(height=280, margin=dict(l=50, r=20, t=10, b=30), paper_bgcolor=t["surface"],
                                  plot_bgcolor=t["surface"], font=dict(color=t["ink"]),
                                  yaxis=dict(gridcolor=t["grid"]), xaxis=dict(gridcolor=t["grid"]))
                show_chart(fig, theme=None, config={"displaylogo": False}, alt=tr("Prices of {key}", key=spec.key))
            notes = (spec.meta or {}).get("warnings") or []
            for note in notes:
                st.caption(tr("Import note: {note}", note=note))
            share_note = None
            with st.container(horizontal=True):
                if st.button(tr("Use on the Frontier page"), icon=":material/show_chart:", key="lib_use"):
                    queue_asset(spec.key)
                    st.switch_page(page_path("frontier"))
                share_note = share_link(spec, series, [e for e in ws.registry.entries() if e.shared])
                with st.popover(tr("Remove"), icon=":material/delete:"):
                    st.markdown(tr("Remove **{key}** and its imported data?", key=spec.key) if spec.provider == "manual"
                                else tr("Remove **{key}**?", key=spec.key))
                    if st.button(tr("Remove"), type="primary", key="lib_remove"):
                        ws.remove_asset(spec.key)
                        st.toast(tr("Removed {key}", key=spec.key), icon=":material/delete:")
                        st.rerun()
            if share_note:
                st.caption(share_note)

st.subheader(tr("Export and import"), help=tip("export_import"))
st.markdown(sentences(tr("A bundle is one JSON file with your assets and the data you imported."),
                      tr("Download it before you close this page, and import it next time.") if PUBLIC
                      else tr("Use it to move your assets to another machine.")))
with st.container(horizontal=True):
    st.download_button(tr("Export your assets (JSON)"), data=lambda: json.dumps(ws.export_bundle(), indent=2),
                       file_name=f"efrontier_assets_v{__version__}.json", mime="application/json",
                       on_click="ignore", icon=":material/download:", disabled=not mine, key="lib_export")
bundle = st.file_uploader(tr("Import a bundle"), type=["json"], key="lib_bundle", help=tip("export_import"))
if bundle is not None:
    overwrite = st.checkbox(tr("Replace assets with the same key"), key="lib_overwrite", help=tip("export_import"))
    if st.button(tr("Import"), type="primary", icon=":material/upload:", key="lib_import"):
        try:
            keys = ws.import_bundle(bundle.getvalue(), overwrite=overwrite)
        except EfrontierError as exc:
            st.error(tr(exc), icon=":material/error:")
        else:
            st.success(tr("Imported {n} assets: {keys}", n=len(keys), keys=listing(keys) if keys else msg("none")),
                       icon=":material/check_circle:")

with st.expander(tr("Built-in and shared assets"), icon=":material/public:"):
    rank = {c: i for i, c in enumerate(CATEGORIES)}
    shared = sorted((e for e in ws.registry.entries() if e.shared),
                    key=lambda e: (rank.get(e.category or "other", len(rank)), e.key.lower()))
    st.caption(tr("Everyone can use these. The shared catalogue grows from visitors' suggestions that the maintainer "
                  "approves: [suggestions on GitHub]({SUGGESTIONS_URL}).", SUGGESTIONS_URL=cat.SUGGESTIONS_URL))
    frame = pd.DataFrame([{"category": e.category_label, "key": e.key, "name": e.name, "type": e.instrument_type,
                           "source": e.source_ref,
                           "from": msg("built in") if e.origin == "builtin" else msg("shared catalogue"),
                           "aliases": ", ".join(e.aliases)} for e in shared])
    show_table(frame, column_config=columns(frame), alt=tr("Built-in and shared assets"))
