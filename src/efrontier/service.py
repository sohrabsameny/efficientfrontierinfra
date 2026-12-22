"""REST API (FastAPI). Start with ``efrontier serve`` or ``uvicorn efrontier.service:app``.

Endpoints
    GET    /health
    GET    /assets                 registry entries (built-in and user)
    GET    /assets/{key}
    GET    /assets/{key}/series    the asset's price series (from the cache, or your imported data)
    POST   /assets                 add an asset spec (a market symbol, or the ``spec`` of an accepted proposal)
    POST   /assets/manual          add your own price or return series (CSV text, or a base64 Excel file)
    DELETE /assets/{key}           remove one of your assets and its imported data
    POST   /assets/resolve         ask the LLM to identify a new asset; returns a proposal, stores nothing
    GET    /templates/{values}     a CSV template for your own data: prices, returns_pct or returns
    GET    /bundle                 export your assets and imported data as one JSON bundle
    POST   /bundle                 import a bundle
    POST   /frontier?format=json   run a configuration (same schema as the YAML files):
                                   json, html, or png with
                                   ?chart=frontier|weights|risk|correlation|history|dsr|dro|robust_frontier
    POST   /rolling?format=json    the maximum-DSR portfolio in rolling windows: json, or html (the atlas)

The LLM key travels in the ``X-LLM-API-Key`` header (optional ``X-LLM-Provider``, ``X-LLM-Model``)
and is used for that request only. Without the header the server's own environment variables
are used, if set. When ``EFRONTIER_API_TOKEN`` is set, every request needs
``Authorization: Bearer <token>``. The server binds to 127.0.0.1 by default.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import os
from datetime import date
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field, model_validator

from . import __version__
from .assets import AssetSpec
from .config import RunConfig
from .errors import (
    DataUnavailableError,
    EfrontierError,
    InfeasibleError,
    InputError,
    LLMError,
    OptimisationError,
    ResolutionError,
    UnconfirmedAssetError,
    UnknownAssetError,
)
from .data.manual import VALUE_KINDS, template_csv
from .llm.providers import LLMProvider, make_provider
from .pipeline import Workspace, run
from .report import PNG_CHARTS, html_page, png_bytes

MAX_UPLOAD_BYTES = 20 * 1024 * 1024

STATUS = [
    (UnconfirmedAssetError, 409),
    (UnknownAssetError, 422),
    (InfeasibleError, 422),
    (InputError, 422),
    (ResolutionError, 422),
    (DataUnavailableError, 502),
    (LLMError, 502),
    (OptimisationError, 500),
]


class ResolveRequest(BaseModel):
    query: str = Field(min_length=1, description="Free text: a name, ticker or description")
    key: str | None = Field(default=None, description="Preferred asset key")


class ManualAssetRequest(BaseModel):
    """Your own series: ``csv`` text (any common separator), or ``file_base64`` with ``filename``."""

    key: str = Field(description="Short key to use in configs, for example MYFUND")
    name: str | None = None
    csv: str | None = Field(default=None, description="CSV, TSV or semicolon-separated text with dates and values")
    file_base64: str | None = Field(default=None, description="A file (for example .xlsx) encoded in base64")
    filename: str | None = Field(default=None, description="File name; its extension selects the reader")
    values: Literal["prices", "returns_pct", "returns"] = "prices"
    currency: str | None = Field(default=None, description="ISO code; converted to the base currency in runs")
    asset_class: str = "other"
    category: str | None = Field(default=None, description="equities, bonds, real_estate, commodities, crypto, "
                                 "currencies or other; null follows the asset class")
    date_column: str | None = None
    value_column: str | None = None
    dayfirst: bool | None = Field(default=None, description="true: 03/04/2024 is 3 April; null: detect")
    sheet: str | int | None = None
    aliases: list[str] = Field(default_factory=list)
    overwrite: bool = False

    @model_validator(mode="after")
    def _one_payload(self):
        if (self.csv is None) == (self.file_base64 is None):
            raise ValueError("send either csv (text) or file_base64 (with filename)")
        return self


class RollingRequest(BaseModel):
    """``config`` gives the assets (registry keys or provider:symbol), estimation, limits and DSR settings."""

    config: RunConfig
    window_years: float = Field(2.0, gt=0, le=20)
    step_years: float = Field(1.0, gt=0, le=20)
    span_years: float = Field(25.0, gt=0, le=60)
    risk_free_rate: Literal["tbill", "fixed"] = "tbill"
    end: date | None = None


class MethodsRequest(BaseModel):
    """``config`` gives the assets, the weight limits and the fixed cash rate. ``settings`` changes a method's
    defaults (``GET /methods`` lists them); for ``all`` it holds one object per method, such as
    ``{"regimes": {"penalty": 25}}``. ``weights`` is the base portfolio (default equal weight)."""

    config: RunConfig
    settings: dict[str, Any] = Field(default_factory=dict)
    weights: dict[str, float] | None = None
    risk_free_rate: Literal["tbill", "fixed"] = "tbill"
    end: date | None = None


def create_app(workspace: Workspace | None = None) -> FastAPI:
    app = FastAPI(
        title="efrontier",
        version=__version__,
        description="Efficient frontier infrastructure with LLM-assisted asset onboarding.",
    )
    holder: dict[str, Workspace] = {}

    def ws() -> Workspace:
        if "ws" not in holder:
            holder["ws"] = workspace or Workspace()
        return holder["ws"]

    def auth(authorization: str | None = Header(default=None)) -> None:
        token = os.environ.get("EFRONTIER_API_TOKEN")
        if token and not hmac.compare_digest(authorization or "", f"Bearer {token}"):
            raise HTTPException(status_code=401, detail="missing or invalid bearer token")

    def llm(
        x_llm_api_key: str | None = Header(default=None),
        x_llm_provider: str | None = Header(default=None),
        x_llm_model: str | None = Header(default=None),
    ) -> LLMProvider | None:
        return make_provider(x_llm_provider or "auto", x_llm_api_key, x_llm_model, required=False)

    @app.exception_handler(EfrontierError)
    async def _efrontier_error(request: Request, exc: EfrontierError):  # noqa: ARG001
        status = next((code for cls, code in STATUS if isinstance(exc, cls)), 400)
        body: dict = {"error": exc.__class__.__name__, "detail": str(exc)}
        if isinstance(exc, UnconfirmedAssetError) and exc.proposal is not None:
            body["proposal"] = exc.proposal.to_dict()
            body["hint"] = "POST the proposal's spec to /assets to accept it, or set llm.auto_accept in the config"
        return JSONResponse(status_code=status, content=body)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/assets", dependencies=[Depends(auth)])
    def list_assets(user_only: bool = False) -> list[dict]:
        return [e.model_dump(mode="json", exclude_none=True) for e in ws().registry.entries(include_builtin=not user_only)]

    @app.get("/assets/{key}", dependencies=[Depends(auth)])
    def get_asset(key: str) -> dict:
        spec = ws().registry.get(key)
        if spec is None:
            raise HTTPException(status_code=404, detail=f"no asset '{key}'")
        return spec.model_dump(mode="json", exclude_none=True)

    @app.get("/assets/{key}/series", dependencies=[Depends(auth)])
    def asset_series(key: str) -> dict:
        spec, series = ws().series_of(key)
        return {
            "asset": spec.key, "source": spec.source_ref, "currency": series.currency, **series.summary(),
            "values": [[d.date().isoformat(), float(v)] for d, v in series.prices.items()],
        }

    @app.post("/assets/manual", status_code=201, dependencies=[Depends(auth)])
    def add_manual(req: ManualAssetRequest) -> dict:
        if req.csv is not None:
            if len(req.csv.encode()) > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="the data is larger than 20 MB")
            data, filename = req.csv, req.filename or "data.csv"
        else:
            try:
                data = base64.b64decode(req.file_base64 or "", validate=True)
            except (binascii.Error, ValueError):
                raise HTTPException(status_code=422, detail="file_base64 is not valid base64") from None
            if len(data) > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="the file is larger than 20 MB")
            if not req.filename:
                raise HTTPException(status_code=422, detail="give the filename with file_base64")
            filename = req.filename
        spec, parsed = ws().add_manual_asset(
            req.key, data, name=req.name, filename=filename, kind=req.values, currency=req.currency,
            asset_class=req.asset_class, category=req.category, date_column=req.date_column,
            value_column=req.value_column, dayfirst=req.dayfirst, sheet=req.sheet, aliases=req.aliases,
            overwrite=req.overwrite,
        )
        return {"asset": spec.model_dump(mode="json", exclude_none=True), "summary": parsed.summary(),
                "warnings": parsed.warnings}

    @app.get("/templates/{values}", response_class=PlainTextResponse)
    def template(values: str) -> PlainTextResponse:
        if values not in VALUE_KINDS:
            raise HTTPException(status_code=404, detail=f"choose one of {', '.join(VALUE_KINDS)}")
        return PlainTextResponse(template_csv(values), media_type="text/csv")

    @app.get("/bundle", dependencies=[Depends(auth)])
    def export_bundle(keys: str | None = None) -> dict:
        wanted = [k.strip() for k in keys.split(",") if k.strip()] if keys else None
        return ws().export_bundle(wanted)

    @app.post("/bundle", dependencies=[Depends(auth)])
    def import_bundle(bundle: dict, overwrite: bool = False) -> dict:
        return {"imported": ws().import_bundle(bundle, overwrite=overwrite)}

    @app.post("/assets", status_code=201, dependencies=[Depends(auth)])
    def add_asset(spec: AssetSpec, overwrite: bool = False, check: bool = True) -> dict:
        w = ws()
        if check:
            series = w.cache.get(w.source(spec.provider), spec.symbol)
            if spec.currency is None and series.currency:
                spec = spec.model_copy(update={"currency": series.currency})
        return w.registry.add(spec, overwrite=overwrite).model_dump(mode="json", exclude_none=True)

    @app.delete("/assets/{key}", dependencies=[Depends(auth)])
    def delete_asset(key: str) -> dict:
        if not ws().remove_asset(key):
            raise HTTPException(status_code=404, detail=f"no asset '{key}' among your entries")
        return {"removed": key}

    @app.post("/assets/resolve", dependencies=[Depends(auth)])
    def resolve_asset(req: ResolveRequest, provider: LLMProvider | None = Depends(llm)) -> dict:
        if provider is None:
            raise HTTPException(status_code=400, detail="send an LLM key in the X-LLM-API-Key header")
        return ws().resolver(provider).resolve(req.query, key_hint=req.key).to_dict()

    @app.post("/frontier", dependencies=[Depends(auth)])
    def frontier(
        config: RunConfig,
        format: str = Query("json", pattern="^(json|html|png)$"),
        chart: str = Query("frontier", pattern="^(" + "|".join(PNG_CHARTS) + ")$"),
        dark: bool = False,
        provider: LLMProvider | None = Depends(llm),
    ):
        result = run(config, workspace=ws(), llm=provider, write_outputs=False)
        if format == "json":
            return result.report()
        if format == "html":
            return HTMLResponse(html_page(result, plotlyjs="cdn"))
        content = png_bytes(result, chart, dark=dark)
        if content is None:
            if chart == "history":
                detail = "the history chart needs price history (not direct inputs)"
            elif chart == "dsr":
                detail = f"no deflated Sharpe ratio for this run: {result.dsr_note}"
            elif result.dro is None:
                detail = f"no Wasserstein DRO for this run: {result.dro_note}"
            else:
                detail = "no robust frontier for this run: " + (" ".join(result.dro.notes) or "it is switched off")
            raise HTTPException(status_code=422, detail=detail)
        return Response(content=content, media_type="image/png")

    @app.post("/rolling", dependencies=[Depends(auth)])
    def rolling(req: RollingRequest, format: str = Query("json", pattern="^(json|html)$")):
        from .atlas import atlas_html
        from .rolling import RollingSettings, rolling_dsr

        settings = RollingSettings(years=req.window_years, step=req.step_years, depth=req.span_years,
                                   rf=req.risk_free_rate)
        result = rolling_dsr(req.config, workspace=ws(), settings=settings, end=req.end)
        if format == "html":
            return HTMLResponse(atlas_html(result, plotlyjs="cdn"))
        return result.to_dict()

    @app.get("/fx/{base}", dependencies=[Depends(auth)])
    def fx(base: Literal["USD", "CNY", "JPY", "EUR", "GBP"], years: float = Query(25, gt=0, le=40),
           end: date | None = None):
        """Units of ``base`` per unit of each other base currency, daily."""
        from .data import FxRates

        w = ws()
        table = FxRates(w.sources.get("yahoo"), w.cache).table(base, years, end)
        return {"base": base, "dates": [d.date().isoformat() for d in table.index],
                "rates": {c: [None if v != v else round(float(v), 8) for v in table[c]] for c in table.columns}}

    @app.get("/methods", dependencies=[Depends(auth)])
    def methods_list():
        from .methods import describe

        return {"methods": describe()}

    @app.post("/methods/{name}", dependencies=[Depends(auth)])
    def methods_run(name: str, req: MethodsRequest):
        from .methods import METHODS, ORDER, make_settings, run_all, run_method

        if name != "all" and name not in METHODS:
            raise HTTPException(status_code=404, detail=f"choose one of {', '.join([*ORDER, 'all'])}")
        label = "the weights given" if req.weights else "equal weight"
        if name == "all":
            unknown = [k for k in req.settings if k not in METHODS]
            if unknown:
                raise HTTPException(status_code=422, detail=f"settings name no method: {', '.join(unknown)}; "
                                                            f"give one object per method ({', '.join(ORDER)})")
            settings = {k: make_settings(k, req.settings.get(k)) for k in ORDER}
            return run_all(req.config, ws(), req.weights, settings, req.end, base_label=label,
                           cash=req.risk_free_rate).to_dict()
        result = run_method(name, req.config, ws(), make_settings(name, req.settings), req.weights, req.end,
                            cash=req.risk_free_rate)
        return result.to_dict()

    return app


app = create_app()
