# How the frontier is computed

What each number and chart means, and where the estimates can mislead.

## From prices to inputs

1. **Prices.** Each asset's prices come from its source (Yahoo Finance, CoinGecko, Binance, a CSV
   file or your own imported data) and are converted into the base currency (USD, CNY, JPY, EUR or
   GBP) at each day's exchange rate when the quote currency differs; see *Base currency* below.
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

## Through time: the maximum-DSR mix in rolling windows

The **Through time** page (and `efrontier rolling`, `POST /rolling`) repeats the maximum-DSR search
in rolling windows: by default 2 years long, a year apart, the oldest starting 25 years before the
end date, which makes 24 windows from 2001-2003 to 2024-2026. Each window is computed from its own
prices alone, with the same estimators, limits and DSR settings as a single run; its weights are the
best mix in hindsight over that window, not a forecast.

* **Window length.** 6 months, 1 year, 2 years or longer; windows and steps that are whole months
  follow the calendar (a 6-month window ending on 16 December starts on 16 June). Windows shorter
  than 2 years, and steps that are not whole years, are labelled with months ("Jun 2026-Dec 2026").
  A short window holds few returns: about 126 daily returns in 6 months but only 26 weekly ones,
  below the 30 an estimate needs, so use daily returns there. Fewer returns also mean a lower DSR
  for the same Sharpe ratio, and a mix that moves more from one window to the next.
* **Which assets take part.** An asset joins a window when its prices start by the window's start
  (give or take a month, or a twentieth of the window when that is shorter: 9 days for 6 months) and
  run into its second half; otherwise it is *not listed* there and the window is computed without
  it. A window needs two assets. A group limit that names an unlisted asset is left out of that
  window, with a note.
* **Risk-free rate.** Each window's average short-term rate in the base currency, for US dollars the
  3-month Treasury bill (FRED `DTB3`, secondary market), or one fixed rate. Over 25 years the bill rate ran from almost zero (2009-2015, 2020-2021)
  to above 5%, and the maximum-Sharpe and maximum-DSR mixes move with it: in 2011-2013, with SPY,
  VBMFX and gold futures, the maximum-Sharpe mix was all SPY at a 4% rate but 37% SPY and 63% VBMFX
  at that window's actual 0.07%. If FRED cannot be reached, the fixed rate is used everywhere, with
  a warning.
* **SR₀ per window.** The no-skill benchmark is simulated afresh in every window, from that window's
  returns and the assets listed there, so a window with fewer assets or calmer markets has a lower
  bar. With 200 resamples a two-year daily window takes under a second.
* **Change between windows** is half the sum of the absolute weight changes, the share of the
  portfolio traded to move from one window's mix to the next (0 for the same mix, 1 for a complete
  switch).

Reading it with care:

* **Neighbouring windows overlap.** With 2-year windows a year apart, each shares half its returns
  with the next, so neighbouring mixes and DSRs are not independent evidence.
* **Many looks.** The DSR deflates for the search inside a window, not for looking at 24 windows:
  at 95% confidence, about one window in twenty can pass by chance even when nothing has skill.
  A long run of passing windows means more than a scattered few.
* **Hindsight.** Each mix is the best for its own past. How a mix chosen at a window's end would
  have done in the following year is a different question (an out-of-sample backtest), which this
  view does not answer.

## Wasserstein DRO: the best worst case

The history is one sample of returns, and the optimiser trusts it completely. **Distributionally
robust optimisation** (DRO) instead optimises the worst case over every distribution close to the
history. Closeness is the Wasserstein distance: the average distance, in return space, by which the
historical return vectors must move to become another distribution. All distributions within
radius r of the history form the **Wasserstein ball**; the **minimax** portfolio is the one whose
worst case over the ball is best. It needs price history, so direct inputs have none.

**The Wasserstein DRO portfolio** (a filled cross, in the equal-weight colour) minimises the worst
case of mean loss plus ρ times the CVaR (Mohajerin Esfahani and Kuhn, 2018), where the loss is
−R'w and CVaR_β is the mean loss in the worst 1 − β of periods (95% by default, ρ = 1):

min_w max_{P: W₁(P, P̂) ≤ r} E_P[−R'w] + ρ CVaR_β,P(−R'w)

