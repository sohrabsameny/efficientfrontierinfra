# Example files for your own data

All three files are **synthetic**: random numbers made to show the formats, not real funds or
prices. Use them to try the import before you bring your own data.

| File | What it shows | Import it with |
|---|---|---|
| `synthetic_fund_nav_monthly.csv` | monthly NAV, ISO dates, comma separated | `efrontier assets import MYFUND examples/own_data/synthetic_fund_nav_monthly.csv` |
| `synthetic_private_fund_quarterly_returns_pct.csv` | quarterly returns in percent | `efrontier assets import PRIVFUND examples/own_data/synthetic_private_fund_quarterly_returns_pct.csv --values returns_pct` |
| `synthetic_european_format.csv` | semicolons, day.month.year dates, decimal commas, newest row first, German column names | `efrontier assets import EUFUND examples/own_data/synthetic_european_format.csv --value-column Kurs --currency EUR` |

In the web app, upload any of them on *Add assets → Your own data*. The full rules are in
[`src/efrontier/docs/adding_assets.md`](../../src/efrontier/docs/adding_assets.md) and on the
app's Guide page. `configs/example_own_data.yaml` uses the first file directly.
