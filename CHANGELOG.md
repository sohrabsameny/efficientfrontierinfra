# Changelog

## v0.4 (2026-12-15)

The portfolio most likely to beat luck: the deflated Sharpe ratio.

- **Max DSR.** Every run with price history scores the deflated Sharpe ratio (DSR; Bailey and
  López de Prado, 2014) and marks the portfolio with the highest one: a ring in the maximum-Sharpe
  colour on the frontier, a dashed line in the history charts, a row in the key-portfolio tables.
  The DSR is the probability that a portfolio's true Sharpe ratio beats SR₀, the best that the same
  search would show without skill, allowing for skewness and fat tails.
- **SR₀ from your own search.** By default SR₀, the best Sharpe ratio expected without skill, is
  simulated: every asset's mean is removed, the returns are resampled 200 times and the same
  constrained maximum-Sharpe search runs on each resample; SR₀ is the average best, shown with its
  standard error and the implied number of independent trials. It can instead come from the
  paper's formula with N = the number of assets, N = the effective number of assets (participation
  ratio of the correlation eigenvalues, which deflates too little for larger universes) or your own
  N, with V = 1/(T - 1) or your own V. The expected maximum of N normal variables is computed
  exactly rather than with the paper's large-N closed form. Settings: `analysis.dsr`, *More
  settings*, `--dsr-*` flags. The paper's worked example is reproduced in the tests (0.9004 for
  N = 100, 0.9505 for N = 46).
- **Search.** The best portfolio is searched among every mix within your limits (SLSQP with the
  exact gradient of the DSR z-score, from several feasible starts), or among the frontier points
  only. When expected returns come from EWMA or your views the best mix can sit inside the
  frontier, and a note says so; with unlimited short selling the search falls back to the best
  frontier point.
- **Charts and tables.** A *Deflated Sharpe* tab and `dsr_*.png` chart the DSR and PSR(0) of every
  frontier portfolio against the confidence level; hovering any frontier point or marked
  portfolio shows its DSR; tables give the realised Sharpe ratio, skewness, kurtosis, PSR(0), DSR
  and the years of data the DSR would need to reach the confidence level. The JSON report,
  the CSV tables, the HTML report, the command line and the REST API (`chart=dsr`) carry the same.
- **Project.** `src/efrontier/dsr.py`, `tests/test_dsr.py`; random feasible weights are now
  available on their own (`optimize.sampling.random_weights`); 150 offline tests.

## v0.3 (2026-12-09)

A shared catalogue of assets that every visitor can use.

- **Shared catalogue.** Public market symbols that visitors suggest and the maintainer approves
  (`src/efrontier/catalogue.json`), layered between the built-in assets and each user's own
  (origin `catalogue`). Shared assets cannot be removed and are not exported in bundles.
- **Suggesting.** *Your assets* offers *Suggest for the shared catalogue* for a market-data asset
  with at least 30 recent prices: a GitHub issue with the form filled in. Own data is never offered.
- **Checking and approving.** The `catalogue` workflow checks each suggestion (plain-text fields,
  no clashes, recent prices, a currency convertible to USD) and comments; the repository owner's
  `approved` label adds the entry, runs the catalogue tests, commits to `main` and closes the
  issue. Issue text never reaches a shell command, and a test guards that rule for every workflow.
- **Deployments.** Community Cloud pulls new commits into the running app, which kept modules
  imported before the update next to the new pages (`'AssetSpec' object has no attribute
  'shared'`). `streamlit_app.py` now notices changed source files and imports the package again.
- **Project.** `scripts/catalogue_bot.py`, `.github/ISSUE_TEMPLATE/asset-suggestion.yml`,
  `.github/workflows/catalogue.yml`; 131 offline tests.

## v0.2 (2026-12-09)

Your own data, richer analysis and charts, and a web app ready for Streamlit Community Cloud.

- **Your own data.** Import prices, NAVs, index levels or periodic returns (in percent or as
  decimals) from CSV, TSV, pasted text or Excel. Separators, decimal commas, thousands
  separators, `%` and currency signs, bracket negatives, day-first or month-first dates
  (detected from the row order, or chosen) and header-less files are handled; returns are
  compounded into an index without losing the first return. Imported series live in the
  workspace (`manual` source) and can be exported and imported as one JSON bundle. New commands:
  `efrontier assets import`, `template`, `export`, `import-bundle`; new endpoints:
  `POST /assets/manual`, `GET /assets/{key}/series`, `GET /templates/{values}`, `GET/POST /bundle`.
  A step-by-step guide (`src/efrontier/docs/adding_assets.md`) and synthetic example files.
