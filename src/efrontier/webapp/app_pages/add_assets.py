"""Add assets: your own data (file or pasted), a market symbol, or a description resolved by an LLM."""

from __future__ import annotations

import os

import plotly.graph_objects as go
import streamlit as st

from efrontier import __version__
from efrontier.assets import CATEGORIES, CATEGORY_LABELS, AssetSpec
from efrontier.data.fred import API_KEY_ENV as FRED_API_KEY_ENV
from efrontier.data.manual import parse_series, read_table, template_csv
from efrontier.errors import EfrontierError
from efrontier.glossary import tip
from efrontier.i18n import N_, day, msg, sentences, tr
from efrontier.plotting import DARK, LIGHT
from efrontier.webapp.display import show_chart, show_table
from efrontier.webapp.languages import tabs
from efrontier.webapp.state import (
    ASSET_CLASSES,
    PUBLIC,
    dark_mode,
    llm_provider,
    page_path,
    privacy_note,
    queue_asset,
    workspace,
)

VALUE_LABELS = {"prices": tr("Prices or index levels"), "returns_pct": tr("Returns in %"),
                "returns": tr("Returns as decimals")}
TEMPLATES = {"prices": tr("Template: prices or index levels"), "returns_pct": tr("Template: returns in %"),
             "returns": tr("Template: returns as decimals")}
ORDERS = {"detect": tr("Detect"), "dayfirst": tr("Day first (31/01/2024)"),
          "monthfirst": tr("Month first (01/31/2024)")}
CLASSES = {"equity": tr("Stock"), "etf": tr("ETF"), "index": tr("Index"), "fund": tr("Fund"), "bond": tr("Bond"),
           "commodity": tr("Commodity"), "fx": tr("Currency pair"), "crypto": tr("Crypto"),
           "real_estate": tr("Real estate"), "other": tr("Other")}
SOURCES = {"yahoo": "Yahoo Finance", "coingecko": "CoinGecko", "binance": "Binance", "fred": tr("FRED (St. Louis Fed)")}
SYMBOL_HELP = {
    "yahoo": tr("Yahoo symbols such as AAPL, VWRL.L, ^GSPC, EURUSD=X or GC=F"),
    "coingecko": tr("CoinGecko coin id such as bitcoin or arbitrum (the id in the coin's page address)"),
    "binance": tr("Binance pair such as BTCUSDT or ETHUSDT"),
    "fred": tr("FRED series id such as DCOILBRENTEU (Brent spot) or CSUSHPINSA (US home prices), the last part of "
               "the series page address. Prices or index levels only: a rate or a percentage is not a price. FRED "
               "gives no currency, so enter it (USD for most series)."),
}

ws = workspace()
st.title(tr("Add assets"), help=tip("add_asset"))
st.caption(privacy_note())


CATEGORY_HELP = tr("What the asset is exposed to; the asset picker groups assets by it. Left on 'From the asset "
                   "class', an ETF or a fund goes under Other, so name the category of what it holds.")


def _category_label(category: str) -> str:
    return tr(CATEGORY_LABELS[category]) if category else tr("From the asset class")


def _fred_keyless() -> bool:
    """True when no FRED API key is set (a malformed one is reported when the fetch runs)."""
    return not os.environ.get(FRED_API_KEY_ENV, "").strip()


def _added(key: str, message: str) -> None:
    queue_asset(key)
    st.session_state["_last_added"] = (key, message)


last = st.session_state.pop("_last_added", None)
if last:
    st.success(sentences(tr(last[1]), tr("It is selected on the Frontier page.")), icon=":material/check_circle:")
    st.page_link(page_path("frontier"), label=tr("Go to the Frontier page"), icon=":material/show_chart:")

tab_own, tab_symbol, tab_llm = tabs([N_("Your own data"), N_("Market symbol"), N_("Find with an LLM")], "add_tab")

# --------------------------------------------------------------------------- your own data
# Widget keys carry a version that changes after an asset is added, which empties the form.
own_v = st.session_state.setdefault("_own_v", 0)
mkt_v = st.session_state.setdefault("_mkt_v", 0)

