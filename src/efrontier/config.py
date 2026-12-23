"""Run configuration (YAML or JSON), validated with pydantic.

API keys are never part of a configuration: ``llm.api_key_env`` names an environment variable
instead, and an ``api_key`` field is rejected.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .data.base import utc_today
from .errors import InputError
from .i18n import listing, msg, reason


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PeriodConfig(_Strict):
    start: date | None = None
    end: date | None = None
    lookback_years: float = Field(default=5.0, gt=0, le=100)

    def window(self) -> tuple[date, date]:
        end = self.end or utc_today()
        start = self.start or (end - timedelta(days=round(self.lookback_years * 365.25)))
        if start >= end:
            raise InputError(msg("period start {start} must be before end {end}", start=start, end=end))
        return start, end


class EstimationConfig(_Strict):
    frequency: Literal["auto", "daily", "weekly", "monthly", "quarterly"] = Field(
        default="daily", description="auto picks the coarsest frequency among the assets (for monthly data of your own)"
    )
    mean: Literal["historical", "ewma"] = "historical"
    covariance: Literal["sample", "ledoit_wolf", "ewma"] = "sample"
    halflife: float | None = Field(default=None, gt=0, description="EWMA half-life in periods")
    periods_per_year: float | None = Field(default=None, gt=0)
    expected_returns: dict[str, float] = Field(default_factory=dict, description="Annualised overrides by asset key")
    min_observations: int = Field(default=30, ge=3)


class GroupConfig(_Strict):
    name: str
    assets: list[str] = Field(min_length=1)
    min: float | None = None
    max: float | None = None


class ConstraintsConfig(_Strict):
    short_selling: bool = False
    default_bounds: tuple[float | None, float | None] | None = None
    bounds: dict[str, tuple[float | None, float | None]] = Field(default_factory=dict)
    groups: list[GroupConfig] = Field(default_factory=list)


class FrontierConfig(_Strict):
    points: int = Field(default=100, ge=10, le=2000)
    engine: Literal["auto", "analytic", "qp"] = "auto"
    include_inefficient: bool = True
    compare_unconstrained: bool = Field(
        default=False, description="Overlay the frontier with short selling allowed and no bounds"
    )
    solver: str | None = None


class PlotConfig(_Strict):
    png: bool = True
    html: bool = True
    title: str | None = None
    random_portfolios: int = Field(default=4000, ge=0, le=50000)
    color_cloud_by_sharpe: bool = False
    show_assets: bool = True
    show_cml: bool = True
    show_reference: bool = True
    show_custom: bool = True
    log_growth: bool = True
    plotlyjs: Literal["embed", "cdn"] = "embed"


ReferenceName = Literal["equal_weight", "inverse_volatility", "risk_parity", "max_diversification"]


class DSRConfig(_Strict):
    """Deflated Sharpe ratio (Bailey and López de Prado, 2014); needs price history."""

    enabled: bool = True
    sr0_from: Literal["simulated", "assets", "effective_assets"] = Field(
        default="simulated",
        description="SR0, the best Sharpe ratio expected without skill: simulated (your search on no-skill "
                    "resamples), assets (N = number of assets) or effective_assets (N from the correlation eigenvalues)",
    )
    trials: float | None = Field(
        default=None, ge=1, description="Your own number of independent trials N; overrides sr0_from"
    )
    trials_variance: float | None = Field(
        default=None, gt=0,
        description="Annualised variance of the Sharpe ratios across your trials, used when SR0 comes from an N; "
                    "null uses 1/(T-1) per period",
    )
    simulations: int = Field(default=200, ge=20, le=5000, description="No-skill resamples for a simulated SR0")
    confidence: float = Field(default=0.95, gt=0.5, lt=1)
    search: Literal["all", "frontier"] = Field(
        default="all", description="all: every portfolio within your limits; frontier: frontier points only"
    )


class DROConfig(_Strict):
    """Wasserstein distributionally robust (minimax) portfolio and frontier; needs price history."""

    enabled: bool = True
    radius: float | None = Field(
        default=None, ge=0,
        description="Radius of the Wasserstein ball around the historical returns; null chooses it by blocked "
                    "k-fold cross-validation",
    )
    radius_unit: Literal["volatility", "return"] = Field(
        default="volatility",
        description="volatility: radius in multiples of the median asset volatility per period (the same for daily, "
                    "weekly and monthly data); return: radius in return units per period, as in the papers",
    )
    risk_aversion: float = Field(default=1.0, ge=0, le=100,
                                 description="Weight of the CVaR against the mean loss in the objective")
    cvar_level: float = Field(default=0.95, ge=0.5, lt=1,
                              description="CVaR level: 0.95 averages the worst 5% of periods")
    folds: int = Field(default=5, ge=2, le=10, description="Folds of the cross-validation (blocks of consecutive returns)")
    robust_frontier: bool = Field(default=True, description="Also compute the robust mean-variance frontier")


class AnalysisConfig(_Strict):
    reference_portfolios: list[ReferenceName] = Field(
        default_factory=lambda: ["equal_weight", "inverse_volatility", "risk_parity", "max_diversification"],
        description="Allocations compared with the frontier; [] for none",
    )
    custom_portfolios: dict[str, dict[str, float]] = Field(
        default_factory=dict, description="Your own portfolios: name -> {asset: weight}"
    )
    normalise_custom: bool = Field(default=True, description="Rescale custom weights that do not sum to 1")
    dsr: DSRConfig = Field(default_factory=DSRConfig, description="The portfolio with the highest deflated Sharpe ratio")
    dro: DROConfig = Field(default_factory=DROConfig,
                           description="The worst-case (Wasserstein DRO) portfolio and the robust frontier")


class LLMConfig(_Strict):
    provider: Literal["auto", "anthropic", "openrouter"] = "auto"
    model: str | None = None
    api_key_env: str | None = Field(default=None, description="Name of the environment variable holding the key")
    auto_accept: bool = Field(default=False, description="Accept LLM proposals without asking")
    min_confidence: float = Field(default=0.7, ge=0, le=1, description="Auto-accept only at or above this")
    max_turns: int = Field(default=12, ge=2, le=40)
    max_tokens: int = Field(default=8192, ge=256)
    extra: dict[str, Any] = Field(default_factory=dict, description="Extra request-body fields for the provider")

    @model_validator(mode="before")
    @classmethod
    def _no_keys(cls, data):
        if isinstance(data, dict) and any(k in data for k in ("api_key", "key", "token")):
            raise ValueError(msg("do not put API keys in a config file; set api_key_env or an environment variable"))
        return data


class DataConfig(_Strict):
    base_currency: str | None = Field(default="USD", description="Convert all prices to this currency: USD, CNY, JPY, EUR or GBP "
                                      "(others work if Yahoo has their dollar rate); null keeps quotes as they are")
    cache_ttl_hours: float = Field(default=12.0, ge=0)
    refresh: bool = False


class MomentsConfig(_Strict):
    """Direct inputs instead of price histories: annualised expected returns and risk."""

    assets: list[str] = Field(min_length=1)
    expected_returns: list[float]
    volatilities: list[float] | None = None
    correlation: list[list[float]] | None = None
    covariance: list[list[float]] | None = None

    @model_validator(mode="after")
    def _shape(self):
        n = len(self.assets)
        if len(self.expected_returns) != n:
            raise ValueError(msg("expected_returns must have one value per asset"))
        if self.covariance is None and self.volatilities is None:
            raise ValueError(msg("give either covariance, or volatilities (with an optional correlation matrix)"))
        if self.covariance is not None and (self.volatilities is not None or self.correlation is not None):
            raise ValueError(msg("give covariance, or volatilities with correlation, not both"))
        if self.volatilities is not None and len(self.volatilities) != n:
            raise ValueError(msg("volatilities must have one value per asset"))
        return self


class OutputConfig(_Strict):
    dir: str = "runs"
    timestamped: bool = True


class RunConfig(_Strict):
    name: str = Field(default="frontier", pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
    assets: list[str | dict[str, Any]] = Field(default_factory=list)
    moments: MomentsConfig | None = None
    risk_free_rate: float | None = Field(default=None, description="Annualised, for the tangency portfolio and CML")
    period: PeriodConfig = Field(default_factory=PeriodConfig)
    estimation: EstimationConfig = Field(default_factory=EstimationConfig)
    constraints: ConstraintsConfig = Field(default_factory=ConstraintsConfig)
    frontier: FrontierConfig = Field(default_factory=FrontierConfig)
    plot: PlotConfig = Field(default_factory=PlotConfig)
    analysis: AnalysisConfig = Field(default_factory=AnalysisConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    data: DataConfig = Field(default_factory=DataConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)

    @model_validator(mode="after")
    def _one_input_mode(self):
        if bool(self.assets) == bool(self.moments):
            raise ValueError(msg("give either 'assets' (price histories) or 'moments' (direct inputs), not both"))
        if self.assets and len(self.assets) < 2:
            raise ValueError(msg("a frontier needs at least two assets"))
        return self


def load_config(path: str | Path) -> tuple[RunConfig, Path]:
    """Load a YAML or JSON config; returns the config and the folder it lives in."""
    p = Path(path).expanduser()
    if not p.exists():
        raise InputError(msg("config file not found: {path}", path=p))
    try:
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise InputError(msg("cannot parse {path}: {reason}", path=p, reason=reason(exc))) from exc
    return parse_config(raw), p.resolve().parent


def parse_config(raw: dict) -> RunConfig:
    try:
        return RunConfig.model_validate(raw)
    except ValidationError as exc:
        lines = []
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", ()))
            ours = (err.get("ctx") or {}).get("error")  # raised here, not by pydantic
            why = msg("Value error, {reason}", reason=reason(ours)) if isinstance(ours, ValueError) else err.get("msg")
            lines.append(msg("  {place}: {reason}", place=loc or "(root)", reason=why))
        raise InputError(msg("invalid configuration:\n{problems}", problems=listing(lines, "\n"))) from None
