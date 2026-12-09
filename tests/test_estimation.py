"""Estimation: alignment, resampling, annualisation and covariance estimators."""

import numpy as np
import pandas as pd
import pytest

from conftest import synthetic_prices
from efrontier.errors import InputError
from efrontier.estimation import (
    EstimationSettings,
    align_prices,
    estimate_inputs,
    ewma_covariance,
    infer_periods_per_year,
    ledoit_wolf_constant_correlation,
    resample_prices,
)


def _lw_reference(x: np.ndarray):
    """Direct transcription of the Ledoit-Wolf (2004) constant-correlation formulas, with loops."""
    t, n = x.shape
    y = x - x.mean(axis=0)
    s = y.T @ y / t
    sd = np.sqrt(np.diag(s))
    r_bar = sum(s[i, j] / (sd[i] * sd[j]) for i in range(n) for j in range(n) if i != j) / (n * (n - 1))
    f = np.array([[s[i, i] if i == j else r_bar * sd[i] * sd[j] for j in range(n)] for i in range(n)])
    pi = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            pi[i, j] = np.mean((y[:, i] * y[:, j] - s[i, j]) ** 2)

    def theta(k, i, j):  # theta_{kk,ij}
        return np.mean((y[:, k] ** 2 - s[k, k]) * (y[:, i] * y[:, j] - s[i, j]))

    rho = sum(pi[i, i] for i in range(n))
    for i in range(n):
        for j in range(n):
            if i != j:
                rho += r_bar / 2 * (np.sqrt(s[j, j] / s[i, i]) * theta(i, i, j) + np.sqrt(s[i, i] / s[j, j]) * theta(j, i, j))
    gamma = ((f - s) ** 2).sum()
    delta = max(0.0, min(1.0, (pi.sum() - rho) / gamma / t))
    return delta * f + (1 - delta) * s, delta


def test_ledoit_wolf_matches_reference():
    rng = np.random.default_rng(3)
    a = rng.normal(size=(5, 5))
    x = rng.multivariate_normal(np.zeros(5), a @ a.T / 5 + np.eye(5) * 0.1, size=120) * 0.01
    got, d = ledoit_wolf_constant_correlation(x)
    want, d_ref = _lw_reference(x)
    assert d == pytest.approx(d_ref, rel=1e-10)
    assert got == pytest.approx(want, rel=1e-10)
    assert 0 <= d <= 1
    assert np.diag(got) == pytest.approx(np.diag(x.T @ (x - x.mean(0)) / len(x)), rel=1e-12)  # variances kept
    assert np.linalg.eigvalsh(got).min() > 0


def test_ewma_large_halflife_equals_mle_covariance():
    rng = np.random.default_rng(5)
    x = rng.normal(size=(300, 3))
    mle = np.cov(x, rowvar=False, ddof=0)
    assert ewma_covariance(x, halflife=1e9) == pytest.approx(mle, rel=1e-6)


def test_annualisation_recovers_known_moments():
    rng = np.random.default_rng(11)
    idx = pd.bdate_range("2000-01-03", periods=261 * 40)  # weekdays: about 261 a year
    mu_d, vol_d = 0.08 / 261, 0.2 / np.sqrt(261)
    r = rng.normal(mu_d, vol_d, size=(len(idx), 2))
    prices = {k: pd.Series(100 * np.cumprod(1 + r[:, i]), idx) for i, k in enumerate(["x", "y"])}
    res = estimate_inputs(prices, EstimationSettings())
    assert res.periods_per_year == pytest.approx(261, rel=0.005)
    assert res.inputs.vol == pytest.approx([0.2, 0.2], rel=0.02)
    # exact: annualised arithmetic mean and covariance of the simple returns
    rets = pd.DataFrame(prices).pct_change().iloc[1:]
    assert res.inputs.mu == pytest.approx((rets.mean() * res.periods_per_year).to_numpy(), rel=1e-12)
    assert res.inputs.cov == pytest.approx((rets.cov() * res.periods_per_year).to_numpy(), rel=1e-12)
    # statistical: within 3 standard errors (0.2 / sqrt(40 years) each)
    assert res.inputs.mu == pytest.approx([0.08, 0.08], abs=3 * 0.2 / np.sqrt(40))


def test_periods_per_year_by_calendar():
    bdays = pd.bdate_range("2020-01-01", "2024-12-31")
    days = pd.date_range("2020-01-01", "2024-12-31")
    assert infer_periods_per_year(bdays, "daily") == pytest.approx(261, abs=1)
    assert infer_periods_per_year(days, "daily") == pytest.approx(365.25, abs=0.5)
    assert infer_periods_per_year(days, "weekly") == pytest.approx(52.18, abs=0.01)
    assert infer_periods_per_year(days, "monthly") == 12


