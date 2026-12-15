# How the frontier is computed

efrontier v0.4. What each number and chart means, and where the estimates can mislead.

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

## The deflated Sharpe ratio

Pick the best of many portfolios on one data set and the winner looks better than it is: even
without skill, the best of many tries shows a positive Sharpe ratio. The **deflated Sharpe
ratio** (DSR; Bailey and López de Prado, 2014) is the probability that a portfolio's true Sharpe
ratio beats SR₀, the best that the same search would show without skill, allowing for skewness
and fat tails. The
**Max DSR** portfolio, marked with a ring in the maximum-Sharpe colour, is the one with the
highest DSR. It needs price history, so direct inputs have none.

For T returns per period with Sharpe ratio SR (excess over the per-period risk-free rate),
skewness γ₃ and kurtosis γ₄ (3 for a normal distribution), all measured over the estimation window:

* PSR(SR\*) = Φ( (SR − SR\*) √(T − 1) / √(1 − γ₃ SR + (γ₄ − 1)/4 · SR²) ), the probability that
  the true Sharpe ratio exceeds SR\* (Φ is the standard normal distribution function).
* DSR = PSR(SR₀). In the paper, SR₀ = √V · E[max of N independent standard normal variables]
  for N separate trials; here SR₀ is simulated from your own search by default (below).
* **PSR(0)** is the same test against zero, with no deflation.

Choices, all of which you can change (*More settings → Deflated Sharpe ratio*, or `analysis.dsr`):

* **SR₀, by default simulated from your own search.** An optimiser that searches every mix of the
  assets is not a fixed number of separate tries, so SR₀ is measured directly: each asset's mean
  excess return is removed (no skill), the return rows are resampled with replacement 200 times
  (keeping each period's cross-section, skewness and fat tails), and on every resample the same
  maximum-Sharpe search runs under your limits. SR₀ is the average best Sharpe ratio, reported
  with its standard error and as an **implied N**: the number of independent tries whose expected
  best, with V = 1/(T − 1), is the same. This is the quantity the paper's formula approximates
  (the expected best Sharpe ratio without skill), computed for a continuous search rather than for
  N separate ones; a fixed seed makes it repeatable. It rises with the number of assets and falls
  with tighter limits.
* **SR₀ from an N instead.** *N = number of assets*, or *N = effective number of assets* (the
  participation ratio of the eigenvalues λ of the return correlation matrix, (Σλ)² / Σλ², which is
  k² divided by the sum of squared correlations: 1 when all k assets move together, k when they
  are uncorrelated), or your own N to deflate for everything you tried (each set of assets,
  window and estimator counts). Then SR₀ = √V · E[max of N], as in the paper. The effective count
  misses the low-variance directions where an optimiser finds spurious Sharpe ratio, so it
  deflates too little as the universe grows: for 20 stocks and ETFs over 10 years of daily
  returns, the simulated SR₀ was 0.61 a year (implied N 23), against 0.38 from 5.4 effective
  assets and 0.59 from N = 20. Frontier points do not count one by one: neighbouring points are
  near copies, and the paper's average-correlation rule, N = ρ̄ + (1 − ρ̄)M, would grow with the
  number of points plotted.
* **V, the variance of the trials' Sharpe ratios**, used when SR₀ comes from an N. By default
  1/(T − 1) per period: the variance of a Sharpe ratio estimate when the true ratio is zero,
  whatever the skewness and kurtosis. The paper uses the variance of the Sharpe ratios across your
  trials; give that figure (annualised, 0.5 in the paper's example) if you have it.
* **E[max]** is computed exactly, as ∫₀^∞ (1 − Φ(x)ᴺ) dx − ∫₋∞⁰ Φ(x)ᴺ dx. The paper's closed form,
  (1 − γ) Φ⁻¹(1 − 1/N) + γ Φ⁻¹(1 − 1/(N e)) with γ ≈ 0.5772, approximates it for large N: within 1%
  at N = 100, but it turns negative as N approaches 1, where an implied or effective N can be.
* **Search.** By default every portfolio within your limits: SLSQP with the exact gradient of the
  DSR's z-score, started from the frontier's best point, the in-sample maximum-Sharpe portfolio,
  the best random portfolios and equal weights. With historical means the result sits on or next
  to the maximum-Sharpe portfolio. When expected returns come from EWMA or your views, the
  frontier is built from those while the DSR scores realised returns, so the best mix can sit
  inside the frontier; a note then says so. *Frontier points only* restricts the search to the
  curve. With short selling and no position limits the search can run off towards ever larger
  positions; the best frontier point is then shown, with a note.
* **Confidence**: 95% by default. **Years for 95%** is how much data, at the same Sharpe ratio,
  skewness and kurtosis, would lift the DSR to the confidence level. With the default V (and the
  simulated SR₀, which scales the same way), SR₀ itself shrinks as T grows, so
  T = 1 + ((Φ⁻¹(c) √D + E[max]) / SR)² with
  D = 1 − γ₃ SR + (γ₄ − 1)/4 · SR²; with your own V it is the minimum track record length of
  Bailey and López de Prado (2012), T = 1 + D (Φ⁻¹(c) / (SR − SR₀))².

The implementation reproduces the paper's worked example (annualised SR 2.5 over 1,250 daily
returns, skewness −3, kurtosis 10, V = 0.5): with its closed form, DSR = 0.9004 for N = 100 and
0.9505 for N = 46. The **Deflated Sharpe** tab charts the DSR and PSR(0) of every frontier
portfolio against the confidence level and lists them for the key portfolios.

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
* **DSR and PSR(0)** (with price history only): see above, with the realised Sharpe ratio
  (annualised), skewness and kurtosis they rest on. Values are shown rounded down, so 94.96%
  reads 94.9% and never looks like a pass at 95%.

## Where the estimates mislead

* **Expected returns are the weak point.** A few years of history say little about future
  returns, and the optimiser leans hard on whichever asset looks best. Shrinkage, limits, your own
  return views and a look at how the weights change along the frontier all help.
* **In-sample results flatter.** The history charts use weights chosen with the same data, so the
  optimised portfolios look better there than they would have in real time.
* **Normal tails are thin.** The parametric VaR and ES assume normal returns; crypto and stressed
  markets have fatter tails (see skewness and kurtosis on the Assets tab).
* **The DSR deflates only for the tries it knows about.** By default SR₀ covers the search over the
  assets in this run, not the other asset sets, windows and settings you tried first; enter your
  own N to include them. It also treats returns as independent from one period to the next, so
  autocorrelated series (smoothed NAVs, for example) look more reliable than they are.
* **Data quality.** Market data can have gaps, splits or errors; the data notes report gaps,
  stale histories and conversions. Check new assets on the Your assets page.
* **Not advice.** The tool is for analysis and education. It does not account for costs, taxes,
  liquidity or your circumstances.
