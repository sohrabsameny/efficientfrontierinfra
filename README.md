# efrontier v0.15: efficient frontier infrastructure

[![tests](https://github.com/sohrabsameny/efficientfrontierinfra/actions/workflows/tests.yml/badge.svg)](https://github.com/sohrabsameny/efficientfrontierinfra/actions/workflows/tests.yml)

**English** · [العربية](README.ar.md) · [简体中文](README.zh.md) · [فارسی](README.fa.md)

Builds and plots the **efficient frontier** (expected return against standard deviation) for any
set of assets: market data, official series from FRED, products with a fixed yearly growth, your
own price or return series, or assumptions you type in. It
estimates annualised expected returns and covariances, solves the mean-variance problem under your
limits, compares the result with reference and your own portfolios, marks the portfolio with the
highest **deflated Sharpe ratio** (the one most likely to beat luck) and the **Wasserstein DRO**
portfolio (the best worst case over every return distribution close to the history), draws the
robust frontier, and produces interactive and static charts with machine-readable reports. It
also follows the highest-DSR portfolio **through time**: the same search in rolling windows over
up to 25 years or more, shown as one interactive atlas. Beside the frontier, **fourteen methods**
from recent research (jump-model regimes, tax-loss harvesting, a trading-cost term, decision-focused
forecasts, diversity weighting, signature portfolios, entropy pooling, conformal robust optimisation,
nonlinear shrinkage, hierarchical risk parity, causal graphs, a goals-based planner, a reference
portfolio and an overfitting audit of all the others) are each tested after trading costs
against a benchmark of their own, with a deflated Sharpe test of the gain. Everything can be computed
in **US dollars, Chinese yuan, Japanese yen, euros or British pounds**, whatever currency an asset
trades in. The app speaks **English, Arabic, Chinese (simplified) and Persian**, and every phrase on the
screen **explains itself** in the language you read: rest the pointer on it.

New assets can also be described in plain words ("Emaar Properties", "the Arbitrum token"): with a
Claude or OpenRouter key, an LLM agent identifies the instrument and the data source. Prices always
come from the market-data APIs or from your files, never from the model.

```
assets ──> registry · your own data · LLM resolver ──> price sources + cache ──> currency conversion
       ──> estimation (returns, mean, covariance) ──> optimiser (closed form or QP) + analytics
       ──> charts (PNG, HTML) + reports (CSV, JSON) ──> web app · CLI · REST API · Python
```

## The web app

Run it locally with `efrontier web`, or deploy it on Streamlit Community Cloud (below). Pages:

* **Frontier**: choose assets, by category if you like (equities, bonds and cash, real estate,
  commodities, crypto; an overview table lists each asset's category and type), and settings
  (history, frequency, estimators, risk-free rate,
  long-only or short selling, weight caps, per-asset limits, group limits, your own expected
  returns, your own portfolios, the deflated Sharpe ratio's trials and confidence, the Wasserstein
  radius and CVaR), compute, and explore eleven tabs: the frontier (click any point to see its
  weights, risk, DSR and worst case), the deflated Sharpe ratio along the frontier with the Max DSR
  portfolio, the Wasserstein DRO (robust frontier, minimax weights against the radius, the
  cross-validation that chose the radius, worst cases of every key portfolio), allocation and risk contributions
  along the frontier, correlation heatmap, in-sample history and drawdowns, a table of key
  portfolios with risk measures, asset statistics, an explorer (target return, target volatility,
  risk aversion or your own weights) and downloads (HTML report, CSV tables, JSON, YAML
  configuration, PNG charts).
* **Through time**: the maximum-DSR portfolio in rolling windows of 6 months, 1 year or longer
  (by default 24 two-year windows, a year apart, back 25 years), each with its own short-term
  rate. One interactive atlas shows the weights of every window as a river of ribbons and as one
  curve per asset, the DSR of each window's mix against the confidence line, what was bought and
  sold between windows, the risk-free rate, which assets had prices in each window, the mix's path
  through the weight triangle (or through risk and return) and each asset's weights across
  windows; Play walks through the windows. Below it, any window's details, every window as a
  table, and downloads (interactive HTML, CSV, JSON).
* **Direct inputs**: a frontier from expected returns, volatilities and correlations you type in.
* **Exchange rates**: every conversion between the five base currencies, daily since 1986 (the euro
  since 1999), with a chart, today's table, each currency's short-term rate and CSV downloads.
* **Methods**: fourteen pages, one per method, each with its settings, a growth chart against its
  benchmark, its statistics, its own charts, how to read it and the published evidence, and
  downloads (JSON, CSV):
  * **Regimes**: each asset's bull and bear regimes from a statistical jump model, labelled
    walk-forward, and a portfolio that moves an asset to cash while it is bearish;
  * **Tax harvesting**: tax lots, losses harvested and credits by year, and the tax alpha after and
    before the final sale, with your rates and the wash-sale rule;
  * **Trading costs**: monthly re-optimisation that charges itself for trading against one that
    does not, with net Sharpe ratio and turnover for every cost multiplier;
  * **Learned forecasts**: return forecasts fitted by the cost of the decisions they drive
    (decision-focused learning) against least squares;
  * **Diversity**: diversity-weighted portfolios for several p against the benchmark left to drift,
    with their return split into drift and generating function;
  * **Signatures**: tilts linear in the level-2 signature of the recent price path, against the
    move alone;
  * **Views and tail risk**: past scenarios reweighted until they agree with a momentum view or with
    expected returns you type in, then mean against CVaR;
  * **Calibrated worst case**: a robust mix whose worst case is sized by past forecast errors;
  * **Covariance shrinkage**: minimum variance on nonlinear (QIS) against linear shrinkage;
  * **Risk tree**: hierarchical risk parity, with the Schur dial to minimum variance;
  * **Causal links**: a graph of which asset moves which, and the mix it implies;
  * **Goal planner**: how much risk to take each year to reach an amount by a date;
  * **Reference portfolio**: one budget of active risk around a simple mix;
  * **Overfitting audit**: how much of the best result here is the luck of having tried many.

  Under the Frontier page's results, **Methods at a glance** runs all fourteen on the same assets, with
  the run's maximum-DSR mix as the base portfolio, and shows one card each, linked to its page.
* **Add assets**: your own data (CSV, Excel or pasted rows, with a live preview), a market symbol
  (Yahoo Finance, CoinGecko, Binance, with search), or a description resolved by an LLM.
* **Your assets**: preview, remove, export and import your assets as one JSON bundle.
* **Guide**: how to add your own data, and how every number is computed.
* **Glossary**: every term of the app, by topic or by search.

**Learning as you go.** Rest the pointer on any phrase (a setting, an option, a tab, a menu entry, a chart's
legend, a table's column or row, a term inside a sentence) and a card explains it in at least two short
paragraphs, what it is and how to use it here, with a link to Wikipedia or to the original paper. Terms
inside a sentence have a dotted line below them. The question marks beside settings and figures show the
same text by keyboard and on touch screens. A switch at the foot of each page turns the cards off. The
downloaded HTML pages carry them too, offline. The texts are plain Markdown in
`src/efrontier/glossary/terms/`, one file per topic and language, and the tests check that no phrase is left without one.

**Four languages.** The app opens in the language of the browser: English, العربية, 简体中文 or فارسی. The list in the
header changes it at any time, keeps every setting and result, and is remembered in a cookie that holds nothing else;
`?lang=fa` in an address opens the app in that language. Everything follows: menus, settings, messages, tables, charts and
their buttons, the 587 learning texts with links to the Wikipedia of the language, both guides, and what you download to read,
the HTML report, the through-time page and the PNG charts. Arabic and Persian pages run from right to left, Persian ones with
Persian digits and separators, Chinese ones with Chinese punctuation and dates, and your own files may use the digits, dates and
column names of any of them. Tickers, names of funds, citations and formulas stay as they are, and so do files for other
programs (CSV, JSON, YAML), the command line and the REST API, which are in English.

The app follows the visitor's light or dark setting, and so do the charts.

**Public mode** (the default for `streamlit run streamlit_app.py`, used on Community Cloud): each
browser session has its own asset list and imported data, in memory only. Nothing a visitor adds
is written to disk or seen by anyone else, and a reload starts afresh (export a bundle to keep your
assets). Visitors who want the LLM paste their own key; it is used only for that session's
requests and never saved or logged, and keys in the server environment are never used. The `csv`
source, which reads files on the server, is off. **Local mode** (`efrontier web`) keeps your
registry and data in `EFRONTIER_HOME` and may take LLM keys from the environment.

## Install

Python 3.10 or newer (tested on 3.10, 3.12 and 3.14).

```bash
git clone https://github.com/sohrabsameny/efficientfrontierinfra.git
cd efficientfrontierinfra
python -m venv .venv && . .venv/bin/activate
pip install -e ".[all,dev]"      # core + REST API + web app + tests
efrontier web                    # http://127.0.0.1:8501
```

`pip install -e .` installs the core and the command line only.

## Quick start on the command line

```bash
# Four built-in assets, weekly returns over 5 years, 4% risk-free rate
efrontier frontier SPY AGG GLD BTC --rf 0.04 --frequency weekly --covariance ledoit_wolf

# Deflate for the 20 configurations you tried before this one, at 90% confidence
efrontier frontier SPY AGG GLD BTC --rf 0.04 --frequency weekly --dsr-trials 20 --dsr-confidence 0.9

# Worst case over a Wasserstein ball of your own radius (0.1 median asset volatilities a period), CVaR 90%
efrontier frontier SPY AGG GLD BTC --rf 0.04 --frequency weekly --dro-radius 0.1 --dro-cvar 0.9

# The maximum-DSR mix in 24 two-year windows back 25 years, each with its own short-term rate
efrontier rolling SPY AGG GLD --window 2 --step 1 --years 25

# Six-month windows, six months apart, over the last 10 years (daily returns: about 126 per window)
efrontier rolling SPY AGG GLD --window 0.5 --step 0.5 --years 10

# The fourteen methods: one, or all of them with a base portfolio and settings of your own
efrontier methods costs SPY AGG GLD --cost-bp 15 --set multiplier=10
efrontier methods goals SPY AGG GLD --set goal=500000 --set horizon=15
efrontier methods all SPY AGG GLD EEM --weights SPY=0.4,AGG=0.3,GLD=0.2,EEM=0.1 --set regimes.penalty=25

# The same frontier for an investor who counts in yuan, and the exchange rates behind it
efrontier frontier AAPL TOPIX FTSE100 CSI300 --currency CNY
efrontier fx CNY --all

# Full configurations (see configs/)
efrontier run configs/example_long_only.yaml
efrontier run configs/example_own_data.yaml     # market assets plus a fund of your own
efrontier run configs/example_moments.yaml      # your own assumptions, no market data
```

Each run writes a timestamped folder under `runs/` (the version is in every file name):

| File | Content |
| --- | --- |
| `frontier_v0.15.html` | Interactive report with every chart and table (light and dark themes, works offline) |
| `frontier_v0.15.png` | Frontier with assets, GMV, maximum Sharpe, Max DSR, Wasserstein DRO, reference and your portfolios, capital market line |
| `dsr_v0.15.png` | Deflated Sharpe ratio and PSR(0) of every frontier portfolio (with price history) |
| `dro_v0.15.png`, `robust_frontier_v0.15.png` | Minimax weights against the Wasserstein radius with the cross-validation; the robust frontier (with price history) |
| `weights_v0.15.png`, `risk_v0.15.png` | Weights and risk contributions along the efficient frontier |
| `correlation_v0.15.png` | Correlation heatmap |
| `history_v0.15.png` | Growth of 1 and drawdowns of the key portfolios (with price history) |
| `frontier_points_v0.15.csv` | Every frontier portfolio: return, volatility, Sharpe ratio, weights, risk contributions, DSR |
| `portfolios_v0.15.csv` | Key portfolios with VaR, ES, diversification ratio, effective N, in-sample history measures, DSR and worst cases |
| `dro_path_v0.15.csv`, `robust_frontier_v0.15.csv` | The minimax portfolio at every radius with each fold's out-of-sample cost; the robust frontier |
| `asset_inputs_v0.15.csv`, `correlation_v0.15.csv`, `growth_v0.15.csv` | Inputs and statistics per asset, correlations, growth paths |
| `report_v0.15.json` | Everything above plus the configuration, data coverage, estimator diagnostics, the DSR benchmark and the DRO radius |

## Your own data

Bring a fund NAV, a private asset, a portfolio you track or an index you compute: a CSV or Excel
file (or pasted rows) with a date column and a value column, as prices or as returns, daily to
quarterly. Decimal commas, day-first dates, `%` signs and other common formats are read and shown
in a preview before anything is added.

```bash
efrontier assets template --values prices > my_fund.csv      # a template to fill in
efrontier assets import MYFUND my_fund.csv --name "My fund" --currency EUR
efrontier frontier SPY AGG MYFUND --frequency auto --rf 0.04
```

The full rules, the web-app steps, Python and REST examples and a troubleshooting table are in
**[the guide to adding assets](src/efrontier/docs/adding_assets.md)** (also on the app's Guide
page), in [Arabic](src/efrontier/docs/adding_assets.ar.md), [Chinese](src/efrontier/docs/adding_assets.zh.md) and
[Persian](src/efrontier/docs/adding_assets.fa.md) too. `examples/own_data/` has three synthetic files in different formats to try.

## Market assets and the LLM

An asset reference in a config or on the command line can be:

| Form | Example | Resolved by |
| --- | --- | --- |
| Registry key or alias | `SPY`, `gold`, `bitcoin`, `MYFUND` | the registry (built-in list plus your assets) |
| Provider and symbol | `yahoo:SAP.DE`, `binance:ETHUSDT`, `coingecko:arbitrum`, `fred:DCOILBRENTEU`, `csv:data/fund.csv#Close` | no lookup |
| Synthetic | `synthetic:compound:6%:2000-08-30`, `synthetic:compound:12%:2000-08-30:yahoo:GC=F`, `synthetic:note:6%:2y:2000-08-30` | computed: a fixed yearly growth, on its own, on top of another asset's price, or as notes valued against Treasury yields |
| Free text | `Emaar Properties`, `{query: "Arbitrum token", key: ARB}` | the LLM resolver, then stored |

Data sources: **Yahoo Finance** (equities, ETFs, indices, funds, FX, futures, major crypto; prices
adjusted for splits and dividends), **Binance** spot pairs, **CoinGecko** (long-tail tokens; 365
days on the free tier), **FRED**, the St. Louis Fed's database (official series such as the EIA
Brent spot price and the Case-Shiller home price index; through the official FRED API when
`FRED_API_KEY` holds a free key, otherwise through FRED's public download, which often does not
answer cloud servers), **synthetic** assets (a fixed yearly growth, exact, or held as notes valued
against Treasury yields), **CSV** files and **your own data**. All prices are converted to `data.base_currency` (USD by default; CNY, JPY, EUR or GBP)
at each day's exchange rate: Federal Reserve rates shipped with the package, then Yahoo's for the newest days.

Ready in the asset list, grouped by category (the web app filters by it; `efrontier assets
list` prints it):

| Category | Assets |
| --- | --- |
| Equities | SPY, QQQ, IWM, EFA, EEM and large US stocks; in pounds `FTSE100`, `HSBA.L`, `AZN.L`, `BP.L`; in yen `TOPIX`, `TOYOTA.T`, `SONY.T`, `NTT.T`; in euros `EURO50`, `SAP.DE`, `SIE.DE`, `MC.PA`; in yuan `CSI300`, `MOUTAI.SS`, `CMB.SS`, `PINGAN.SS` |
| Bonds and cash | AGG, BIL (T-bills), SHY, IEF, TLT, EDV; `USD6`, a US dollar unit compounding 6% a year; `USD6MTM`, the same 6% held as 2-year notes and valued against the 2-year Treasury yield; `JAAA`, a real fund close to USD6 (AAA CLOs, since 2020); local government bond funds `GILTS` (GBP), `JPBONDS` (JPY), `EURBONDS` (EUR), `CNBONDS` (CNY) |
| Real estate | VNQ, IYR, RWO, VNQI and the Case-Shiller US home price index (monthly) |
| Commodities | gold and silver spot (COMEX front-month, since 2000), GLD, Brent spot (EIA via FRED, since 1987), WTI, wheat, DBC; `GOLD12` and `GOLD9`, gold funds paying 12% and 9% a year in gold |
| Crypto | BTC, ETH, SOL, ARB |

The synthetic assets start on 30 August 2000 at one ounce of gold or one dollar. `USD6` has no
risk at all for a dollar investor (in another base currency it carries the exchange rate's); `USD6MTM` keeps its 6% at every maturity but falls when Treasury yields rise, as a
real 2-year note would; `JAAA` adds what a real issuer carries, credit and liquidity risk.
Every asset has a category (what it is exposed to) and a type (stock, ETF, futures, FRED series,
synthetic, your data). Your own assets take their category from the asset class unless you
choose one.

```bash
export ANTHROPIC_API_KEY=sk-ant-...    # or OPENROUTER_API_KEY=sk-or-...
efrontier assets add "Emaar Properties"
efrontier assets add-manual EMAAR --provider yahoo --symbol EMAAR.AE --class equity
```

The agent searches the sources, probes candidate symbols and submits one with a confidence, a
rationale and alternatives; efrontier checks it independently (at least 30 daily prices, no key
collision), and you accept it or not. Keys are never written to disk, logs or reports, and a
config file containing a key is rejected. Default models: `claude-sonnet-5-5` (Anthropic API
version `2026-10-21`) and `anthropic/claude-sonnet-5.5` on OpenRouter.

## Configuration

`efrontier example` prints a commented configuration. Main sections:

| Section | Keys |
| --- | --- |
| top level | `name`, `assets` or `moments`, `risk_free_rate` |
| `period` | `start`, `end`, `lookback_years` (default 5) |
| `estimation` | `frequency` (daily, weekly, monthly, quarterly, auto), `mean` (historical, ewma), `covariance` (sample, ledoit_wolf, ewma), `halflife`, `periods_per_year`, `expected_returns` (your views), `min_observations` |
| `constraints` | `short_selling` (default false), `default_bounds`, `bounds` per asset, `groups` with `min` and `max` |
| `frontier` | `points`, `engine` (auto, analytic, qp), `include_inefficient`, `compare_unconstrained`, `solver` |
| `analysis` | `reference_portfolios` (equal_weight, inverse_volatility, risk_parity, max_diversification), `custom_portfolios` (name: {asset: weight}), `normalise_custom`, `dsr` (`enabled`, `sr0_from`: simulated, assets or effective_assets, `trials`, `trials_variance`, `simulations`, `confidence`, `search`: all or frontier), `dro` (`enabled`, `radius`: null for cross-validation, `radius_unit`: volatility or return, `risk_aversion`, `cvar_level`, `folds`, `robust_frontier`) |
| `plot` | `png`, `html`, `title`, `random_portfolios`, `color_cloud_by_sharpe`, `show_assets`, `show_cml`, `show_reference`, `show_custom`, `log_growth`, `plotlyjs` (embed or cdn) |
| `llm` | `provider`, `model`, `api_key_env`, `auto_accept`, `min_confidence`, `max_turns`, `max_tokens`, `extra` |
| `data` | `base_currency` (null keeps quotes as they are), `cache_ttl_hours`, `refresh` |
| `output` | `dir`, `timestamped` |

## Method

In short: simple returns on the dates all assets share, annualised; historical or EWMA means
(or your own views); sample, Ledoit-Wolf or EWMA covariance; the frontier as the closed-form
Markowitz solution when only the budget applies, otherwise as convex quadratic programmes (cvxpy
with Clarabel) under your limits; exact maximum-Sharpe and maximum-diversification portfolios;
risk parity by coordinate descent; the deflated Sharpe ratio of Bailey and López de Prado (2014),
with SR₀ simulated by rerunning your search on no-skill resamples (or set from an N), and the
portfolio that maximises it under your limits; the worst-case mean-CVaR portfolio over a
Wasserstein ball (Mohajerin Esfahani and Kuhn, 2018), its radius from blocked 5-fold
cross-validation, and the robust mean-variance frontier (Blanchet, Chen and Zhou, 2022); through
time, the same maximum-DSR search on each rolling window's prices alone; and beside the frontier,
fourteen methods tested after costs, with the deflated Sharpe ratio of each backtest's gain over a
benchmark of its own.
**[How the frontier is computed](src/efrontier/docs/method.md)** has every
formula, the measures in the tables and where the estimates mislead (also in [Arabic](src/efrontier/docs/method.ar.md),
[Chinese](src/efrontier/docs/method.zh.md) and [Persian](src/efrontier/docs/method.fa.md)).

## Deploy on Streamlit Community Cloud

The repository is ready as it is: `streamlit_app.py` at the root is the entry point,
`requirements.txt` lists the packages, `.streamlit/config.toml` holds the settings.

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub and allow access to
   your repositories.
2. **Create app**, then **Yup, I have an app**.
3. Repository `sohrabsameny/efficientfrontierinfra`, branch `main`, main file path `streamlit_app.py`.
4. Optional: choose the address, for example `efficient-frontier.streamlit.app`.
5. **Advanced settings**: Python 3.12. Secrets (see `.streamlit/secrets.toml.example`; never an
   LLM key): `FRED_API_KEY`, a free FRED API key, without which the FRED series (`BRENT`,
   `CASESHILLER`) fail on Community Cloud after about 20 seconds; optionally a CoinGecko key.
   Secrets can also be added later: on share.streamlit.io, the app's ⋮ menu → **Settings → Secrets**.
6. **Deploy**. The first build takes a few minutes; later pushes to `main` redeploy by themselves.

Community Cloud puts an app to sleep after 12 hours without traffic; any visitor can wake it with the
button on the sleeping page.

## Shared catalogue

Assets a visitor adds live only in their session. Every visitor can use the built-in assets and the
**shared catalogue** (`src/efrontier/catalogue.json`): public market symbols and FRED series that
visitors suggested and you approved, and synthetic assets built on them. Anyone's own data never
enters it.

1. On **Your assets**, a visitor selects one of their market-data assets and chooses *Suggest for
   the shared catalogue*. GitHub opens a new issue from `.github/ISSUE_TEMPLATE/asset-suggestion.yml`
   with the key, provider, symbol, name, class and the prices the app found.
2. The `catalogue` workflow (`.github/workflows/catalogue.yml`) checks the definition (plain text,
   no links, no clash with an existing key, alias or symbol) and that the symbol returns at least 30
   prices, the last one less than 30 days old, in a currency it can convert to USD. It comments with
   the result and labels the issue `validated` or `needs-changes`; editing the issue runs the check again.
3. To accept, add the `approved` label (only the repository owner's label counts). The workflow
   checks again, adds the entry to `catalogue.json`, runs the catalogue tests, commits to `main` and
   closes the issue; Community Cloud redeploys from that commit. To refuse, close the issue.

The workflow reads issue text only from GitHub's event file (`scripts/catalogue_bot.py`), never
inside a shell command. To try a symbol without an issue: **Actions → catalogue → Run workflow**,
or `python scripts/catalogue_bot.py try --provider yahoo --symbol AAPL`. The catalogue can also be
edited by hand; `tests/test_catalogue.py` checks every entry by the same rules. FRED suggestions
need a repository secret `FRED_API_KEY` (**Settings → Secrets and variables → Actions**), because
FRED's keyless download often does not answer GitHub's runners; the workflow passes it only to the
steps that fetch prices.

## REST API

```bash
efrontier serve --port 8000            # needs efrontier[api]; docs at http://127.0.0.1:8000/docs
curl -s localhost:8000/frontier -H 'content-type: application/json' \
     -d '{"assets": ["SPY", "AGG", "GLD"], "risk_free_rate": 0.04}'
curl -s 'localhost:8000/frontier?format=png&chart=risk' -H 'content-type: application/json' -d @config.json -o risk.png
```

| Endpoint | Purpose |
| --- | --- |
| `POST /frontier?format=json\|html\|png&chart=frontier\|weights\|risk\|correlation\|history\|dsr\|dro\|robust_frontier` | Run a configuration (same schema as the YAML files) |
| `POST /rolling?format=json\|html` | The maximum-DSR portfolio in rolling windows: `{"config": {...}, "window_years": 2, "step_years": 1, "span_years": 25, "risk_free_rate": "tbill"}` |
| `GET /fx/{USD\|CNY\|JPY\|EUR\|GBP}?years=25` | Daily exchange rates of the other four currencies in that one |
| `GET /methods` | The fourteen methods with their settings, defaults and evidence |
| `POST /methods/{regimes\|taxloss\|costs\|dfl\|diversity\|signatures\|entropy\|conformal\|shrinkage\|hrp\|causal\|goals\|reference\|audit\|all}` | Run one method, or all of them: `{"config": {...}, "settings": {"penalty": 25}, "weights": {"SPY": 0.6, "AGG": 0.4}, "risk_free_rate": "tbill"}`; for `all`, `settings` holds one object per method |
| `GET /assets`, `GET /assets/{key}`, `GET /assets/{key}/series` | Registry entries and price series |
| `POST /assets`, `DELETE /assets/{key}` | Add a market symbol (or an accepted LLM proposal); remove one of your assets |
| `POST /assets/manual` | Add your own data (CSV text, or a base64 Excel file) |
| `POST /assets/resolve` | Ask the LLM to identify an asset (key in `X-LLM-API-Key`); stores nothing |
| `GET /templates/{values}`, `GET /bundle`, `POST /bundle` | Templates for your data; export and import bundles |

When a free-text asset needs confirmation, `/frontier` answers HTTP 409 with the proposal; POST its
`spec` to `/assets` to accept it. Set `EFRONTIER_API_TOKEN` to require a bearer token.

## Python

```python
from efrontier import MarketInputs, Constraints, compute_frontier

m = MarketInputs.from_vol_corr(["Bonds", "Stocks"], [0.03, 0.08], [0.05, 0.18], [[1, 0.1], [0.1, 1]])
f = compute_frontier(m, Constraints.long_only(m.assets), risk_free_rate=0.02)
print(f.tangency.weights, f.to_frame().head())

from efrontier.config import load_config
from efrontier.pipeline import run
result = run(load_config("configs/example_long_only.yaml")[0])
for a in result.analytics():
    print(a.label, round(a.sharpe or 0, 2), round(a.diversification_ratio, 2), a.dsr.get("dsr"))
print(result.dsr.verdict(), result.dsr.best.weights_dict(result.inputs.assets))
print(result.dro.describe(), result.dro.stats["worst_case_return"])
```

## Layout

```
streamlit_app.py      entry point for Streamlit Community Cloud
requirements.txt      packages for Community Cloud
.streamlit/           app settings; secrets.toml.example
src/efrontier/
  model.py            inputs, constraints, portfolios, results
  optimize/           analytic.py (closed form), qp.py (cvxpy), portfolios.py, sampling.py
  estimation.py       alignment, resampling, estimators, annualisation; frequency.py
  analytics.py        risk contributions, tail risk, in-sample history
  dsr.py              deflated Sharpe ratio, its benchmark and the Max DSR search
  rolling.py          the maximum-DSR portfolio in rolling windows; atlas.py draws it
  methods/            one module per method, in the order of the Methods menu; common.py backtests them all
  dro.py              Wasserstein DRO: worst-case mean-CVaR portfolio, radius by cross-validation, robust frontier
  data/               yahoo, coingecko, binance, fred, synthetic, csv and manual (your data) sources; cache; currency
  assets.py           asset registry and references
  catalogue.py        shared catalogue: suggestion links, checks; catalogue.json holds the entries
  llm/                providers.py (Claude, OpenRouter), resolver.py (agent)
  config.py           run configuration schema
  pipeline.py         workspace and end-to-end runs
  plotting.py         matplotlib and Plotly charts, HTML report
  report.py           output files
  cli.py, service.py  command line, REST API
  webapp/             Streamlit app: app.py, app_pages/, components.py, methods_ui.py, learn.py, state.py; languages.py,
                      display.py, page.js and page.css: the switch of language, tables and layout in both directions
  i18n.py             languages: texts, numbers, dates and lists in the language in use; typography.py: fonts and charts
  locale/             ar.json, zh.json, fa.json: English text to translation; fonts/
  docs/               adding_assets.md, method.md (also shown in the app), each in four languages
  glossary/           terms/: the learning texts, one file per topic and language; hover.js: the cards; lookup and search
configs/              example configurations
scripts/              translations.py: what is left to translate; fonts.py; catalogue_bot.py, run by the catalogue workflow
.github/              tests and catalogue workflows; the asset suggestion form
examples/own_data/    synthetic files in several formats
tests/                offline tests; tests/test_live.py calls the real APIs
```

## Translations

The English text in the code is the key of its translation: `tr("Compute frontier")` looks in
`src/efrontier/locale/<language>.json`. After a change of a text, or for a new one:

```bash
python scripts/translations.py           # what is missing or odd, for every language
```

The learning texts are in `glossary/terms/<language>/<topic>.md` and the guides in `docs/<guide>.<language>.md`. The tests fail
while a text, an entry or a guide is missing, a value got lost, a page still shows English, or a translation leaves the style
of its language, such as Latin commas in Arabic or a missing half-space in Persian. `i18n.py` explains the few signs in a text.
The fonts for Arabic script and for Chinese PNG charts are parts of Vazirmatn, Noto Sans Arabic and Noto Sans SC
(SIL Open Font License, in `locale/fonts/`).

## Tests

```bash
pytest                                   # offline: synthetic prices, scripted LLM sessions, the web app
EFRONTIER_LIVE_TESTS=1 pytest -m live    # real Yahoo, CoinGecko and Binance calls
```

GitHub Actions runs the offline tests on Python 3.10, 3.12 and 3.14, and the web-app tests against
`requirements.txt` as Community Cloud installs it.

## Limits worth knowing

- The frontier is only as good as its inputs. Historical means are noisy; prefer your own views,
  shrinkage and limits for decisions, and treat the chart as an estimate rather than a forecast.
- History charts are in-sample: the weights were chosen with the same data. So is the deflated
  Sharpe ratio, and it deflates only for the tries it knows about: set `analysis.dsr.trials` to
  count the asset sets, windows and settings you tried before.
- A riskless asset (the 6% dollar unit, measured weekly) takes the low-risk end of the frontier and
  makes the maximum Sharpe ratio unbounded while it beats the risk-free rate; smoothed series (the
  Case-Shiller index) look less risky than they are. Both come with warnings.
- The Wasserstein DRO guards against distributions within its radius of the history, not against
  everything: the radius comes from the same data (by cross-validation), and with few returns the
  folds are short and the radius noisy. It needs price history, so direct inputs have none.
- Yahoo Finance is unofficial and rate-limits heavy use; the cache (12 hours by default) keeps
  repeated runs light.
- FRED's keyless download often accepts a request from a cloud server and never answers it. Without
  `FRED_API_KEY`, a FRED asset then fails after about 20 seconds; with the key, the official API is
  used. The key is never shown, logged or cached.
- CoinGecko without a paid key gives 365 days, which shortens the common window of any set that
  includes such an asset.
- The methods are backtests on one history (the goal planner simulates futures from it) with simple costs and simplified tax rules. Their
  DSR deflates only for the variants each page tries, and a base mix from a frontier fitted on the
  same history uses hindsight: compare each method with its benchmark, not the absolute numbers.
- For analysis and education, not investment advice.

## Licence

MIT, see [LICENSE](LICENSE).