- **Estimation.** Quarterly and `auto` frequencies; mixed frequencies are measured at the
  coarsest one, with a warning; annual-only data, assets that never overlap and stale histories
  are reported by name; currency conversion checks that the exchange rate covers at least 80% of
  the dates.
- **Analysis.** Reference portfolios (equal weight, inverse volatility, risk parity, maximum
  diversification, each flagged when it breaks your limits) and your own portfolios; portfolios
  chosen by target return, target volatility or risk aversion; risk contributions,
  diversification ratio, effective number of assets, one-year normal VaR and ES; in-sample growth,
  drawdowns, realised CAGR, Sortino and Calmar ratios; per-asset statistics.
- **Charts.** Risk contributions along the frontier, correlation heatmap, growth and drawdown
  charts, per-portfolio composition; reference and own portfolios on the frontier (outlines, so
  close markers stay visible; identical or near-identical portfolios are labelled together);
  random portfolios optionally coloured by Sharpe ratio; labels placed beside their points with
  leader lines when needed; readable log-scale ticks; dark variants of every interactive chart.
  New outputs: `risk`, `correlation` and `history` PNGs, `portfolios` and `growth` CSVs, risk
  contributions in `frontier_points`, a fuller JSON and HTML report.
- **Web app, rebuilt.** Pages for the frontier, direct inputs, adding assets, your assets and a
  guide; click a frontier point to inspect it; explorer; downloads of every output. A public mode
  for shared hosting (per-session data in memory, visitors' own LLM keys only, no server files)
  and a local mode. `streamlit_app.py`, `requirements.txt` and `.streamlit/config.toml` for
  Community Cloud.
- **Fixes.** The price cache mixed up symbols that differ only after a dot: `SAP.DE` and `SAP.F`
  (or `VWRL.L` and `VWRL.AS`) shared one file, so one listing could be served the other's prices.
  File names now keep the symbol's digest, and the cache checks the symbol before using a file.
  Typed-in inputs that make some mix of assets riskless (a correlation of 1 or -1, a zero
  volatility) now raise a warning instead of plotting silently, and the tangency and
  maximum-diversification portfolios are not reported when that mix makes their ratio unbounded.
  A reference portfolio that cannot be built is skipped on its own; before, it removed all of
  them. US futures that Yahoo quotes in cents (`USX`, such as `KE=F` and `ZW=F` wheat) are scaled
  to dollars; before, the run stopped while looking for a USX exchange rate. Uploaded Excel files
  are parsed with `defusedxml`, and pasted text is capped at 5 MB.
- **Project.** MIT licence, GitHub Actions on Python 3.10, 3.12 and 3.14 plus a check of the
  Community Cloud requirements, 93 offline tests (pandas 2 and 3) and live API checks.

## v0.1 (2026-12-09)

First version.

- Optimisation: closed-form Markowitz frontier for the budget-only case; constrained frontier
  (long-only default, per-asset bounds, group limits) as convex QPs with cvxpy and Clarabel;
  global minimum-variance, highest-return and exact tangency portfolios; inefficient branch;
  optional unconstrained overlay.
- Estimation: inner-join alignment across calendars, daily, weekly or monthly returns, inferred
  annualisation, historical or EWMA means, sample, Ledoit-Wolf (constant correlation) or EWMA
  covariance, per-asset expected-return overrides, diagnostics and warnings.
- Data: Yahoo Finance, Binance, CoinGecko and CSV sources; on-disk price cache; conversion to a
  base currency with Yahoo FX rates, minor units and stablecoins handled.
- Assets: registry with a built-in catalogue of liquid ETFs and major crypto assets; explicit
  provider:symbol references; free-text references resolved by an LLM agent (Claude or
  OpenRouter) that searches and probes the data sources, with deterministic validation,
  confirmation and an audit trail.
- Outputs: PNG charts, interactive HTML report (light and dark), CSV tables and a JSON report,
  all versioned in their file names.
- Interfaces: CLI (`efrontier`), REST API (FastAPI), web app (Streamlit), Python API.
- Tests: 53 offline tests plus live API checks.
