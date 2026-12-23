# Changelog

## v0.15 (2026-12-23)

The app speaks four languages: English, Arabic, simplified Chinese and Persian.

- **Everything is translated**: 1,761 texts of menus, settings, messages, tables, charts, footers and notes, the 587
  learning texts with links to the Wikipedia of each language, and both guides. The HTML report, the through-time page
  and the PNG charts come in the language of the page they were made on.
- **Choosing**: the browser's language at first, the list in the header at any time, or `?lang=ar`, `zh` or `fa` in the
  address. A change keeps every setting, the open tab and the results, and counts for the next visit. The list keeps clear of
  the buttons that Streamlit Community Cloud adds to the header, and Streamlit's own menu and messages are translated as well.
- **Right to left**: Arabic and Persian pages, menus, forms, tables, sliders and legends are mirrored, on phones too. The
  charts themselves keep their axes, and numbers, tickers and formulas inside a sentence stay in order.
- **The style of each language**: Persian digits, separators and half-spaces; Arabic plurals with five forms and Gulf month
  names; Chinese punctuation, dates and line breaks. Fonts for Arabic script travel with the package.
- **Your own data** may use Persian, Arabic or full-width digits, Chinese dates and column names such as تاریخ, السعر or 收盘价.
  Numbers can be typed in Persian or Arabic digits everywhere.
- **Fixed: sliders in browsers set to Persian or Arabic.** Only half of a slider was mirrored there, so the knob stood away
  from the end of its coloured line.
- Files for other programs (CSV, JSON, YAML), the command line and the REST API stay in English.
- PNG charts in Arabic and Persian need matplotlib 3.11 or newer; on Python 3.10, two small packages do its part. An upgrade
  with `pip install -e ".[all,dev]"` brings what is missing.
- For developers: `efrontier.i18n`, `scripts/translations.py` (what is left to translate) and `scripts/fonts.py`. Small axis
  percentages show as many digits as they need, and a share of zero never reads as -0%.

## v0.14 (2026-12-22)

Every phrase explains itself. Rest the pointer on a setting, an option, a tab, a menu entry, a chart's
legend, a table's column or row, a button, an asset or a term inside a sentence, and a card says in at
least two short paragraphs what it is and how to use it here, with a link to Wikipedia and, for the
methods, to the original paper.

- **586 entries** in twelve topics, from the risk-free rate and basis points to Wasserstein balls and
  conformal sets, with a text of its own for each of the 69 shared assets. Assets you add get one made
  from what the app knows about them.
- **Two routes, one text.** Settings, figures and table columns have a question mark or a tooltip that also
  works by keyboard and touch. Everything else has hover cards: the pointer can move into a card to scroll
  or follow a link, and Esc closes it. A card never covers the next tab or button, nor an open menu. Terms
  inside a sentence have a dotted line below them. **Explain phrases on hover**, at the foot of each page,
  turns the cards off.
- **Glossary page** under Help: read a topic from top to bottom, or search.
- **HTML report and through-time page** carry the cards too, offline.
- The texts are Markdown files in `src/efrontier/glossary/terms/`; the tests check that every phrase of every
  page has an entry, and that Python and the browser script find the same one.
- **Fixed: withdrawn prices.** When a price series is downloaded again, it now replaces its whole period in
  the cache. Before, a wrong price on a day without trading stayed even after the source had removed it.
- The menu entry Covariance is now called Covariance shrinkage, so that it is not confused with the setting.
  The tables on Your assets have proper column names.

## v0.13 (2026-12-22)

Eight more methods beside the frontier, ranked 7 to 14 in the evidence review, each with its own page,
a card on the Frontier page, `efrontier methods` and `POST /methods/{name}`.

- **Entropy pooling and CVaR**: views reweight past scenarios; your own views give today's mix.
- **Conformal robust optimisation**: a worst case sized by past forecast errors, with its coverage.
- **Nonlinear covariance shrinkage** (QIS) against linear shrinkage and the raw sample.
- **Hierarchical risk parity and Schur**: a dial from the risk tree to minimum variance.
- **Causal graph portfolio**: which asset moves which, and minimum variance on what that implies.
- **Goals-based planner**: the yearly mix that makes reaching an amount by a date most likely.
- **Reference and total portfolio**: one budget of active risk around a simple mix.
- **Overfitting audit**: every strategy of the other pages counted as a try, the probability of backtest
  overfitting, and whether following the best so far would have paid. **Run all 14** hands it the results
  of the others.

