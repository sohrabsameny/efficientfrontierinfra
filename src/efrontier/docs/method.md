# How the frontier is computed

efrontier v0.2. What each number and chart means, and where the estimates can mislead.

## From prices to inputs

1. **Prices.** Each asset's prices come from its source (Yahoo Finance, CoinGecko, Binance, a CSV
   file or your own imported data) and are converted into the base currency with daily exchange
   rates when the quote currency differs.
2. **Window.** The history runs from the start date (or the number of years you chose) to the end
   date. Estimates use only the dates on which every chosen asset has a price.
3. **Returns.** Prices are sampled at the end of each period (day, week, month or quarter) and
   turned into simple returns, r = P(t) / P(t-1) - 1. When an asset only has monthly data, every
   asset is measured monthly.
4. **Annualisation.** Means and covariances are multiplied by the number of periods per year:
   52.18 for weekly, 12 for monthly, 4 for quarterly, and for daily data the number of trading
   days actually observed (about 252 for exchange-traded assets, about 365 for crypto).
5. **Expected returns.** The historical mean, or an exponentially weighted mean (EWMA) that gives
   recent returns more weight. Default half-lives: 126 days, 26 weeks, 12 months, 8 quarters. Your
   own expected returns (*More settings → Per asset*) replace the estimate for that asset.
6. **Covariance.** The sample covariance, Ledoit-Wolf shrinkage towards a constant-correlation
   matrix (the intensity is estimated from the data and reported in the JSON report), or an EWMA
   covariance. Shrinkage gives steadier, less extreme weights. When the assets are close to
   uncorrelated, the estimated intensity can reach 1, and then risk parity and maximum
   diversification coincide with inverse volatility; the charts label such portfolios together.

## The frontier

For a range of target returns from the global minimum-variance (GMV) portfolio up to the highest
achievable return, the tool finds the weights with the lowest variance:

minimise w'Σw subject to μ'w ≥ target, sum of weights = 1, and your limits.

* **Limits.** Long-only by default (no short selling), plus any per-asset minimum and maximum
  weights and group limits (for example crypto at most 10%).
* **Solvers.** With short selling allowed and no limits, the closed-form solution of Merton (1972)
  is used. Otherwise each point is a convex quadratic programme solved with cvxpy and the Clarabel
  solver.
* **Efficient and inefficient branches.** Points above the GMV are efficient; the lower branch
  (dotted) has the same risk for less return.
* **Maximum Sharpe (tangency).** The portfolio with the highest (μ'w - rf) / σ under your limits.
  The capital market line runs from the risk-free rate through it: mixing it with cash.
* **Highest return.** The portfolio with the highest expected return your limits allow.
* **Unconstrained comparison.** Optionally, the frontier with short selling allowed and no limits,
  to show what the limits cost.
* **Random portfolios.** Up to several thousand random long-only weightings that meet your limits,
  sampled from Dirichlet distributions and shown for context only. Every one lies inside the region
  that the frontier bounds.

## Reference and your own portfolios

* **Equal weight**: 1/N in each asset.
* **Inverse volatility**: weights proportional to 1/σ.
* **Risk parity** (equal risk contribution): every asset contributes the same share of variance
  (Griveau-Billion, Richard and Roncalli, 2013).
* **Maximum diversification**: the highest ratio of weighted asset volatility to portfolio
  volatility, under your limits (Choueifaty and Coignard, 2008).
* **Your portfolios**: weights you type in, rescaled to 100%.

The first three ignore your limits; a breach is flagged in the tables, never hidden.

On the **Explore** tab you can also pick a portfolio on the frontier by target return, target
volatility or risk aversion (the weights that maximise μ'w - λ/2 · w'Σw), or test any weights of
your own.

## Measures in the tables

* **Expected return, volatility, Sharpe ratio**: annualised, from the inputs above.
* **Risk contribution**: w_i (Σw)_i / (w'Σw), the share of the portfolio's variance from each
  asset. The shares sum to 100%; a negative share means the asset offsets the rest.
* **Diversification ratio**: sum of |w_i| σ_i divided by the portfolio's volatility; 1 for a
  single asset, higher means more diversification.
* **Effective N**: 1 / sum of squared weights, the number of equally weighted assets with the same
  concentration.
* **VaR and ES 95%, one year**: under a normal model, VaR = 1.645σ - μ is the loss exceeded with
  5% probability and ES = 2.063σ - μ is the average loss beyond it, both shown as positive losses.
  A negative value means a gain even in that bad case.
* **In-sample history** (with price history only): growth of 1, maximum drawdown, realised
  compound annual growth (CAGR), Sortino ratio (excess return over downside deviation below the
  risk-free rate), Calmar ratio (CAGR over the maximum drawdown) and historical VaR and ES per
  period, with fixed weights rebalanced every period.

## Where the estimates mislead

* **Expected returns are the weak point.** A few years of history say little about future
  returns, and the optimiser leans hard on whichever asset looks best. Shrinkage, limits, your own
  return views and a look at how the weights change along the frontier all help.
* **In-sample results flatter.** The history charts use weights chosen with the same data, so the
  optimised portfolios look better there than they would have in real time.
* **Normal tails are thin.** The parametric VaR and ES assume normal returns; crypto and stressed
  markets have fatter tails (see skewness and kurtosis on the Assets tab).
* **Data quality.** Market data can have gaps, splits or errors; the data notes report gaps,
  stale histories and conversions. Check new assets on the Your assets page.
* **Not advice.** The tool is for analysis and education. It does not account for costs, taxes,
  liquidity or your circumstances.