with tab_own:
    st.markdown(
        tr("Upload a CSV or Excel file, or paste the rows, with **one date column and one value column**: prices (or "
           "a NAV, or index levels) or periodic returns. Any frequency from daily to quarterly works.")
    )
    st.page_link(page_path("guide"), label=tr("The guide explains every rule, with examples"), icon=":material/menu_book:")
    with st.container(horizontal=True):
        for kind in VALUE_LABELS:
            st.download_button(TEMPLATES[kind], template_csv(kind),
                               file_name=f"efrontier_template_{kind}_v{__version__}.csv", mime="text/csv",
                               on_click="ignore", icon=":material/download:", key=f"tpl_{kind}")
    upload = st.file_uploader(tr("Upload a file"), type=["csv", "tsv", "txt", "xlsx"], key=f"own_file_{own_v}",
                              help=tip("upload", tr("CSV, TSV or text with any common separator, or an Excel "
                                                    "workbook (.xlsx)")))
    pasted = st.text_area(tr("Or paste the data"), height=150, key=f"own_paste_{own_v}", max_chars=5_000_000,
                          placeholder=tr("date,close\n2024-01-31,101.20\n2024-02-29,103.75\n2024-03-31,102.10"),
                          help=tip("paste"))
    c1, c2, c3 = st.columns(3)
    key = c1.text_input(tr("Key"), key=f"own_key_{own_v}", placeholder=tr("MYFUND"), max_chars=40, help=tip("key"))
    name = c2.text_input(tr("Name"), key=f"own_name_{own_v}", placeholder=tr("My fund"), help=tip("name"))
    currency = c3.text_input(tr("Currency"), key=f"own_ccy_{own_v}", placeholder=tr("USD"), max_chars=3,
                             help=tip("priced_in", tr("ISO code of the values. Runs convert it to the base currency. "
                                                      "Leave empty to use the values as they are.")))
    c4, c5, c5b, c6 = st.columns([2, 1, 1, 1])
    values = c4.segmented_control(tr("The values are"), list(VALUE_LABELS), format_func=VALUE_LABELS.get,
                                  default="prices", key=f"own_values_{own_v}", required=True, help=tip("values_are"))
    asset_class = c5.selectbox(tr("Asset class"), ASSET_CLASSES, index=ASSET_CLASSES.index("other"), key=f"own_class_{own_v}",
                               format_func=CLASSES.get,
                               help=tip("type"))
    category = c5b.selectbox(tr("Category"), ["", *CATEGORIES], format_func=_category_label, key=f"own_cat_{own_v}",
                             help=tip("category", CATEGORY_HELP))
    order = c6.selectbox(tr("Date order"), list(ORDERS), format_func=ORDERS.get, key=f"own_order_{own_v}",
                         help=tip("date_order", tr("Only matters for dates such as 03/04/2024; ISO dates "
                                                   "(2024-04-03) are never ambiguous")))
    with st.expander(tr("Columns and sheet"), icon=":material/view_column:"):
        e1, e2, e3 = st.columns(3)
        date_col = e1.text_input(tr("Date column"), key=f"own_date_col_{own_v}", placeholder=tr("detected"),
                                 help=tip("date_column"))
        value_col = e2.text_input(tr("Value column"), key=f"own_value_col_{own_v}", placeholder=tr("detected"),
                                  help=tip("value_column"))
        sheet = e3.text_input(tr("Excel sheet"), key=f"own_sheet_{own_v}", placeholder=tr("first sheet"), help=tip("excel_sheet"))

    data, filename = None, None
    if upload is not None:
        data, filename = upload.getvalue(), upload.name
    elif pasted and pasted.strip():
        data, filename = pasted, "pasted.csv"
    dayfirst = {"detect": None, "dayfirst": True, "monthfirst": False}[order]
    sheet_arg = (int(sheet) if sheet.strip().isdigit() else sheet.strip()) if sheet and sheet.strip() else None

    if data is not None:
        try:
            parsed = parse_series(read_table(data, filename, sheet_arg), date_column=date_col.strip() or None,
                                  value_column=value_col.strip() or None, kind=values, dayfirst=dayfirst)
        except EfrontierError as exc:
            st.error(tr(exc), icon=":material/error:")
        else:
            with st.container(border=True):
                st.markdown(tr("**Preview**"), help=tip("preview"))
                st.text("\n".join("  " + tr(line) for line in parsed.summary_lines()))
                for w in parsed.warnings:
                    st.warning(tr(w), icon=":material/warning:")
                t = DARK if dark_mode() else LIGHT
                fig = go.Figure(go.Scatter(x=parsed.prices.index, y=parsed.prices.values, mode="lines",
                                           line=dict(color=t["series1"], width=2), name=tr("Level")))
                fig.update_layout(height=260, margin=dict(l=50, r=20, t=10, b=30), paper_bgcolor=t["surface"],
                                  plot_bgcolor=t["surface"], font=dict(color=t["ink"]),
                                  yaxis=dict(title=tr("Level") if values == "prices" else tr("Index (start = 100)"),
                                             gridcolor=t["grid"]), xaxis=dict(gridcolor=t["grid"]))
                show_chart(fig, theme=None, config={"displaylogo": False}, alt=tr("Preview of the imported series"))
                if values != "prices":
                    st.caption(tr("Returns are compounded into an index that starts at 100, one period before the "
                                  "first return."))
            exists = bool(key.strip()) and ws.registry.by_key(key.strip()) is not None
            overwrite = False
            if exists:
                overwrite = st.checkbox(tr("Replace the existing asset '{strip}'",
                                           strip=key.strip()), key=f"own_overwrite_{own_v}",
                                        help=tip("export_import"))
            if st.button(tr("Add to your assets"), type="primary", icon=":material/add:", key="own_add",
                         disabled=not key.strip() or (exists and not overwrite)):
                try:
                    spec, _ = ws.add_manual_asset(
                        key.strip(), data, name=name.strip() or None, filename=filename, kind=values,
                        currency=currency.strip() or None, asset_class=asset_class, category=category or None,
                        date_column=date_col.strip() or None, value_column=value_col.strip() or None,
                        dayfirst=dayfirst, sheet=sheet_arg, overwrite=overwrite,
                    )
                except EfrontierError as exc:
                    st.error(tr(exc), icon=":material/error:")
                else:
                    _added(spec.key, msg("Added {key} ({name}).", key=spec.key, name=spec.name))
                    st.session_state["_own_v"] = own_v + 1
                    st.rerun()
            if not key.strip():
                st.caption(tr("Give the asset a key to add it."))