* The loss is piecewise linear in the returns, with slopes 1 and 1 + ρ/(1 − β) along −w (the
  paper's equation 26). With Euclidean distance and returns allowed anywhere, its Corollary 5.1
  gives the inner maximum in closed form: the historical objective plus r(1 + ρ/(1 − β))‖w‖₂. So
  the minimax portfolio solves one convex problem (cvxpy with Clarabel) under all your limits.
* The worst case pushes the returns of the tail periods further against the portfolio. It lowers
  the mean return by r‖w‖₂ and raises the CVaR by r‖w‖₂/(1 − β); both happen in the same
  distribution. The tables report the worst-case return a year, P(μ'w/P − r‖w‖₂) with P periods
  a year, and the worst-case CVaR a period.
* The penalty grows with ‖w‖₂, the concentration of the weights. As r grows the weights move from
  the historical mean-CVaR optimum (r = 0) towards equal weights (the paper's Proposition 7.2;
  Pflug, Pichler and Wozabal, 2012). The **Wasserstein DRO** tab charts the weights against r.
* With short selling and no position limits, each position is capped at twice the frontier's
  largest, as in the DSR search, so that the problem at small r stays bounded; a note appears if
  the result rests on the cap.

**The radius, by blocked 5-fold cross-validation** (the paper's k-fold method; *More settings →
Wasserstein DRO*, or `analysis.dro`). The returns are cut into 5 consecutive blocks. For each
block, the portfolio is fitted on the other four at every radius of a grid and scored on the
held-out block by the same cost, mean loss plus ρ CVaR. Each block's best radius is the one with
the lowest held-out cost, and the radius in use is the mean of the five. The grid is 0 and 1, 2, 3,
5 and 7 times 10⁻³ to 10⁰ of the median asset volatility per period, so daily, weekly and monthly
data share one scale; the radius is reported in those units and in returns a period. Consecutive
blocks keep the time order, which random folds would mix. Each block needs at least 20 returns:
with fewer than 100 returns there are fewer folds (a note says so), and below 40 there is no
cross-validation, so set the radius yourself. The paper's radii shrink roughly as 1/√N with N
returns: with more data, the history itself is trusted more.

**The robust mean-variance frontier** (Blanchet, Chen and Zhou, 2022) applies the same idea to
mean and variance, over the ball of distributions within root-mean-square distance r (a type-2
Wasserstein ball, which lies inside the type-1 ball of the same radius, because W₁ ≤ W₂). Their
Theorem 1 gives the worst case in closed form, for the mean m and covariance S of the centre:

* worst-case volatility √(w'Sw) + r‖w‖₂, worst-case mean m'w − r‖w‖₂;
* the robust frontier minimises the first for each target of the second, under your limits.

Here m and S are the run's estimates per period, so the robust frontier is built around the same
inputs as the efficient frontier and equals it at r = 0. The chart shows its worst-case return and
volatility a year (dashed) and where the same portfolios sit under the run's estimates (dotted);
the gap to the efficient frontier is the price of robustness at this radius.

Every key portfolio gets the same worst-case figures, so you can compare them: the Wasserstein DRO
portfolio has the lowest worst-case cost among all portfolios within your limits, by construction.

## Fourteen methods beside the frontier

The pages under **Methods** (and `efrontier methods`, `POST /methods/{name}`) test fourteen ideas from
recent research on the same assets. Each is a backtest on daily prices that runs after trading costs
against a benchmark of its own; **Run all 14**, under the frontier's results, runs them together
and shows one card each. They stand in the order of an evidence review of what raises returns: the
last eight add little or no return by the published evidence, and are here for better risk
estimates, better odds of a goal, or honesty about the rest. They share these rules:

* **Prices and cash.** Daily prices on the dates all the assets share, over each method's own
  history (10 to 20 years by default, or as much as the assets share). Weight left out of the
  assets sits in cash, which earns the short-term rate of the base currency (for US dollars the
  3-month Treasury bill, FRED `DTB3`) over the calendar days between prices, or one fixed rate.
  Yearly figures count the days the assets actually share: about 252 on one exchange, about 220 when
  Tokyo, Shanghai, London and New York must all be open.
* **Trades.** A decision taken at a day's close trades at that close and earns from the next day.
  Between trades the weights drift with prices. Each trade pays a cost of c|Δw| on every asset's
  weight change (c = 10 basis points one way by default), taken from the portfolio's value. Buying
  the first mix out of cash pays costs but is not counted as turnover.
* **The headline** is the method's growth a year after costs minus its benchmark's.
* **More than luck?** The deflated Sharpe ratio of the daily gain over the benchmark (the method's
  return minus the benchmark's), with SR₀ = √(1/(T − 1)) E[max of N standard normals], where N
  counts the variants tried (the penalty grid, the cost multipliers, the values of p). It passes at
  95%. The **information ratio** is that gain's mean a year over its volatility a year. Both use
  arithmetic daily returns, so when the two volatilities differ they can disagree in sign with the
  growth difference; the verdict follows the growth difference.
* **The base portfolio** of the regime, tax, diversity, signature and reference methods is the frontier run's
  maximum-DSR mix (else the maximum-Sharpe, else the minimum-variance mix; equal weight when these
  sell short), or equal weight. A mix from a frontier fitted on the same history uses hindsight, so
  compare a method with its benchmark rather than reading either absolute number.

**Jump-model regimes** (Nystrup, Lindström and Madsen, 2020; Shu, Yu and Mulvey, 2024). From each
asset's daily return over cash it takes the paper's three features: the exponentially weighted
downside deviation (half-life 10 days) and Sortino ratio (half-lives 20 and 60 days), standardised
on the training years. A two-state jump model labels every day by minimising
Σ_t ‖z_t − θ_{s_t}‖² + λ × (number of switches): Viterbi for the states given the two centres, the
centres given the states, from four starts. The bull state is the one with the higher mean return
over cash. The model is refitted every 12 months on the previous 8 years (at least 3), and between
refits each day is labelled from the days up to it alone: the end of the cheapest path so far. At
each refit λ is the value of 5, 15, 35, 70 or 150 whose in/out rule had the best Sharpe ratio over
the last 4 training years (the later half of a shorter training window), one day's delay included,
fitted on the years before them: the paper chooses it by time-series cross-validation too (over 8
years, with 12-year training windows; the shorter defaults here fit the history that most sets of
assets share). When no λ can be validated, the fixed one is used. Turn **Choose the penalty at each
refit** off to fix λ. The overlay holds each asset's base weight while it is bullish and cash while it is
bearish, a day after the signal, and rebalances monthly; the benchmark holds the base weights,
rebalanced monthly.

**Tax-loss harvesting** (Chaudhuri, Burnham and Lo, 2020; Khang, Paradise and Dickson, 2021). On
month-end prices, an initial sum and monthly contributions buy the base mix as tax lots. Each month
a lot standing below its cost by more than the threshold is sold when its tax credit (the loss
times the short-term rate if held under 365 days, else the long-term rate) pays for selling it and
buying it back. Under the wash-sale rule the proceeds and the credit wait a month in cash, new money
for that asset waits with them, and lots younger than 31 days are kept. Credits are reinvested at
once, which assumes gains elsewhere for them to offset. **Tax alpha** is the difference in
money-weighted after-tax returns a year (internal rates of return of the cash flows), selling
everything at the end and paying tax on the gains in both portfolios; **before the final sale**
leaves that last tax out. Harvesting mostly defers tax, so the second number is larger, and the
benefit comes early and with new money. The effect is fixed by the price path and your rates rather
than a market bet, so it gets no DSR.

**Trading costs** (Ledoit and Wolf, 2025). Each month the portfolio is re-optimised from the
weights it drifted to, w₀:

max_w μ'w − (γ/2) w'Σw − κ Σ_i c_i |w_i − w₀_i|, under your limits,

with μ the trailing mean of the last 252 days (or zero for minimum variance), Σ their Ledoit-Wolf
covariance, risk aversion γ = 5 and cost multiplier κ. The benchmark is κ = 0: the same rebalancing
that ignores costs when choosing but pays them. The sweep runs several multipliers; each counts in
the DSR.

**Decision-focused forecasts** (Butler and Kwon, 2023). Each asset's next-month return is forecast
linearly from an intercept and its mean daily return over the last 252 and 63 days, ŷ_t = X_t θ.
Least squares picks θ to fit the returns; the decision-focused fit picks θ to minimise the realised
cost of the unconstrained mean-variance decision z_t = Σ_t⁻¹ ŷ_t / γ:

Σ_t [ −z_t'y_t + (γ/2) z_t'Σ_t z_t ], solved by θ = (Σ_t X_t'Σ_t⁻¹X_t + ridge)⁻¹ Σ_t X_t'Σ_t⁻¹y_t,

a regression weighted by the inverse covariance (with Σ_t = I it is least squares). Both are refitted
every 12 months after the first 36, and both forecasts feed the same constrained mean-variance
optimiser each month; the trailing mean and equal weight are shown as plain benchmarks. The
**decision cost** column is that realised cost over the test months (lower is better).

**Diversity weighting** (Fernholz, 2002; Vervuurt and Karatzas, 2015). The benchmark's weights μ_t
drift with prices: market capitalisations you give (carried back from the end date with the prices)
or the base mix bought once and left alone. The diversity-weighted portfolio holds

π_i = μ_i^p / Σ_j μ_j^p over the assets the benchmark holds,

rebalanced monthly: p = 1 is the benchmark itself, p = 0 equal weight, and p < 0 leans to the
smallest holdings. Fernholz's master formula splits its log return over the benchmark into the
change in log G_p(μ) = (1/p) log Σ μ_i^p (the **generating function**, which can go either way) and
a **drift** that is never negative without costs, because the rebalancing sells what has grown and
buys what has shrunk. The page reports the drift as the remainder after costs. The theory assumes a
broad market of many names; with a few assets of different kinds it is a study of rebalancing
against letting the mix drift.

**Signature portfolios** (Cuchiero and Möller, 2025). Each month, the path of time and every asset's
log price over the last 63 days gives the signature to level 2 by Chen's identity: S¹ = X_T − X_0
and S²_ij = Σ_k (X_{k−1} − X_0)_i ΔX_{k,j} + ½ ΔX_{k,i} ΔX_{k,j}. Each asset gets four features: its
**move** (S¹), the **time area** (the Lévy area ½(S²_tx − S²_xt) of time and its log price, positive
when the gain came late), its **convexity** (S²_xx = half the squared move) and its **lead-lag area**
(its mean Lévy area with the other assets, positive when it moved first). Standardised across the
assets, they tilt the base mix: w = base + F_t θ / n, clipped to your limits, with
θ = (γ Cov(g) + ridge)⁻¹ (E[g] − γ Cov(g, r_base)) for g_t = F_t'y_t / n, refitted every 12 months
after 36. **Move only** fits the same policy on the move alone, a momentum tilt; Noguer i Alonso
(2026) found in simulation that the higher levels rarely beat it.

Reading them with care: each result is one path through one history, after costs you set, with
every method's own defaults. A method that wins here can lose on other assets or years; look at the
DSR, the strategies' drawdowns and how the gain builds up over time before trusting a headline.

## Base currency

Returns and risk depend on the currency you count in. For an investor in yuan, Apple's return is its
dollar return compounded with the dollar's move against the yuan: (1 + r_asset)(1 + r_USD/CNY) − 1.
A dollar T-bill, almost riskless in dollars, carries the full exchange-rate risk in yen.

* **Rates.** The Federal Reserve's H.10 noon buying rates in New York, daily since 1986 for the yen,
  pound and yuan and since 4 January 1999 for the euro, ship with the package; days after the last
  shipped rate come from Yahoo Finance. Yahoo's own history is not used for the past because it has
  bad ticks, up to 15% in December 2008. Every conversion goes through the US dollar, so all 20
  directions agree with each other. A price takes its day's rate, or the latest one within the five
  days before it. In euros, prices before 1999 are left out.
* **Timing.** Exchanges close at different hours: Tokyo and Shanghai before London, London before New
  York, and the exchange rate is New York's noon. Daily returns of assets from different markets
  therefore look less correlated than they are; weekly returns hardly suffer.
* **Cash and the risk-free rate.** Through time and the Methods pages use the base currency's own
  short-term rate: 3-month Treasury bill (USD), 3-month interbank rate (CNY), overnight call rate
  (JPY), overnight interbank rate and from October 2019 €STR (EUR), SONIA (GBP), from FRED. The
  3-month rates sit slightly above overnight ones. The yen and yuan rates are monthly averages. On
  the Frontier page, changing the currency sets the risk-free rate to its latest value; you can
  change it.
* **No hedging, no conversion costs.** Results assume you hold foreign assets unhedged and convert at
  the quoted rate. The yuan was nearly fixed to the dollar until July 2005 and is managed since.

## Riskless and smoothed assets

* **Riskless assets.** An asset whose returns (numerically) do not vary, such as a unit growing a
  fixed 6% a year measured weekly, or cash typed in with zero volatility, is riskless: its
  variance and covariances are exactly zero, shrinkage is applied to the other assets only, and
  the frontier comes from the quadratic programme, because the closed form needs an invertible
  covariance matrix. The frontier then starts at the riskless asset. While it earns more than the
  risk-free rate, the Sharpe ratio has no maximum and no tangency portfolio is reported.
  Inverse-volatility and risk-parity weights divide by risk, and the maximum-diversification
  portfolio is not unique (any share of the riskless asset gives the same ratio), so these three
  are skipped with a note. An asset counts as riskless when its volatility is below a millionth of
  the most volatile asset's.
* **A fixed rate held as notes.** A riskless 6% while Treasury bills pay less is a free lunch to
  the optimiser, which is why `USD6` takes over every frontier it is in. `USD6MTM`
  (`note:6%:2y:...`) holds the same 6% as a ladder of 2-year notes, each bought at par and valued
  daily at 6% plus the change in the 2-year Treasury yield since its purchase:
  value = 1.06^(2k) x 1.06^2 / (1.06 + y - y_bought)^tau, after k complete notes with tau years
  left on the current one. It is back on the 6% path at every maturity and moves with rates in
  between: since 2000 about 0.9% volatility a year and a worst fall of 1.4% (2.5% and 4.3% for
  5-year notes). Its rate risk is real; its missing credit risk is not, so it still looks better
  than any real asset paying 6%. `JAAA`, a fund of AAA-rated loan securitisations, is the real
  comparison: little rate risk, some credit and liquidity risk, and a yield about one point above
  T-bills.
* **A fixed-growth unit measured daily.** Its value grows with calendar days, so a Monday's return
  covers three days and the others one: a volatility of about 0.2% a year that is not risk. Weekly
  returns (the app's default) remove it.
* **Arithmetic annual returns.** Expected returns are the average return per period times the
  periods in a year. For a unit growing 6% a year this gives ln(1.06) = 5.83%, the continuously
  compounded rate, and a fund paying 12% a year in gold shows about ln(1.12) = 11.3% above gold.
  Every asset is annualised the same way, so the comparison between them is fair.
* **Smoothed series.** An index of averaged sales (the Case-Shiller home price index averages three
  months of repeat sales) or an appraised NAV moves slowly and steadily: its returns are strongly
  autocorrelated and its measured volatility understates its risk, so the optimiser favours it.
  A lag-1 autocorrelation of returns above 0.5 triggers a warning.
* **Publication lags.** Monthly and quarterly statistics arrive weeks or months after the period
  they describe; the common window then ends at their last value, with a note rather than a
  "delisted?" warning, as long as the lag is usual (up to 135 days for monthly data).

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
* **Worst-case return, volatility, CVaR and cost** (with price history only): over the run's
  Wasserstein ball, see above. CVaR and cost are per period, from the returns.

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
* **Robustness has a radius.** The Wasserstein DRO protects against distributions within its
  radius of the history, chosen by cross-validation on the same history. A crash unlike anything in
  the window can lie outside the ball, and with few returns the folds are short and the radius is
  noisy. A larger radius of your own buys more protection at the cost of expected return.
* **Data quality.** Market data can have gaps, splits or errors; the data notes report gaps,
  stale histories and conversions. Check new assets on the Your assets page.
* **Not advice.** The tool is for analysis and education. Apart from the costs and taxes you set on
  the Methods pages, it does not account for costs, taxes, liquidity or your circumstances.

**Entropy pooling and CVaR** (Meucci, 2008). Scenarios are the assets' joint 21-day returns, one every
5 days over the last 756, with prior probabilities p that halve every 252 days. Views are linear
conditions on the probabilities, and the posterior is

min_q Σ_j q_j log(q_j / p_j) subject to the views, solved through its dual.

The backtest's view orders the assets' expected returns as their last 12 months ran, without the
latest one. With confidence c = 50% the optimiser uses (1 − c)p + cq and maximises the mean minus
0.2 times CVaR at 95% each month; the benchmark does the same with p. Your own expected returns
change only the weights for today.

**Conformal robust optimisation** (after Chenreddy and Delage, 2024, without their end-to-end
training). The portfolio is best in the worst case over {y : (y − m)'S⁻¹(y − m) ≤ q²}, that is

max_w m'w − q √(w'Sw), under your limits,

with m and S last year's mean and Ledoit-Wolf covariance over a month. q is the ⌈(k + 1) × coverage⌉-th
smallest of the last k ≤ 60 months' distances between outcome and forecast; the benchmark takes q²
from the χ² distribution. The table counts how often each set held the next month. The coverage
guarantee needs exchangeable months, which markets only approximate.

**Nonlinear shrinkage** (Ledoit and Wolf, 2022). Quadratic-inverse shrinkage keeps the sample
covariance's eigenvectors and replaces each eigenvalue by its own nonlinear function of all of them.
Monthly minimum variance on it is compared with linear shrinkage (the benchmark) and the raw sample.

**Hierarchical risk parity and Schur** (López de Prado, 2016; Cotton, 2024). Assets are ordered by a
single-linkage tree on √((1 − ρ)/2) distances, and capital is split between halves again and again.
With dial γ a half with covariance A, next to one with D and cross-covariance B, is judged by
A − γBD⁻¹B' and the target 1 − γBD⁻¹1, and its variance is (1 − γ) times that of the inverse-variance
mix plus γ times the least possible. γ = 0 is hierarchical risk parity and γ = 1 the unconstrained
minimum variance, both exactly; the blend in between is this implementation's own. Weights are then
moved inside your bounds. Every dial tried counts in the DSR.

**Causal graph portfolio.** On 208 weeks of returns: regress each asset on all of last week's returns
and drop links with |t| < 2; order the residuals from cause to effect (DirectLiNGAM's rule with
pairwise likelihood ratios, learned again every 6 months); regress each on those before it and drop
weak links again. With B the same-week links and D the residual variances, minimum variance uses
(I − B)⁻¹D(I − B)⁻ᵀ; the benchmark uses the Ledoit-Wolf covariance of the same weeks. The graph
assumes no hidden common cause, which markets have, so the arrows describe and do not prove. Muthu
(2026) found no significant gain for this family of methods.

**Goals-based planner** (Das, Ostrov, Radhakrishnan and Srivastav, 2019). Fifteen efficient mixes, with
means halfway to their average, and a grid of wealth levels. Backwards from the last year,

V_t(W) = max_k E[V_{t+1}(W e^{R_k} + contribution)], V_T(W) = 1 if W ≥ goal, else 0,

with R_k normal. The plan, the best fixed mix and a glide path then run through 4,000 futures made of
three-month blocks of the real monthly returns with the same shrunk means. The headline is the gain
in the chance of the goal, in points of probability. It is a simulation, so there is no DSR. A higher
chance is bought with less upside, and sometimes with a worse bad case.

**Reference and total portfolio.** Each month the mix with the highest trailing mean after trading
costs, with a tracking error to the base portfolio of at most 3% a year and no more volatility than
it has, both under the Ledoit-Wolf covariance. The table shares out the active risk by asset.

**Overfitting audit** (Bailey, Borwein, López de Prado and Zhu, 2016; Bailey and López de Prado, 2014).
It takes the daily net returns of every distinct strategy of the other backtests (not the tax and goal
pages) on their common dates. The **probability of backtest overfitting** cuts them into 10 blocks,
picks the best Sharpe ratio on every choice of 5 and ranks it on the other 5: the share of the 252
splits in which it lands in the bottom half. The **gate** is each strategy's DSR over cash with N the
number of strategies. The growth lines follow the best strategy so far, chosen once a year after the
first 3, against all strategies held equally; moving between strategies is not charged.
