# Adding assets, including your own data

This guide covers every way to bring an asset into a frontier, with exact rules for files of your own.

## Which way to use

| You have | Use | Where |
|---|---|---|
| A common ETF, index or coin (SPY, AGG, GLD, BTC ...), gold or silver, Brent oil, real estate, Treasuries | the built-in list and the shared catalogue | already there; see *Your assets → Built-in and shared assets* |
| A symbol that Yahoo Finance, CoinGecko or Binance knows, or a FRED series | **Market symbol** | web app: *Add assets → Market symbol*; command line: `efrontier assets add-manual`; config: `yahoo:VWRL.L`, `fred:DCOILBRENTEU` |
| A product with a fixed yearly growth, on its own, on top of another asset, or held as notes | **Synthetic asset** | config or command line: `synthetic:compound:12%:2000-08-30:yahoo:GC=F`, `synthetic:note:6%:2y:2000-08-30` |
| Your own prices or returns: a fund NAV, a private asset, a portfolio you track, an index you compute | **Your own data** | web app: *Add assets → Your own data*; command line: `efrontier assets import`; REST: `POST /assets/manual`; Python: `Workspace.add_manual_asset` |
| A name but no symbol | **Find with an LLM** (your Anthropic or OpenRouter key) | web app: *Add assets → Find with an LLM*; command line: `efrontier assets add "Emaar Properties"` |
| No history at all: assumed returns, volatilities and correlations | **Direct inputs** | web app: *Direct inputs*; config: `moments:` |

## Your own data: the file

The smallest valid file:

```
date,close
2024-01-31,101.20
2024-02-29,103.75
2024-03-31,102.10
```

Templates with twelve illustrative rows are on the *Add assets* page and from
`efrontier assets template --values prices` (or `returns_pct`, `returns`).

### Rules

1. **Two columns are enough: a date and a value.** Extra columns are fine. If more than one column
   holds numbers, choose the value column (web app: *Columns and sheet*; command line:
   `--value-column`).
2. **Column names.** The date column is found by its name (`date`, `datetime`, `time`,
   `timestamp`, `period`, `month`, `day`, `as_of`) or by its content. The value column is found by
   its name (for prices: `adj close`, `close`, `price`, `nav`, `value`, `level`, `index`; for
   returns: `return`, `returns`, `return_pct`, `ret`, `r`, `performance`, `perf`, `value`), or it
   is the only numeric column. The usual names in Arabic, Chinese and Persian are known too, such as
   `التاريخ`, `日期` or `قیمت`. Names are not case sensitive.
3. **No header row?** Also fine: the first column is read as dates and the second as values.
4. **Dates.** ISO dates (`2024-01-31`) are safest. Also read: `20240131`, `31/01/2024`,
   `01/31/2024`, `31.01.2024`, `Jan 31 2024` and Excel date cells. When dates such as `03/04/2024`
   could be either order, the order that puts the rows in sequence wins and the preview says so;
   choose *Day first* or *Month first* (command line: `--day-first`, `--month-first`) when you
   know. Rows may run oldest first or newest first.
5. **Numbers.** A decimal point or a decimal comma (`1.5` or `1,5`), thousands separators
   (`1,234.5` or `1.234,5`), signs such as `%`, `$`, `€`, `£`, `¥`, `₹`, `AED`, `USD`, `EUR`, `GBP`
   (removed), brackets for negatives (`(2.5)` is -2.5) and the typographic minus all work, and so do
   Persian and Arabic digits.
6. **What the values are.** Say it explicitly, because the numbers alone cannot tell:
   * *Prices or index levels*: prices, NAVs or index values, all positive. Use total-return or
     dividend-adjusted values when you have them, otherwise income is missing from the returns.
   * *Returns in %*: the return of each period, `1.25` means +1.25%.
   * *Returns as decimals*: `0.0125` means +1.25%.

   Returns are compounded into an index that starts at 100 one period before the first return, so
   no return is lost. A return of -100% or worse is refused.
7. **Frequency.** Daily, weekly, monthly or quarterly, detected from the typical gap between
   dates. Annual data is not enough for a covariance estimate. When assets differ, a run measures
   returns at the coarsest frequency among them and says so in a warning. With monthly data of
   your own, set *Return frequency* to *Monthly* or *Auto*.
8. **Length.** Importing needs three rows. A run needs at least 30 returns on the dates all
   assets share (and more returns than assets): 30 months of monthly data, for example. Change
   `estimation.min_observations` in a config file to relax this, at the cost of noisier estimates.
9. **Overlap.** Estimates use the period in which every chosen asset has data, so one short
   history shortens the window for all. A run warns when a history ends more than 30 days before
   the others.
10. **Currency.** Give the ISO code (`USD`, `EUR`, `AED` ...). A run converts the series into the
    base currency with the exchange rate of each day (Federal Reserve rates, then Yahoo Finance),
    and stops with a message when that rate covers less than 80% of your dates. Leave the currency
    empty when the values are already in the base currency or should be used as they are.
11. **Comments and size.** Lines starting with `#` are skipped. Up to 200,000 rows; uploads in the
    web app up to 20 MB.