Published evidence gives these eight little or no extra return; each page says so and shows its own
benchmark. The frontier map has twice as many random portfolios: 4,000 by default, up to 20,000.

## v0.12 (2026-12-22)

Choose the currency you count in: US dollars, Chinese yuan, Japanese yen, euros or British pounds.

- **Base currency on every page.** One choice, shared like the choice of assets. Every asset converts
  into every base currency: all 69 shared assets were checked on 25 years of real prices in all five.
- **Exchange rates.** The Federal Reserve's daily rates since 1986 (the euro since 1999) ship with the
  package, continued by Yahoo for the newest days. Before, conversions read Yahoo's pair for each
  currency, whose history is shorter and has bad ticks of up to 15%. All conversions now go through the
  US dollar and agree with each other. `scripts/update_currency_data.py` rebuilds the files.
- **Exchange rates page**, `efrontier fx {USD,CNY,JPY,EUR,GBP}` and `GET /fx/{base}`: the history of all
  20 conversions, with CSV downloads.
- **Local cash rates.** Through time and the methods use the base currency's own short-term rate, not
  the US Treasury bill, whatever the currency. Changing the currency also sets the fixed risk-free rate.
- **20 local assets**, a share index fund, three shares and a government bond fund each in London,
  Tokyo, the euro area and mainland China.
- **Fixed: years on mixed calendars.** The methods counted 252 days a year. With assets from exchanges
  that close on different days there are fewer, which overstated growth a year. Years now follow the
  calendar and cash earns interest over weekends and holidays. Results on US assets move only slightly.

## v0.11 (2026-12-19)

The jump-model regimes follow the published method more closely. On real prices the v0.10 defaults
switched regime several times a year, where the paper reports fewer than one switch a year at its
usual penalties.

- **Features.** The paper's three, from each asset's daily return over cash: the downside deviation
  (half-life 10 days) and the Sortino ratio (half-lives 20 and 60 days), in place of v0.10's nine.
- **Penalty.** Chosen by default at each refit from 5, 15, 35, 70 and 150 by the Sharpe ratio of the
  in/out rule over the last four training years (the later half of a shorter window), one day's
  delay included, as the paper's time-series cross-validation chooses it. The five tries count in
  the DSR. When no value can be validated the fixed penalty (50) is kept, not the smallest.
- **DSR shown with a decimal** when it rounds to the confidence line without passing (94.9%, not 95%).

## v0.10 (2026-12-19)

Six methods beside the frontier, the first six of a ranked review of published evidence on which
methods raise returns, each a backtest after trading costs against a benchmark of its own.

- **Jump-model regimes** (Nystrup et al. 2020; Shu, Yu and Mulvey 2024). Each asset's bull and bear
  regimes from a two-state statistical jump model on nine downside-risk features, refitted yearly and
  labelled walk-forward (each day from the days up to it), optionally choosing the jump penalty at
  each refit; an overlay holds an asset's base weight while it is bullish and cash otherwise, a day
  after the signal.
- **Tax-loss harvesting** (Chaudhuri, Burnham and Lo 2020). Tax lots from an initial sum and monthly
  contributions; a lot is harvested when its credit pays for selling it and buying it back, with
  short- and long-term rates and the wash-sale rule; tax alpha after the final sale and before it.
- **Trading costs** (Ledoit and Wolf 2025). Monthly mean-variance or minimum-variance re-optimisation
  from the drifted weights with a cost term, against the same rebalancing without it, over a sweep of
  cost multipliers; the Costs page also prices the turnover of your Through time path.
- **Decision-focused forecasts** (Butler and Kwon 2023). Return forecasts fitted by the realised
  cost of the mean-variance decisions they drive, in closed form, against least squares, both fed to
  the same constrained optimiser; trailing mean and equal weight as plain benchmarks.