# --------------------------------------------------------------------------- market symbol
with tab_symbol:
    st.markdown(tr("Add any symbol that a market-data source knows, with a check that prices come back."))
    provider = st.selectbox(tr("Source"), list(SOURCES), format_func=SOURCES.get, key="mkt_provider", help=tip("source"))
    if provider == "yahoo":
        q = st.text_input(tr("Search Yahoo Finance"), key="mkt_query", placeholder=tr("company, fund or index name"),
                          help=tip("yahoo_search"))
        if q.strip():
            try:
                hits = ws.source("yahoo").search(q.strip(), limit=8)
            except EfrontierError as exc:
                hits = []
                st.error(tr(exc), icon=":material/error:")
            except Exception:  # noqa: BLE001 - search is a convenience; the symbol box still works
                hits = []
                st.warning(tr("Search is not available right now; type the symbol below."), icon=":material/warning:")
            if hits:

                def _pick() -> None:
                    rows = st.session_state[f"mkt_hits_{mkt_v}"]["selection"]["rows"]
                    if rows:
                        st.session_state[f"mkt_symbol_{mkt_v}"] = st.session_state["_mkt_hit_symbols"][rows[0]]

                st.session_state["_mkt_hit_symbols"] = [h.get("symbol", "") for h in hits]
                show_table(hits, key=f"mkt_hits_{mkt_v}", on_select=_pick, selection_mode="single-row",
                             alt=tr("Search results"))
                st.caption(tr("Select a row to use its symbol."))
            else:
                st.caption(tr("No matches."))
    symbol = st.text_input(tr("Symbol"), key=f"mkt_symbol_{mkt_v}", help=tip("symbol", SYMBOL_HELP[provider]))
    if provider == "fred" and _fred_keyless():
        st.caption(tr("No FRED API key is set (FRED_API_KEY), so FRED's keyless download is used. It often does not "
                      "answer cloud servers; the check then stops after about 20 seconds."))
    m1, m2, m3, m3b, m4 = st.columns(5)
    mkey = m1.text_input(tr("Key"), key=f"mkt_key_{mkt_v}", placeholder=tr("default: the symbol"), max_chars=40, help=tip("key"))
    mname = m2.text_input(tr("Name"), key=f"mkt_name_{mkt_v}", placeholder=tr("default: from the source"), help=tip("name"))
    mclass = m3.selectbox(tr("Asset class"), ASSET_CLASSES, index=ASSET_CLASSES.index("other"), key=f"mkt_class_{mkt_v}",
                          format_func=CLASSES.get,
                          help=tip("type"))
    mcat = m3b.selectbox(tr("Category"), ["", *CATEGORIES], format_func=_category_label, key=f"mkt_cat_{mkt_v}",
                         help=tip("category", CATEGORY_HELP))
    mccy = m4.text_input(tr("Currency"), key=f"mkt_ccy_{mkt_v}", placeholder=tr("from the source"), max_chars=3,
                         help=tip("priced_in"))
    if st.button(tr("Check and add"), type="primary", icon=":material/add:", key="mkt_add", disabled=not symbol.strip()):
        sym = symbol.strip()
        try:
            with st.spinner(tr("Fetching {sym} from {provider}...", sym=sym, provider=SOURCES[provider])):
                series = ws.cache.get(ws.source(provider), sym)
            meta_name = series.meta.get("longName") or series.meta.get("name") or series.meta.get("shortName")
            spec = AssetSpec(
                key=(mkey.strip() or sym).replace("/", "-")[:40], name=mname.strip() or meta_name or sym,
                provider=provider, symbol=sym, asset_class=mclass, category=mcat or None,
                currency=(mccy.strip().upper() or series.currency or None), origin="user",
            )
            if ws.registry.by_key(spec.key) is not None:
                raise EfrontierError(msg("'{key}' already exists; choose another key", key=spec.key))
            stored = ws.registry.add(spec)
        except EfrontierError as exc:
            st.error(tr(exc), icon=":material/error:")
        except ValueError as exc:  # pydantic validation of the key
            st.error(tr("invalid entry: {why}", why=exc.errors()[0]["msg"] if hasattr(exc, "errors") else str(exc)),
                     icon=":material/error:")
        else:
            s = series.summary()
            _added(stored.key, msg("Added {key} = {source}: {n} prices, {first} to {last}.", key=stored.key,
                                   source=stored.source_ref, n=s["observations"], first=day(s["first_date"]),
                                   last=day(s["last_date"])))
            st.session_state["_mkt_v"] = mkt_v + 1
            st.rerun()

