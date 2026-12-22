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
from efrontier.plotting import DARK, LIGHT
from efrontier.webapp.components import dark_mode, share_link
from efrontier.webapp.state import PUBLIC, page_path, privacy_note, queue_asset, workspace

ws = workspace()
COLUMNS = {"key": ("Key", "key"), "name": ("Name", "name"), "category": ("Category", "category"), "type": ("Type", "type"),
           "source": ("Source", "source"), "currency": ("Priced in", "priced_in"), "added": ("Added", "added_date"),
           "from": ("From", "origin"), "aliases": ("Aliases", "aliases")}


def columns(frame: pd.DataFrame) -> dict:
    return {c: st.column_config.Column(COLUMNS[c][0], help=tip(COLUMNS[c][1])) for c in frame.columns}


st.title("Your assets", help=tip("your_assets"))
st.caption(privacy_note())

mine = ws.registry.entries(include_builtin=False)
if not mine:
    st.info("You have not added any assets yet.", icon=":material/info:")
    st.page_link(page_path("add_assets"), label="Add an asset", icon=":material/add_circle:")
else:
    frame = pd.DataFrame([{
        "key": e.key, "name": e.name, "category": e.category_label, "type": e.instrument_type, "source": e.source_ref,
        "currency": e.currency or "", "added": str(e.added_at)[:10] if getattr(e, "added_at", None) else "",
    } for e in mine])
    event = st.dataframe(frame, key="lib_table", on_select="rerun", selection_mode="single-row", hide_index=True,
                         column_config=columns(frame), alt="Assets you added")
    rows = event.selection.rows if event is not None else []
    if not rows:
        st.caption("Select a row to preview the asset's prices, use it, suggest it for the shared catalogue or "
                   "remove it.")
    else:
        spec = mine[rows[0]]
        series = None
        with st.container(border=True):
            st.markdown(f"**{spec.key}** · {spec.name} · {spec.source_ref}")
            try:
                with st.spinner("Loading prices..."):
                    _, series = ws.series_of(spec.key)
            except EfrontierError as exc:
                st.error(str(exc), icon=":material/error:")
            else:
                s = series.summary()
                st.caption(f"{s['observations']} prices, {s['first_date']} to {s['last_date']}"
                           + (f", in {series.currency}" if series.currency else ""))
                t = DARK if dark_mode() else LIGHT
                fig = go.Figure(go.Scatter(x=series.prices.index, y=series.prices.values, mode="lines",
                                           line=dict(color=t["series1"], width=2), name=spec.key))
                fig.update_layout(height=280, margin=dict(l=50, r=20, t=10, b=30), paper_bgcolor=t["surface"],
                                  plot_bgcolor=t["surface"], font=dict(color=t["ink"]),
                                  yaxis=dict(gridcolor=t["grid"]), xaxis=dict(gridcolor=t["grid"]))
                st.plotly_chart(fig, theme=None, config={"displaylogo": False}, alt=f"Prices of {spec.key}")
            notes = (spec.meta or {}).get("warnings") or []
            for n in notes:
                st.caption(f"Import note: {n}")
            share_note = None
            with st.container(horizontal=True):
                if st.button("Use on the Frontier page", icon=":material/show_chart:", key="lib_use"):
                    queue_asset(spec.key)
                    st.switch_page(page_path("frontier"))
                share_note = share_link(spec, series, [e for e in ws.registry.entries() if e.shared])
                with st.popover("Remove", icon=":material/delete:"):
                    st.markdown(f"Remove **{spec.key}**" + (" and its imported data" if spec.provider == "manual"
                                                             else "") + "?")
                    if st.button("Remove", type="primary", key="lib_remove"):
                        ws.remove_asset(spec.key)
                        st.toast(f"Removed {spec.key}", icon=":material/delete:")
                        st.rerun()
            if share_note:
                st.caption(share_note)

st.subheader("Export and import", help=tip("export_import"))
st.markdown("A bundle is one JSON file with your assets and the data you imported. "
            + ("Download it before you close this page, and import it next time." if PUBLIC
               else "Use it to move your assets to another machine."))
with st.container(horizontal=True):
    st.download_button("Export your assets (JSON)", data=lambda: json.dumps(ws.export_bundle(), indent=2),
                       file_name=f"efrontier_assets_v{__version__}.json", mime="application/json",
                       on_click="ignore", icon=":material/download:", disabled=not mine, key="lib_export")
bundle = st.file_uploader("Import a bundle", type=["json"], key="lib_bundle", help=tip("export_import"))
if bundle is not None:
    overwrite = st.checkbox("Replace assets with the same key", key="lib_overwrite", help=tip("export_import"))
    if st.button("Import", type="primary", icon=":material/upload:", key="lib_import"):
        try:
            keys = ws.import_bundle(bundle.getvalue(), overwrite=overwrite)
        except EfrontierError as exc:
            st.error(str(exc), icon=":material/error:")
        else:
            st.success(f"Imported {len(keys)} assets: {', '.join(keys) or 'none'}", icon=":material/check_circle:")

with st.expander("Built-in and shared assets", icon=":material/public:"):
    rank = {c: i for i, c in enumerate(CATEGORIES)}
    shared = sorted((e for e in ws.registry.entries() if e.shared),
                    key=lambda e: (rank.get(e.category or "other", len(rank)), e.key.lower()))
    st.caption("Everyone can use these. The shared catalogue grows from visitors' suggestions that the maintainer "
               f"approves: [suggestions on GitHub]({cat.SUGGESTIONS_URL}).")
    frame = pd.DataFrame([{"category": e.category_label, "key": e.key, "name": e.name, "type": e.instrument_type,
                           "source": e.source_ref, "from": "built in" if e.origin == "builtin" else "shared catalogue",
                           "aliases": ", ".join(e.aliases)} for e in shared])
    st.dataframe(frame, hide_index=True, column_config=columns(frame), alt="Built-in and shared assets")