- **Diversity weighting** (Fernholz 2002; Vervuurt and Karatzas 2015). μ^p portfolios for several p
  against a benchmark left to drift (your market capitalisations, or the base mix), with their log
  return split into drift and generating function.
- **Signature portfolios** (Cuchiero and Möller 2025). Tilts linear in the level-2 signature of each
  asset's recent path (move, time area, convexity, lead-lag area), against the move alone.
- **Measured alike.** Daily prices, cash at the day's 3-month T-bill rate (or a fixed rate), costs on
  every trade (10 bp one way by default), the growth difference over the benchmark, and the deflated
  Sharpe ratio and information ratio of the daily gain, deflated for the variants each method tries.
- **Everywhere.** Six pages under a new **Methods** menu, each with its settings, charts, reading
  notes, evidence links and downloads; **Methods at a glance** under the frontier's results runs all
  six on the same assets with the run's maximum-DSR mix as the base and shows one card each, linked
  to its page, which then shows that result without computing again. On the command line,
  `efrontier methods {regimes,taxloss,costs,dfl,diversity,signatures,all}` with `--weights`, `--set`,
  `--cost-bp` and `--rf` (JSON and CSV, with the version in their names); in the REST API,
  `GET /methods` and `POST /methods/{name}`. Settings are checked by type and range.
- **Docs.** *Six methods beside the frontier* in the method notes: every formula, the shared rules
  and how to read the results.

## v0.9 (2026-12-16)

The maximum-DSR portfolio through time, shown as one interactive atlas.

- **Rolling windows.** The same maximum-DSR search in windows of 6 months, 1 year or longer, with
  the step you choose, back as far as you choose: by default 24 two-year windows a year apart,
  from 2001-2003 to 2024-2026. Windows under 2 years are labelled with months ("Jun 2026-Dec
  2026"), and the page warns when a window would hold fewer returns than an estimate needs.
  Each window uses its own prices, its own no-skill benchmark and, by default, its own average
  3-month T-bill rate (FRED `DTB3`); assets join the windows their prices cover. In the web app
  (**Through time**, under Analyse), on the command line (`efrontier rolling`) and in the REST API
  (`POST /rolling`).
- **The DSR allocation atlas.** One figure with linked panels on a shared time axis:
  - a river of each window's weights, with ribbons that follow every asset from one window to the
    next, and hatched columns where a window could not be computed;
  - a curve of each asset's weight across the windows, from a common zero, with a gap where the
    asset had no prices;
  - a lollipop of each window's DSR against the confidence line, filled when it passes and in the
    colour of the window's largest holding;
  - what was bought and sold between windows, with the average change;
  - the risk-free rate, and which assets had prices in each window.

  Beside them, the mix's path through the weight triangle for three assets (thicker and darker
  towards recent windows, larger for a higher DSR), or through risk and return otherwise, and each
  asset's weight in every window with its middle half and average. Play walks a highlight through
  the windows across all panels; the slider and the page's window picker choose one.
- **Details and downloads.** Any window's weights, DSR, realised Sharpe ratio against luck alone,
  return, volatility and risk-free rate; every window as a table; a self-contained HTML page (light
  and dark), CSV and JSON. The CLI writes the same three files, with the version in their names.
- **Faster DSR.** The no-skill simulation reuses one matrix of fallback portfolio returns instead
  of recomputing it, with higher moments it did not need, on every resample: the same SR₀ to
  twelve decimals, about three times faster (0.25 s instead of 0.7 s for a two-year daily window of
  three assets).
- **Docs.** *Through time* in the method notes: which assets take part, the risk-free rate, SR₀ per
  window, and how to read overlapping windows and many looks.

## v0.8 (2026-12-16)

A realistic USD6, a real asset close to it, and assets grouped by category.

- **`USD6MTM`, USD6 marked to market.** A new synthetic form, `note:<rate>%:<years>y:<date>`,
  holds a fixed rate as a ladder of notes: each note is bought at par, accrues the rate to
  maturity and is valued daily at the rate plus the change in the Treasury yield of its maturity
  (FRED `DGS1` to `DGS10`) since purchase. `USD6MTM` is `note:6%:2y:2000-08-30`: back on the 6%
  path at every maturity, about 0.9% volatility a year since 2000 and a worst fall of 1.4%. It has
  rate risk but no default risk.