def test_alignment_inner_join_and_mixed_calendar_warning():
    prices = {"BTC": synthetic_prices("BTC-USD"), "SPY": synthetic_prices("SPY")}
    frame, coverage, _ = align_prices(prices)
    assert (frame.index.day_of_week < 5).all()  # only common (weekday) dates
    assert coverage["BTC"]["weekend_share"] > 0.2
    daily = estimate_inputs(prices, EstimationSettings(frequency="daily"))
    assert any("mixed trading calendars" in w for w in daily.warnings)
    weekly = estimate_inputs(prices, EstimationSettings(frequency="weekly"))
    assert not any("mixed trading calendars" in w for w in weekly.warnings)
    assert weekly.periods_per_year == pytest.approx(365.25 / 7)


def test_resample_drops_incomplete_last_period():
    idx = pd.bdate_range("2024-01-01", "2024-03-13")  # ends on a Wednesday
    df = pd.DataFrame({"a": np.arange(1, len(idx) + 1, dtype=float)}, index=idx)
    w = resample_prices(df, "weekly")
    assert w.index[-1] == pd.Timestamp("2024-03-08")  # last complete week (Friday)
    m = resample_prices(df, "monthly")
    assert m.index[-1] == pd.Timestamp("2024-02-29")


def test_window_truncation_and_overrides():
    short = synthetic_prices("TSLA", start="2023-06-01")
    prices = {"SPY": synthetic_prices("SPY"), "TSLA": short}
    res = estimate_inputs(
        prices, EstimationSettings(expected_returns={"SPY": 0.07}), start=pd.Timestamp("2020-01-01").date()
    )
    assert any("limited by TSLA" in w for w in res.warnings)
    assert res.inputs.mu[0] == 0.07
    assert res.diagnostics["overridden_expected_returns"] == ["SPY"]
    with pytest.raises(InputError):
        estimate_inputs(prices, EstimationSettings(expected_returns={"QQQ": 0.1}))


def test_too_few_observations():
    idx = pd.bdate_range("2024-01-01", periods=20)
    prices = {"a": pd.Series(np.linspace(1, 2, 20), idx), "b": pd.Series(np.linspace(2, 1, 20), idx)}
    with pytest.raises(InputError, match="returns are available"):
        estimate_inputs(prices, EstimationSettings())


# --------------------------------------------------------------------------- mixed frequencies and data checks


def _monthly(series: pd.Series) -> pd.Series:
    return series.resample("ME").last()


def test_mixed_frequencies_use_the_coarsest():
    daily = synthetic_prices("SPY", "2018-01-01", "2024-12-31")
    monthly = _monthly(synthetic_prices("GLD", "2018-01-01", "2024-12-31"))
    res = estimate_inputs({"SPY": daily, "FUND": monthly}, EstimationSettings(frequency="weekly"))
    d = res.diagnostics
    assert d["frequency"] == "monthly" and d["requested_frequency"] == "weekly"
    assert d["native_frequency"] == {"SPY": "daily", "FUND": "monthly"}
    assert any("monthly data" in w for w in res.warnings)
    assert res.periods_per_year == 12
    auto = estimate_inputs({"SPY": daily, "FUND": monthly}, EstimationSettings(frequency="auto"))
    assert auto.diagnostics["frequency"] == "monthly" and not any("requested" in w for w in auto.warnings)
    quarterly = synthetic_prices("AGG", "2010-01-01", "2024-12-31").resample("QE").last()
    q = estimate_inputs({"SPY": synthetic_prices("SPY", "2010-01-01", "2024-12-31"), "Q": quarterly},
                        EstimationSettings(frequency="auto"))
    assert q.diagnostics["frequency"] == "quarterly" and q.periods_per_year == 4


def test_annual_data_is_refused():
    annual = synthetic_prices("GLD", "1990-01-01", "2024-12-31").resample("YE").last()
    with pytest.raises(InputError, match="only annual data"):
        estimate_inputs({"SPY": synthetic_prices("SPY"), "A": annual})


def test_assets_that_never_overlap():
    a = synthetic_prices("SPY", "2018-01-01", "2019-12-31")
    b = synthetic_prices("AGG", "2021-01-01", "2023-12-31")
    with pytest.raises(InputError, match="never overlap"):
        estimate_inputs({"OLD": a, "NEW": b})


def test_stale_history_is_flagged():
    a = synthetic_prices("SPY", "2018-01-01", "2024-12-31")
    b = synthetic_prices("AGG", "2018-01-01", "2024-06-30")
    res = estimate_inputs({"SPY": a, "AGG": b}, EstimationSettings(frequency="weekly"))
    assert any("AGG: prices stop on" in w for w in res.warnings)


def test_fx_coverage_is_checked():
    from efrontier.data.currency import CurrencyConverter
    from efrontier.errors import DataUnavailableError

    prices = synthetic_prices("SAP.DE", "2018-01-01", "2024-12-31")

    class ShortFX(CurrencyConverter):
        def rate(self, ccy, start=None, end=None):
            return synthetic_prices("EURUSD=X", "2023-01-01", "2024-12-31") / 100.0

    with pytest.raises(DataUnavailableError, match="covers only"):
        ShortFX("USD", None).to_base(prices, "EUR")