12. **Excel.** `.xlsx` workbooks: the first sheet unless you name one; the same column rules.
13. **Untidy rows.** Duplicate dates keep the last value (with a warning). Rows with an unreadable
    date or value are skipped with a warning, unless they are more than 20% of the file: then the
    import stops, because the column choice or the date format is probably wrong.

### Step by step in the web app

1. Open **Add assets → Your own data**.
2. Optional: download a template and fill it in.
3. Upload the file, or paste the rows into the box.
4. Choose what the values are: prices, returns in %, or returns as decimals.
5. Check the preview: the number of values, the dates, the frequency found, the total return and
   the chart. Fix the date order or the columns if something looks wrong.
6. Give the asset a **key** (a short code such as `MYFUND`), a name and its currency. Optional:
   its asset class and its **category** (what it is exposed to: equities, bonds and cash, real
   estate...), which places it in the asset picker's groups; left on *From the asset class*, a fund
   goes under Other.
7. Press **Add to your assets**. The asset is now selected on the **Frontier** page.
8. On the Frontier page, set the return frequency to *Monthly* or *Auto* if your data is monthly,
   then press **Compute frontier**.
9. On the public app nothing is stored: open **Your assets** and export a bundle (one JSON file)
   to keep your assets. Import it next time on the same page.

### On the command line

```bash
efrontier assets template --values prices > my_fund.csv      # a template to fill in
efrontier assets import MYFUND my_fund.csv --name "My fund" --currency EUR
efrontier assets import PE_FUND pe_quarterly.csv --values returns_pct --day-first --class fund --category equities
efrontier frontier SPY AGG MYFUND --frequency monthly --rf 0.04
efrontier assets list --user-only                             # grouped by category
efrontier assets export --out my_assets.json                  # assets and imported data
efrontier assets import-bundle my_assets.json
efrontier assets remove MYFUND
```

`efrontier assets import --help` lists every option (`--date-column`, `--value-column`,
`--sheet`, `--alias`, `--overwrite` ...).

### In a configuration file

After an import, the key works like any other asset:

```yaml
assets: [SPY, AGG, GLD, MYFUND]
estimation:
  frequency: auto
```

A local CSV file of prices can also be named directly (on your own machine only; the public app
does not read files on the server):

```yaml
assets:
  - SPY
  - {key: MYFUND, provider: csv, symbol: data/my_fund.csv, currency: EUR, name: My fund}
```

The `csv:` source reads prices only, with ISO dates; for returns, decimal commas or Excel, import
the file instead.

### From Python

```python
from pathlib import Path
from efrontier.config import parse_config
from efrontier.pipeline import Workspace, run

ws = Workspace()  # registry and data in EFRONTIER_HOME (default ./.efrontier)
spec, parsed = ws.add_manual_asset("MYFUND", Path("my_fund.csv"), name="My fund", currency="EUR")
print(parsed.summary_text())
result = run(parse_config({"assets": ["SPY", "AGG", "MYFUND"], "estimation": {"frequency": "auto"}}),
             workspace=ws, write_outputs=False)
```

### Through the REST API

```bash
curl -X POST http://127.0.0.1:8000/assets/manual -H 'content-type: application/json' \
  -d '{"key": "MYFUND", "name": "My fund", "currency": "EUR", "values": "prices",
       "csv": "date,close\n2024-01-31,101.2\n2024-02-29,103.75\n2024-03-31,102.1"}'
```

Send an Excel file as `file_base64` with its `filename`. `GET /templates/prices` returns a
template; `GET /bundle` and `POST /bundle` export and import bundles.

## A market symbol

Pick the source and type the symbol: Yahoo Finance (`AAPL`, `VWRL.L`, `^GSPC`, `EURUSD=X`,
`GC=F`), CoinGecko (the coin id from its page address, such as `bitcoin` or `arbitrum`), Binance
(a pair such as `BTCUSDT`) or FRED, the database of the Federal Reserve Bank of St. Louis (the
series id at the end of the series page address, such as `DCOILBRENTEU` for the Brent spot price
or `CSUSHPINSA` for US home prices). *Check and add* fetches the prices first, so a wrong symbol
fails before it reaches your list. In a config, `yahoo:VWRL.L` or `fred:DCOILBRENTEU` works
without adding anything.

FRED holds many kinds of series. Use price or index levels only: a rate or a percentage (a yield,
an inflation rate) is not a price, and its "returns" would mean nothing. FRED reports no currency,
so give one (USD for most series). Monthly series arrive weeks after the month they describe;
mixed with daily assets, every asset is then measured monthly.

With a free FRED API key in `FRED_API_KEY` (see fred.stlouisfed.org/docs/api/api_key.html),
series come from the official FRED API. Without one, they come from FRED's public download, which
often does not answer cloud servers such as Streamlit Community Cloud: the fetch then stops after
about 20 seconds with a message that says so. On the public app the key is the server's, set by
its maintainer; a visitor has nothing to enter.

## A synthetic asset