- **`JAAA`, a real asset close to USD6.** The Janus Henderson AAA CLO ETF (Yahoo, since October
  2020): floating-rate AAA loan securitisations with little rate risk, yielding about one point
  above T-bills in late 2026.
- **Categories.** Every asset has a category, what it is exposed to (equities, bonds and cash,
  real estate, commodities, crypto, currencies, other), and a type (stock, ETF, futures, FRED
  series, synthetic, your data...). Built-in and shared assets name theirs; your own take it from
  the asset class unless you choose one.
  - **Frontier page:** a *Categories* filter above the asset picker (assets already chosen stay
    chosen), the picker in category order, and an *Assets by category* table.
  - **Elsewhere in the app:** category and type in the results' asset table and on *Your assets*,
    and a category choice on both *Add assets* forms.
  - **Command line and services:** `efrontier assets list` prints the assets grouped by category,
    and `--category` works on `assets import` and `assets add-manual`. The REST API
    (`/assets/manual`), the JSON report (category and type of each asset) and catalogue
    suggestions (an optional *Category* field) all carry it. The LLM resolver proposes a
    category with each asset.
- **Fixes.** Adding your own data with an unknown asset class or category is refused before
  anything is saved, rather than failing after the data was stored.
- **Project.** Tests for the note model (exact on the 6% path when yields do not move, the loss
  when they rise, the recovery at maturity, the cache), categories and types, the picker filter,
  the CLI list, the API and the report; every shared asset must name its category.

## v0.7 (2026-12-15)

FRED series on cloud servers. On the public app, a run with `BRENT` waited two minutes and then
failed: FRED's keyless download accepted the Streamlit server's request and never answered it, and
each of four tries ran into the 30-second limit.

