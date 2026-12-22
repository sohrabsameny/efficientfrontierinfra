# Robustness

## Wasserstein DRO
id: dro
wiki: Robust optimization | Wasserstein metric
link: [Mohajerin Esfahani and Kuhn 2018](https://doi.org/10.1007/s10107-017-1172-1)
labels: Wasserstein DRO chart | Wasserstein DRO (minimax) | Distributionally robust optimisation | The Wasserstein DRO portfolio | Wasserstein DRO: the best worst case
terms: Wasserstein DRO | distributionally robust optimisation | DRO

Distributionally robust optimisation: a portfolio built for the case that the future does not quite repeat the past. Instead of trusting the history exactly, it considers every set of returns that lies close to it, and picks the mix whose worst case is the best.

The result spreads money more evenly than an ordinary optimiser, and more so the more doubt you allow. It gives up some expected return on paper in exchange for fewer nasty surprises. Compare its weights with the maximum Sharpe portfolio: where they differ most, the ordinary result leaned on fragile estimates.

## Find the Wasserstein DRO portfolio
id: dro_switch
wiki: Robust optimization
labels: Wasserstein DRO: the portfolio with the best worst case over every return distribution close to the history (minimax), and the robust mean-variance frontier
terms: -

Switches the robust portfolio on. It is marked with a cross on the charts, gets its own tab, and adds worst-case figures for every other marked portfolio, so that you can see which of them is most fragile.

It takes a few extra seconds, because the size of the doubt is chosen by testing many values. Switch it off for a quick look. Direct inputs never have it, because it needs a real series of returns.

## Robust mean-variance frontier
id: robust_frontier
wiki: Robust optimization | Efficient frontier
link: [Blanchet, Chen and Zhou 2022](https://doi.org/10.1287/mnsc.2021.4155)
labels: Robust frontier chart | Robust frontier: worst case in the ball | The robust mean-variance frontier
terms: robust frontier | robust mean-variance frontier

The efficient frontier under pessimism. For each portfolio it shows the return and the volatility in the worst case among all histories close to the real one, so it lies below and to the right of the ordinary curve.

The distance between the two curves is the price of not trusting the data. Where the gap is widest, usually at the high-return end, the ordinary frontier promises most and is least reliable. The curve uses the same radius as the Wasserstein DRO portfolio.

## Robust portfolios at the run's estimates
id: robust_at_estimates
wiki: Robust optimization
terms: -

The same robust portfolios, placed where the ordinary estimates would put them. The dashed line shows what they earn in the worst case; this dotted one shows what they earn if the estimates are right.

The small gap between this line and the efficient frontier is what you give up when nothing goes wrong, much like an insurance premium. If it is tiny, robustness costs you almost nothing with these assets.

## Its worst case
id: its_worst_case
wiki: Robust optimization
terms: -

The Wasserstein DRO portfolio after the least favourable shift of the history within the chosen radius: less return and more volatility than the estimate says.

The line from the portfolio to this point shows how much could change if the data misleads you by that amount. It is not a forecast of a crash, and real losses can be larger; it is a stress test with a stated size.

## Wasserstein distance
id: wasserstein_distance
wiki: Wasserstein metric
terms: Wasserstein distance

A way to measure how different two sets of outcomes are: the average distance that the points of one must travel to turn into the other. It is also called the earth mover's distance, after the work of turning one heap of soil into another.

Here the points are past returns. A distance of 0.1 typical volatilities means that the historical returns may shift by a tenth of a normal move on average, all of it against you. It also allows for returns that never occurred in the data, which many other measures of distance cannot.

## Wasserstein ball
id: wasserstein_ball
wiki: Wasserstein metric | Ball (mathematics)
terms: Wasserstein ball | the ball

All the return distributions that lie within a given Wasserstein distance of the history. Picture the history as the centre, and the radius as how far from it you are willing to imagine.

The robust portfolio has the best worst case against everything inside. The ball contains gentle shifts of every return as well as a few very bad periods, but not a world that has nothing to do with the past.

## Minimax
id: minimax
wiki: Minimax
labels: Minimax weights
terms: minimax

Choosing the option whose worst outcome is the least bad. The name comes from minimising the maximum loss, an idea from game theory: you move first, and an opponent then answers with the most harmful case that the rules allow.

It is a cautious rule, and too cautious when the allowed cases are extreme, which is why the radius matters. With a radius chosen by cross-validation, it guards against errors of about the size that the data itself shows.

## Radius
id: radius
wiki: Wasserstein metric | Ball (mathematics)
labels: Your own radius (0 = cross-validation) | Cross-validated radius # | Cross-validated radius # (mean of the folds' best) | Radius # | Wasserstein radius, in median asset volatilities a period (log scale) | The radius, by blocked 5-fold cross-validation
terms: radius

How much the future may differ from the history, measured in typical moves of your assets. At 0 the history is trusted completely; at 0.1 the past returns may shift by a tenth of a typical move on average, in the worst direction.

Enter 0 to let cross-validation pick it, or a number of your own to see how caution changes the mix. Watch the weights as the radius grows: they move towards equal weight, because the less you trust the estimates, the less reason there is to favour any asset.

## Cross-validation
id: cross_validation
wiki: Cross-validation (statistics)
labels: Cross-validation folds
terms: cross-validation | cross-validated | folds

A way to choose a setting without fooling yourself: cut the data into parts (folds), fit on all but one, test on the part left out, and repeat until each part has had its turn. The setting that does best on the parts left out wins.

Here the parts are consecutive blocks of time, so that each test resembles a real stretch of the market. More folds mean more tests on shorter blocks; five is usual, and every block needs at least 20 returns. The radius in use is the average of what each fold liked best.

## Each fold
id: each_fold
wiki: Cross-validation (statistics)
labels: Each fold (a held-out block)
terms: -

Each thin line is one test: the portfolio was fitted on the other blocks of time and scored on this one, at every radius. Below zero means that caution helped on that block.

Expect the lines to disagree. A calm block rewards trusting the data and a turbulent one rewards caution, and that is why several blocks are used instead of one.

## Mean of the folds
id: mean_of_folds
wiki: Cross-validation (statistics)
labels: Mean of the # folds
terms: -

The average of the thin lines: how much a given radius lowered or raised the cost on data that the portfolio had not seen.

Look at its shape more than at its lowest point. A broad dip means that the exact radius hardly matters. A sharp one that rests on a single fold deserves less trust.

## Each fold's best radius
id: best_radius
wiki: Hyperparameter optimization
terms: -

The radius at which each test did best, marked on its line. The radius in use is the average of these marks.

If they lie close together, the data agrees on how much caution is right. If they are scattered from one end to the other, the answer is uncertain, and it is worth trying a smaller and a larger radius of your own.

## Change in out-of-sample cost
id: oos_cost
wiki: Loss function
terms: out-of-sample cost

How much better or worse the portfolio did on the block left out, compared with the version without any caution. The cost is the average loss plus the weighted tail loss, so lower is better.

Below zero, robustness paid off; above zero, it was an unnecessary expense. The differences are usually a fraction of a percent per period, which tells you that caution is cheap insurance and not a source of extra return.

## Weight of the CVaR
id: cvar_weight
wiki: Expected shortfall
terms: -

How much the tail counts in the goal: the optimiser minimises the average loss plus this number times the average loss in the worst cases. At 0 only the average matters; at 1 both count equally.

Higher values favour assets that hold up in bad weeks, even if they earn less in normal ones. Values from 0.5 to 2 are reasonable. Change it together with the CVaR level if you know what worries you more: bad weeks now and then, or rare disasters.

## CVaR level
id: cvar_level
wiki: Expected shortfall | Percentile
labels: CVaR level (%)
terms: -

Which part of the outcomes counts as the tail. At 95% it is the worst 5% of periods, at 99% the worst 1%.

A higher level looks at rarer and nastier events but has less data to go on: with 260 weekly returns, 99% leaves about three weeks. 95% is a sensible balance unless your history is very long.

## Worst-case return
id: worst_case_return
wiki: Robust optimization
labels: DRO worst-case return
terms: worst-case return

The expected return a year if the history misleads you by the chosen radius, in the least favourable way. It is lower than the estimate, and by more when the money sits in few assets.

A negative number does not predict a loss. It says that an error of this size in the data would be enough to wipe out the expected gain, so the gain is fragile. Compare portfolios on it: the one that falls least from its estimate is the most robust.

## Worst-case volatility
id: worst_case_volatility
wiki: Robust optimization | Volatility (finance)
terms: worst-case volatility

The highest volatility that the portfolio could have among all return distributions within the radius. It is the estimate plus an allowance that grows with the radius and with how concentrated the weights are.

The gap to the ordinary volatility shows how much your risk figure depends on the history being right. Portfolios spread over many assets have a small gap, because an error in one asset matters less to them.

## Worst-case CVaR
id: worst_case_cvar
wiki: Expected shortfall | Robust optimization
labels: Worst-case CVaR #% | Worst-case return, volatility, CVaR and cost
terms: worst-case CVaR

The average loss in the worst periods, once the history is allowed to be wrong by the chosen radius. It combines two kinds of caution: looking only at the tail, and not trusting the tail you have seen.

It reacts strongly to the radius, because a few tail periods carry all of the shift. Use it to compare portfolios with each other. As an absolute number it is a stress figure, higher than what an ordinary bad week would bring.

## Worst-case cost
id: worst_case_cost
wiki: Loss function | Robust optimization
terms: worst-case cost

The number that the robust portfolio minimises: the average loss plus the weighted CVaR, in the worst case over the ball, per period. Lower is better.

By construction the Wasserstein DRO portfolio has the lowest value among all mixes within your limits, so look at how close the others come. If equal weight is nearly as low, it already is a robust choice for these assets.

## Worst case
id: worst_case
wiki: Minimax | Robust optimization
labels: The worst case
terms: worst case | worst-case

The worst outcome among all those that are considered possible. Robust methods choose the portfolio whose worst case is the least bad.

Everything hangs on what is considered possible. If the set is small, the protection is thin; if it is large, the portfolio becomes so cautious that it earns little. No calculated worst case is the worst that can happen, since reality is not limited to the set.