# --------------------------------------------------------------------------- LLM
with tab_llm:
    st.markdown(tr("Describe an asset in your own words. The LLM searches the data sources, checks that prices come "
                   "back and proposes an entry; you decide whether to add it."))
    if PUBLIC:
        st.info(tr("Paste your own Anthropic or OpenRouter key. It is used only for requests from this session, kept "
                   "in this session's memory and never saved or logged. Usage is billed to your account."),
                icon=":material/key:")
    l1, l2, l3 = st.columns([1, 2, 2])
    l1.selectbox(tr("Provider"), ["auto", "anthropic", "openrouter"], key="llm_provider", persist_state="session",
                 format_func={"auto": tr("auto"), "anthropic": "anthropic", "openrouter": "openrouter"}.get,
                 help=tip("provider", tr("auto reads the provider from the key prefix: sk-ant- or sk-or-")))
    l2.text_input(tr("API key"), type="password", key="llm_key", persist_state="session", autocomplete="off",
                  placeholder=tr("sk-ant-... or sk-or-..."), help=tip("api_key"))
    l3.text_input(tr("Model (optional)"), key="llm_model", persist_state="session",
                  placeholder=tr("claude-sonnet-5-5 or anthropic/claude-sonnet-5.5"), help=tip("model"))
    query = st.text_input(tr("Describe the asset"), key="llm_query",
                          placeholder=tr("Emaar Properties, the Arbitrum token, an MSCI World ETF in euros ..."),
                          help=tip("describe_asset"))
    hint = st.text_input(tr("Preferred key (optional)"), key="llm_hint", max_chars=40, help=tip("preferred_key"))
    if st.button(tr("Find it"), type="primary", icon=":material/search:", key="llm_go", disabled=not query.strip()):
        try:
            llm = llm_provider()
            if llm is None:
                st.warning(tr("Paste an API key first.") if PUBLIC else
                           tr("Paste an API key, or set ANTHROPIC_API_KEY or OPENROUTER_API_KEY."), icon=":material/key:")
            else:
                with st.spinner(tr("Asking {name}/{model} and checking the data sources...", name=llm.name,
                                   model=llm.model), show_time=True):
                    st.session_state["proposal"] = ws.resolver(llm).resolve(query.strip(), key_hint=hint.strip() or None)
        except EfrontierError as exc:
            st.error(tr(exc), icon=":material/error:")
    proposal = st.session_state.get("proposal")
    if proposal is not None:
        with st.container(border=True):
            st.markdown(tr("**Proposal**"), help=tip("proposal"))
            st.text("\n".join(tr("{label}: {value}", label=label, value=value) for label, value in proposal.rows()))
            if proposal.confidence < 0.7:
                st.warning(tr("Low confidence: check the source and the alternatives before adding it."),
                           icon=":material/warning:")
            with st.container(horizontal=True):
                if st.button(tr("Add to your assets"), type="primary", icon=":material/check:", key="llm_accept"):
                    try:
                        stored = ws.registry.add(proposal.spec)
                    except EfrontierError as exc:
                        st.error(tr(exc), icon=":material/error:")
                    else:
                        st.session_state.pop("proposal", None)
                        _added(stored.key, msg("Added {key} = {source}.", key=stored.key, source=stored.source_ref))
                        st.rerun()
                if st.button(tr("Discard"), icon=":material/close:", key="llm_discard"):
                    st.session_state.pop("proposal", None)
                    st.rerun()