- **Official FRED API.** With a free FRED API key in `FRED_API_KEY`, FRED series come from
  `api.stlouisfed.org`, which answers within a second. The key is sent only to FRED; it is
  never shown in an error, stored in the price cache or written to a log (a filter masks it in
  urllib3's log lines, which hold the request address).
- **Fast failure without a key.** The keyless download is tried once and given up after 20
  seconds, with an error that names `FRED_API_KEY`, instead of four tries of 30 seconds.
- **Web app.** Root-level secrets for the data sources (`FRED_API_KEY`, `COINGECKO_API_KEY`,
  `COINGECKO_PLAN`) reach the sources even where Streamlit does not copy them into the
  environment. *Add assets → Market symbol* says when FRED is read without a key.
- **Catalogue workflow.** The steps that fetch prices get the repository secret `FRED_API_KEY`, when
  there is one, because FRED's keyless download does not answer GitHub's runners either.
- **Project.** Tests for the key path, the key never reaching an error or a log line, a silent
  server costing one timeout, and the web app's secrets; a live check that FRED's API answers;
  183 offline tests.

## v0.6 (2026-12-15)

Gold and silver, Brent, real estate and Treasuries in the shared list, two new kinds of source, and
products with a fixed yearly growth.

- **New in the shared catalogue** (every visitor sees them, each checked for recent prices):
  - gold and silver spot, per troy ounce: `XAU` and `XAG`, the COMEX front-month contracts on
    Yahoo Finance (GC=F, SI=F), daily since August 2000;
  - Brent crude, Europe spot price FOB: `BRENT`, from the US Energy Information Administration
    through FRED, daily since 1987;
  - real estate: `IYR` (US, since 2000), `RWO` (global REITs, 2008), `VNQI` (ex-US REITs, 2010) and
    `CASESHILLER`, the S&P CoreLogic Case-Shiller US National Home Price Index (FRED, monthly since
    1987), next to the built-in VNQ;
  - Treasuries: `BIL` (1-3 month T-bills, 2007), `SHY` (1-3 years, 2002) and `EDV` (20-30 year
    zero-coupon, 2008), next to the built-in IEF and TLT;
  - three synthetic assets from 30 August 2000: `GOLD12` and `GOLD9`, gold funds paying 12% and 9%
    a year in gold (one unit is one ounce on the base date, worth 1.12 ** (n / 365.25) times the
    gold price n days later), and `USD6`, a US dollar unit compounding 6% a year.
- **FRED source** (`fred:<series id>`): the St. Louis Fed's public CSV download, no key; also on
  *Add assets → Market symbol*. FRED gives no currency, so the entry states it.
- **Synthetic source** (`synthetic:compound:<rate>%:<base date>[:<provider>:<symbol>]`): a fixed
  yearly growth over calendar days, on its own or on top of a Yahoo, CoinGecko, Binance or FRED
  price, computed exactly from the underlying's cached prices.
- **Riskless assets**: an asset whose returns do not vary (the 6% unit measured weekly) gets exactly
  zero variance, Ledoit-Wolf shrinkage leaves it out, the frontier comes from the quadratic
  programme (the closed form needs an invertible covariance), and inverse volatility, risk parity
  and maximum diversification are skipped with a note naming it. Before, Ledoit-Wolf stopped the
  run, and with short selling the frontier collapsed to one point.
- **Monthly statistics and smoothed series**: a monthly or quarterly series ending weeks before the
  others is reported as published with a lag, not as delisted; returns with a lag-1
  autocorrelation above 0.5 (averaged or appraised values, such as the Case-Shiller index) get a
  warning that their risk is understated. The catalogue accepts a monthly series whose last value
  is up to 135 days old.
- **Project.** `src/efrontier/data/fred.py`, `src/efrontier/data/synthetic.py`,
  `tests/test_sources.py`; live tests for FRED and the new catalogue entries; 176 offline tests.

## v0.5 (2026-12-15)

Portfolios for the worst case: Wasserstein distributionally robust optimisation (minimax).

- **Wasserstein DRO portfolio.** Every run with price history finds the portfolio with the best
  worst case of mean loss plus CVaR over every return distribution within a Wasserstein distance
  of the history (Mohajerin Esfahani and Kuhn, 2018). With Euclidean distance and returns allowed
  anywhere, the paper's Corollary 5.1 turns the inner maximum into the historical objective plus
  r(1 + ρ/(1 − β))‖w‖₂, so one convex problem solves it under all your limits. It is marked with a
  filled cross in the equal-weight colour (the weights move towards equal weight as the radius
  grows) and a dotted line in the history charts.
- **Radius by blocked 5-fold cross-validation**, as in the paper: each block of consecutive
  returns is held out in turn, the portfolio is fitted on the rest at every radius of a grid and
  scored on the held-out block, and the radius is the mean of the blocks' best radii. The grid and
  the reported radius are in median asset volatilities per period, so one scale fits daily, weekly
  and monthly data. Fewer folds with short histories (with a note); below 40 returns, set the
  radius yourself. Your own radius, in those units or in returns per period, the CVaR level, its
  weight and the number of folds are settings: `analysis.dro`, *More settings*, `--dro-*` flags.
- **Robust mean-variance frontier** (Blanchet, Chen and Zhou, 2022): the worst-case volatility
  √(w'Σw) + r‖w‖₂ minimised for each worst-case return μ'w − r‖w‖₂, over the type-2 ball of the
  same radius, plotted in worst-case terms beside the efficient frontier together with where the
  same portfolios sit under the run's estimates.
- **Worst cases for every key portfolio**: worst-case return and volatility a year, CVaR and
  worst-case CVaR a period, and the worst-case cost, in the tables, hovers and portfolio cards.
  The Wasserstein DRO portfolio has the lowest worst-case cost within your limits, which the tests
  check against thousands of random feasible portfolios.
- **Charts and outputs.** A *Wasserstein DRO* tab with the robust frontier, the minimax weights
  against the radius and the cross-validation curves; `dro_*.png`, `robust_frontier_*.png`,
  `dro_path_*.csv` and `robust_frontier_*.csv`; `wasserstein_dro` and per-portfolio `worst_case`
  in the JSON report; `chart=dro` and `chart=robust_frontier` in the REST API.
- **Command line.** Out-of-range `--dsr-*` and `--dro-*` values now end with a plain error message
  instead of a traceback.
- **Project.** `src/efrontier/dro.py`, `tests/test_dro.py` (the closed forms against explicit
  worst-case distributions, the minimax property, the cross-validation, the robust frontier's
  bound); 164 offline tests.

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