A product that promises a fixed yearly growth is a formula rather than a market price, so efrontier
computes it exactly:

* `synthetic:compound:6%:2000-08-30`: 1 US dollar on 30 August 2000, worth 1.06 ** (n / 365.25)
  dollars n calendar days later, quoted on business days;
* `synthetic:compound:12%:2000-08-30:yahoo:GC=F`: one unit of another asset on the base date,
  growing 12% a year in that asset: price on day n = 1.12 ** (n / 365.25) x the asset's price that
  day (here the gold price in US dollars per troy ounce, so one unit is one ounce on the base date).

The rate can be from -50% to 100% a year, the base date is any past date, and the underlying is a
Yahoo Finance, CoinGecko, Binance or FRED symbol (synthetic assets do not nest). Only the level of
the price depends on the base date; returns do not.

A unit with no underlying carries no risk. With weekly or monthly returns it does not vary at all:
the frontier starts from it, the maximum Sharpe ratio has no limit while it earns more than the
risk-free rate, and the reference portfolios that divide by risk (inverse volatility, risk parity,
maximum diversification) are skipped, each with a note. With daily returns it shows a small
volatility (about 0.2% a year) only because a Monday's return covers three calendar days.

A real product that pays a fixed rate is a note, and a note's value moves with interest rates.
`synthetic:note:6%:2y:2000-08-30` gives the 6% that risk: 1 US dollar on 30 August 2000 buys a
2-year note paying 6% a year to maturity; at maturity the money buys the next one. Between
maturities each note is valued at 6% plus the change in the 2-year Treasury yield (FRED `DGS2`)
since it was bought, so it falls when yields rise and gains when they fall, less and less as
maturity nears, and it is back on the 6% path at every maturity. Maturities of 1, 2, 3, 5, 7 and
10 years use the Treasury yield of the same maturity; longer notes carry more rate risk. On real
yields since 2000, the 2-year note had about 0.9% volatility a year and a worst fall of 1.4%; the
5-year note about 2.5% and 4.3%. The model leaves out default and liquidity risk: the shared list
has `JAAA`, a real fund of AAA-rated loan securitisations, for that comparison.

## Find with an LLM

Describe the asset ("the Arbitrum token", "an MSCI World ETF in euros"). The model searches the
data sources, fetches prices to confirm the symbol and proposes an entry with its confidence and
alternatives; nothing is added until you accept. On the public app you paste your own key: it is
used only for requests from your session, kept in that session's memory and never saved or
logged, and the usage is billed to your account. On your own machine the key can also come from
`ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY` or `EFRONTIER_LLM_API_KEY`.

## Share an asset with everyone

Assets you add are yours alone: on the public app they last for your browser session, and on your
own machine they stay in your registry. To make a market symbol available to every visitor,
select it on **Your assets** and choose *Suggest for the shared catalogue*. That opens a GitHub
issue with the details filled in (a free GitHub account is needed). A check comments within a few
minutes, confirming that the symbol returns recent prices; the maintainer then decides. An
approved asset appears for everyone with the next deployment, listed under *Built-in and shared
assets*.

Only public data can be suggested (Yahoo Finance, Binance, CoinGecko, FRED, and synthetic assets
built on them), never your own data, and only the symbol and its description are shared. Names
and notes must be plain text without links. Give the category (equities, bonds, real_estate,
commodities, crypto, currencies or other) for an ETF or a fund: left empty, the asset class
decides, and an ETF lands under Other. A suggestion needs at least 30 prices, the last one
less than 30 days old (135 days for a monthly series, which is published later).

## Direct inputs

When there is no usable history (capital-market assumptions, a private asset, a what-if), type
annualised expected returns, volatilities and correlations on the **Direct inputs** page, or use a
`moments:` block in a config file (see `configs/example_moments.yaml`). The correlation matrix
must be a valid one: symmetric, ones on the diagonal and no impossible combinations (the tool
refuses a matrix that is not positive semi-definite).

## Your own expected returns for any asset

Historical average returns are noisy estimates. On the Frontier page, *More settings → Per asset*
takes your own expected return for any asset (in a config: `estimation.expected_returns`); the
covariance still comes from the price history.

## When something goes wrong

| Message | What to do |
|---|---|
| no date column found | Name the column `date`, or choose it under *Columns and sheet* |
| several numeric columns found | Choose the value column |
| prices must be positive | The values are probably returns: choose *Returns in %* or *Returns as decimals* |
| typical returns are above 20% per period | Percent numbers were read as decimals: choose *Returns in %* |
| N of M rows have an unreadable date or value | Check the column choice and the date order |
| dates are ambiguous and were read as month/day/year | Choose *Day first* if that is wrong |
| has only annual data | At least quarterly data is needed |
| returns are measured monthly for every asset (warning) | Expected when your data is monthly |
| only N returns are available on common dates | Use a longer history, a finer frequency, or drop the shortest series |
| the ... exchange rate ... covers only N% of the price dates | Check the currency code, or leave it empty if the values are already in the base currency |
| 'KEY' is a built-in asset / already used | Choose another key, or tick *Replace* for one of your own |
