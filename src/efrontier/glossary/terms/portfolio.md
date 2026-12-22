# Portfolios and the frontier

## Efficient frontier
id: efficient_frontier
wiki: Efficient frontier | Markowitz model
labels: Frontier | Frontier chart | Efficient frontier (the run's estimates) | Efficient frontier: * | Efficient frontier from direct inputs | The frontier
terms: efficient frontier | frontier

The set of portfolios that give the highest expected return for each level of risk. Any mix below the curve can be improved: some other mix of the same assets would earn more for the same volatility, or the same for less. Harry Markowitz set out the idea in 1952, and it is still the starting point of portfolio construction.

On the chart, risk runs from left to right and expected return from bottom to top, so higher and further left is better. Each point on the blue line is a complete portfolio with its own weights: point at one, or click it in the app, to see them. The curve is only as good as the estimates behind it, so read it as a map of trade-offs and not as a forecast.

## Global minimum-variance portfolio (GMV)
id: gmv
wiki: Modern portfolio theory | Low-volatility investing
labels: GMV | Min variance (GMV) | Minimum variance | minimum-variance
terms: GMV | global minimum-variance | minimum-variance portfolio | minimum-variance mix | minimum variance | minimum-variance | lowest-risk portfolio

The mix with the lowest volatility that your limits allow. It needs no forecast of returns, only how much the assets swing and how they move together, which is why many investors trust it more than other points on the curve. It usually leans on the calmest assets, such as short-dated bonds.

It is the left tip of the efficient frontier. Portfolios on the dotted branch below it carry more risk for less return, so there is no reason to hold them. Having the lowest risk does not make this one safe: it can still lose money, and when one asset is far calmer than the others it may put almost everything there.

## GMV volatility
id: gmv_volatility
wiki: Volatility (finance)

How much the calmest possible mix of your assets swings in a year, as a standard deviation. With 6%, about two years in three should end within 6 points of the expected return, if returns follow a normal distribution. No mix of these assets within your limits can go lower.

Use it as the floor when you set a risk target: a target volatility below this number has no solution. If the floor is higher than you can live with, add a calmer asset or one that moves differently from the others, because rearranging the same assets cannot help.

## Maximum Sharpe portfolio
id: max_sharpe
wiki: Capital market line | Sharpe ratio
labels: Max Sharpe | Max Sharpe # | Maximum Sharpe | Maximum Sharpe (tangency)
terms: maximum-Sharpe | maximum Sharpe | max Sharpe | tangency portfolio

The portfolio with the most expected return above the risk-free rate for each unit of volatility, also called the tangency portfolio. A straight line from the risk-free rate just touches the frontier at this point, and no other mix of these assets gives a steeper line.

In theory everyone should hold this one mix and set their risk by adding cash or by borrowing. In practice it is the point most sensitive to errors: a small change in one expected return can move a lot of weight. Compare it with the robust and the equal-weight portfolios before trusting it.

## Max Sharpe ratio
id: max_sharpe_ratio
wiki: Sharpe ratio
terms: -

The highest Sharpe ratio that any mix of your assets reaches within your limits, using this run's estimates. A Sharpe ratio is the expected return above the risk-free rate divided by the volatility, so 0.7 means 0.7 points of extra return for every point of risk.

Broad share markets have managed roughly 0.3 to 0.5 over the long run, so a number far above that usually says more about a lucky window than about the future. It is also the best of many mixes, which flatters it: the deflated Sharpe ratio shows how much is left after allowing for that.

## Maximum deflated Sharpe portfolio (Max DSR)
id: max_dsr
wiki: Sharpe ratio | Multiple comparisons problem
link: [Bailey and López de Prado 2014](https://doi.org/10.3905/jpm.2014.40.5.094)
labels: Max DSR | Max DSR #%
terms: max DSR | maximum-DSR | maximum DSR | highest deflated Sharpe ratio

The portfolio most likely to have a real edge once luck is taken into account. Its score is the deflated Sharpe ratio: the probability that its true Sharpe ratio beats the best result that the same search would find in returns with no skill in them.

As a headline number it is that probability for the best mix found. Here 95% or more counts as better than luck; 73% leaves a real chance that the result is noise. When expected returns are plain historical averages, this portfolio usually sits on or beside the maximum Sharpe one. What changes is how much you should believe it.

## Highest return
id: highest_return
wiki: Expected return
terms: -

The portfolio with the highest expected return that your limits allow. With no cap on the weights it is usually a single asset, the one with the best estimate. It marks the right-hand end of the efficient frontier.

It shows where the chart ends and is not a suggestion. Its return is the least reliable number on the page, because it rests on the most extreme estimate and ignores risk altogether. A maximum weight per asset forces it to spread the money and makes it more realistic.

## Random portfolios
id: random_portfolios
wiki: Monte Carlo method | Dirichlet distribution
labels: Random feasible portfolios | Random portfolios in the background

Thousands of mixes picked at random within your limits, shown as grey dots. None of them can lie above the efficient frontier, so the cloud shows the space that the optimiser searched and how rare the best mixes are in it.

Use it to judge a portfolio of your own: if random mixes sit higher at the same risk, yours leaves something behind. The dots are there for context and change nothing in the results. More of them fill the picture in and take a little longer to show; set the number to 0 to hide them.

## Colour by Sharpe ratio
id: sharpe_cloud
wiki: Heat map | Sharpe ratio
labels: Colour the random portfolios by Sharpe ratio
terms: -

Colours each random dot by its Sharpe ratio, with a scale at the side, instead of showing them all in grey. The best colours gather around the maximum Sharpe portfolio and fade away from it in every direction.

It turns the cloud into a map of quality. If a wide area has nearly the best colour, many quite different portfolios are almost equally good, and you can choose among them for other reasons, such as cost or simplicity. If the good area is a thin sliver, small errors in the estimates matter a lot.

## Inefficient branch
id: inefficient_branch
wiki: Efficient frontier
labels: Efficient and inefficient branches

The lower half of the curve, below the minimum-variance portfolio. Every point on it has a partner straight above, with the same volatility and a higher expected return, so there is no reason to choose one.

It is shown because it completes the shape. The boundary of everything your assets can do is a curve that opens to the right, and only its upper half is worth holding. An asset that sits near this branch may still be useful in a mix, since what counts there is how it moves with the others.

## Capital market line
id: cml
wiki: Capital market line | Capital allocation line

A straight line from the risk-free rate through the maximum Sharpe portfolio. Every point on it is a blend of two things only: cash at the risk-free rate and that one portfolio. To the left of the touching point you hold some cash; to the right of it you would have to borrow.

Its slope is the maximum Sharpe ratio. The line lies above the curve everywhere except where they touch, which is the argument for choosing one risky mix and then setting risk with cash. It assumes that you can borrow at the risk-free rate, which most people cannot, so read the right-hand part with care. The switch only shows or hides it.

## Individual assets
id: individual_assets
wiki: Diversification (finance)
terms: -

Each black dot is one asset held on its own, at its own expected return and volatility. Reading them first tells you what the optimiser has to work with: which assets promise more, and which swing more.

Assets that lie inside the frontier show what diversification does: a mix can reach the same return with less risk than any single holding. An asset far to the right, such as a cryptocurrency, can still earn a small place if it moves differently from the others.

## Frontier with short selling
id: unconstrained
wiki: Short (finance)
labels: Unconstrained frontier (shorts allowed) | Also draw the frontier with short selling allowed | Unconstrained comparison
terms: -

A second curve that ignores your weight limits and lets weights go below zero, which means selling an asset you do not own in order to buy more of another. It can only be as good as your own frontier or better, because it has more freedom.

The gap between the two curves is what your limits cost on paper. Real short selling also has borrowing fees, margin calls and losses without a ceiling, none of which the curve includes, so treat it as a yardstick and not as a plan. It is off by default.

## Reference portfolios
id: reference_portfolios
wiki: Diversification (finance) | Naive diversification
link: [DeMiguel, Garlappi and Uppal 2009](https://doi.org/10.1093/rfs/hhm075)
labels: Reference and your own portfolios
terms: reference portfolios

Four simple mixes that need little or no forecasting: equal weight, inverse volatility, risk parity and maximum diversification. They are marked on the chart so that you can see how much the optimiser really adds.

A well-known study by DeMiguel, Garlappi and Uppal found that none of 14 optimised models beat equal weight consistently once the future arrived, because simple rules do not depend on noisy estimates. If an optimised mix barely beats these here, on the same data it was fitted to, the simple one is probably the better choice.

## Equal weight
id: equal_weight
wiki: Naive diversification
labels: Equal weight (p = 0) | Equal weight (Decision-focused forecasts) | Equal weight (p = 0) (Diversity weighting)
terms: equal weight | equal weights | equally weighted | equal-weight

The same share of the money in every asset: with four assets, 25% each. It uses no estimates at all, so there is nothing to get wrong, and it always holds a little of whatever does well next.

It is a surprisingly hard benchmark to beat after costs, which is why it appears throughout the app. Its weakness is that equal money is not equal risk: one volatile asset can supply most of the ups and downs. Compare its risk contributions with its weights to see this.

## Inverse volatility
id: inverse_volatility
wiki: Risk parity | Inverse-variance weighting

Each asset gets a weight in proportion to one divided by its volatility, so calm assets get more money and jumpy ones less. An asset that swings twice as much gets half the weight.

It is the quick version of risk parity: it looks at each asset's own swings but not at how they move together. When every pair of assets has the same correlation the two are identical, and the chart then labels them as one point. It tends to hold a lot of bonds, so its return depends on them.

## Risk parity
id: risk_parity
wiki: Risk parity
labels: Inverse volatility ≈ Risk parity ≈ Max diversification

A mix in which every asset contributes the same share of the portfolio's risk, instead of the same share of its money. Calm assets therefore get larger weights, until each one is responsible for an equal part of the swings.

It became popular because it does not need return forecasts. It is sensitive to a change in how assets move together: when bonds and shares fell at the same time in 2022, such portfolios did badly. Here it ignores your weight limits, and any breach is flagged in the tables. When several simple mixes land on the same point, the chart joins their names.

## Maximum diversification
id: max_diversification
wiki: Diversification (finance)
link: [Choueifaty and Coignard 2008](https://doi.org/10.3905/JPM.2008.35.1.40)
labels: Max diversification
terms: maximum diversification | max diversification

The mix with the highest diversification ratio: the average volatility of its parts divided by the volatility of the whole. The more the parts cancel each other out, the higher the ratio, whatever their returns.

Yves Choueifaty and Yves Coignard proposed it in 2008. It favours assets that move differently from the others, even volatile ones, so it can hold more of an unusual asset than you expect. Here it stays within your limits. When all estimated correlations are equal, it is the same as inverse volatility.

## Allocation
id: allocation
wiki: Asset allocation
labels: Allocation chart | Share of the portfolio | Allocation along the efficient frontier
terms: asset allocation | allocation

How the money is split between the assets. One well-known line of studies found that this split explains about 90% of the ups and downs of a typical balanced fund over time, far more than the choice of single shares inside it.

The chart shows the weights of every portfolio along the frontier, from the calmest on the left to the highest return on the right. Wide, smooth bands are a good sign. If a small step in risk makes one asset vanish and another appear, the result rests on small differences between estimates.

## Weight
id: weight
wiki: Portfolio (finance)
labels: Weight % | Weights | Weights of the key portfolios
terms: weights

The share of the portfolio's money in one asset. Weights add up to 100%. With short selling some of them can be negative, and the money raised that way pays for larger positions elsewhere.

A weight is not the same as importance: an asset with 10% of the money can supply half of the risk. Weights also move as prices move, so the mix you set today is a different mix in a year unless you rebalance it.

## Weights and risk contributions
id: weights_and_risk
wiki: Risk parity | Asset allocation
labels: Weights and risk contributions of the key portfolios
terms: -

Two tables for the marked portfolios. The first shows how the money is split between the assets, the second how the risk is split. Each row adds up to 100% in both.

Read them side by side, one portfolio at a time. Where an asset's share of risk is much larger than its share of money, it dominates the portfolio's behaviour, however small it looks in the first table. Where it is smaller or negative, the asset is steadying the rest.

## Long-only
id: long_only
wiki: Long (finance)
labels: Long-only (no short selling)
terms: long-only

Only buying is allowed, so every weight is zero or more. This is how most people and most funds invest, and it is the default here.

The rule costs a little expected return on paper, but it also protects you from errors in the estimates: without it an optimiser happily takes huge offsetting positions to exploit tiny differences. Switch it off to allow negative weights, and then set a maximum weight as well, or the positions can run away.

## Short selling
id: short_selling
wiki: Short (finance)
terms: short selling | sell short | sold short | shorts | short position

Selling an asset that you have borrowed, hoping to buy it back later for less. In a portfolio it appears as a negative weight, and the money raised pays for larger positions elsewhere.

The most you can lose on something you own is what you paid, but a short position loses more the higher the price climbs, without a limit. Lenders charge a fee and can ask for the asset back. None of that is in the charts, so results with short positions look better than they would be in practice.

## Maximum weight per asset
id: max_weight
wiki: Constrained optimization
labels: Maximum weight per asset (%) | Max weight %
terms: maximum weight

The most that any one asset may take. At 100% there is no cap. At 40% the optimiser has to spread the money over at least three assets, however good one of them looks.

A cap lowers the expected return on paper and often helps in reality, because the largest weights tend to go to the assets whose past was luckiest. Under More settings you can give a single asset a cap of its own, which overrides this one, and set caps for groups.

## Minimum weight
id: min_weight
wiki: Constrained optimization
labels: Min weight %

The least that an asset must hold, whatever the optimiser thinks of it. Use it for holdings that you will keep anyway, such as a home-country fund or shares from an employer. Leave it blank for no minimum.

Minimums use up room: with three assets at 30% each, only 10% is left to optimise, and if they add up to more than 100% there is no solution. With short selling allowed, a negative number here limits how far the asset may be sold short.

## Settings per asset
id: per_asset
wiki: Constraint (mathematics)
labels: Per asset | Per asset: weight limits and your own expected returns (leave blank to use the estimate)
terms: -

A table with one row for each chosen asset, where you can set the least and the most it may hold and your own expected return for it. Anything you leave blank keeps the general setting or the estimate.

Limits are the simplest way to put common sense into an optimiser. Set them for reasons you can explain, such as a rule of your fund or an asset that is hard to sell, and not to steer the result towards a mix you already like. The table remembers your entries between runs in the same session.

## Your own expected return
id: own_view
wiki: Black–Litterman model | Expected return
labels: Expected return % a year (your view) | Your own expected returns for any asset
terms: your view | your own expected returns

Your estimate of what an asset will earn in a year, which replaces the one from its price history. History is a weak guide to future returns, so a considered view can be better than the average of the last five years.

Type 5 for 5% a year, or leave the cell blank to keep the estimate. Only the expected return changes: the volatility and the correlations still come from prices. Small differences matter a great deal to an optimiser, so try a range of values and see whether the portfolio you like survives.

## Group limits
id: group_limits
wiki: Constraint (mathematics)
labels: Group limits: total weight of several assets, such as crypto at most 10% | Group | Assets (comma-separated keys) | Min % | Max %

A limit on the total weight of several assets together, for example all crypto at most 10%, or shares between 40% and 70%. Limits on single assets cannot do this, because five similar assets at 10% each still make half a portfolio.

Give the group a name, list the asset keys separated by commas, and fill in a minimum, a maximum or both. The optimiser treats the limits as hard rules. If they contradict each other, the run stops and says so instead of bending one of them.

## Your portfolios
id: your_portfolios
wiki: Portfolio (finance)
labels: Your portfolio | Your portfolios: allocations to compare with the frontier (weights in %, rescaled to 100%)
terms: -

Mixes that you type in, such as the one you hold today. Each is marked on the chart and gets the same measures as the optimised portfolios, so you can see how far it is from the frontier.

Enter weights in percent; they are rescaled to add up to 100%. Look at two distances: straight up shows the return you could add at the same risk, and straight left shows the risk you could shed for the same return. A small gap is not worth trading for, given costs and the uncertainty of the estimates.

## Frontier points
id: frontier_points
wiki: Quadratic programming
labels: Frontier points (#)
terms: -

How many portfolios are computed along the curve. Each one is an optimisation of its own: the lowest volatility for its target return.

100 gives a smooth line and is enough for almost any purpose. More points do not make the estimates better; they only place the dots closer together, which helps if you want to click a very exact spot or export the table. Fewer points run faster.

## Explore
id: explore
wiki: Portfolio optimization
labels: Choose a portfolio by
terms: -

A place to pick one portfolio by what you want from it: a return, a level of risk, a degree of caution, or weights of your own. The chart shows where it lands and the card lists its measures.

The first three choices always land on the efficient frontier, so they are the best available for that wish. Your own weights can land anywhere. Moving the slider slowly is a good way to learn how the mix changes as you ask for more.

## Target return
id: target_return
wiki: Efficient frontier
labels: Target return #% | Target expected return (% a year)
terms: target return

The portfolio with the lowest volatility among those expected to earn the return you ask for. It answers the question: if I need 6% a year, how little risk can I take?

The slider runs from the return of the calmest mix to the highest your limits allow. The target is an expectation and not a promise: with 12% volatility, a portfolio expected to earn 8% still loses money in about one year out of four.

## Target volatility
id: target_volatility
wiki: Volatility (finance)
labels: Target volatility #% | Target volatility (% a year)
terms: target volatility

The portfolio with the highest expected return at the level of risk you choose. It answers the opposite question: if I can live with swings of 10% a year, what is the most I can expect to earn?

Setting risk first is often wiser than setting return first, because volatility can be estimated much better than returns. As a rough guide, a year more than two standard deviations below the average comes about once in forty years if returns follow a normal distribution, and more often in real markets.

## Risk aversion
id: risk_aversion
wiki: Risk aversion | Utility
labels: Risk aversion #
terms: risk aversion

How much extra return you ask for before accepting more risk, as one number. The optimiser maximises the expected return minus this number times half the variance, so a higher value counts risk more heavily and moves towards the calmest mix.

A value of 2 is bold, 5 is moderate and 10 or more is cautious. To get a feel for it: at 4, going from 10% to 20% volatility is only worth it for about 6 more points of expected return a year. On the method pages it sets how boldly each monthly mix is chosen, and every strategy compared there uses the same value.

## Your own weights
id: own_weights
wiki: Asset allocation
terms: -

Type the share of each asset and see the result at once: where the mix lands on the chart, its measures, and which asset carries the risk. Nothing is optimised here, so this is the place to test a portfolio you already have in mind.

Try moving 10 points from one asset to another and watch the volatility: it often changes less than you expect when the two move together, and more when they do not. Negative numbers are short positions.

## Rescale to 100%
id: rescale
wiki: Percentage
terms: -

Stretches or shrinks the weights you typed so that they add up to exactly 100%, keeping their proportions. Weights of 30, 30 and 30 become a third each.

Leave it on when you think in proportions. Switch it off when you want the app to check your arithmetic: a total other than 100% then stops with a message instead of being adjusted.

## Within limits
id: within_limits
wiki: Constraint (mathematics)
terms: within your limits

Whether the portfolio respects every weight limit you set: long-only, the minimum and maximum for each asset, and the group limits. The optimised portfolios always do.

The simple reference mixes and your own portfolios may not, because they are shown as they are. An empty box therefore means that this mix is a comparison and not something you could choose under your own rules.

## Portfolio
id: portfolio
wiki: Portfolio (finance)
labels: Portfolios | Key portfolios
terms: portfolio | ~mix | ~mixes

A collection of investments that is held together and judged as a whole. What matters is not how each holding does on its own but what the group earns and how much it swings, because gains in one can offset losses in another.

The table compares the marked portfolios side by side: the calmest, the best for its risk, the most robust, the simple reference mixes and your own. Read across a whole row before you pick a favourite, since a portfolio that wins on return often loses on drawdown.

## Diversification
id: diversification
wiki: Diversification (finance)
terms: diversification | diversified | diversify

Spreading money over assets that do not move together, so that the losses of one are partly covered by the others. It is the one way to lower risk without giving up expected return, and the whole efficient frontier rests on it.

What counts is how differently the holdings behave, not how many there are: ten technology shares are barely more diversified than three. It is also weakest when you need it most, since many assets fall together in a crisis. The diversification ratio and the effective N put numbers on it.

## Mean-variance optimisation
id: mean_variance
wiki: Modern portfolio theory | Portfolio optimization
labels: Mean-variance (trailing mean returns)
terms: mean-variance | modern portfolio theory

Choosing a portfolio by two numbers only: its expected return (the mean) and how much it swings (the variance). The optimiser looks for the best balance between them. This is Harry Markowitz's idea from 1952, now called modern portfolio theory.

Its strength is that it rewards diversification without being told to. Its weakness is that it takes the inputs as facts: because expected returns are hard to estimate, it tends to load up on whatever did best in the past. On the trading costs page, the expected returns are the averages of the estimation window.

## Optimiser
id: optimiser
wiki: Mathematical optimization | Convex optimization
terms: optimiser | optimisation | optimised | re-optimised | optimises

A procedure that searches all allowed portfolios for the one that scores best on a stated goal, such as the lowest volatility for a given return. Most of the problems here are convex, which means that there are no false peaks to get stuck on, so the solver finds the true best answer in milliseconds.

An optimiser does exactly what it is told. If an input is too optimistic about one asset, it buys as much of that asset as the limits permit, which is why people call optimisers error maximisers. Limits, shrinkage and the robust portfolio are three ways to keep it honest.

## Rebalancing
id: rebalancing
wiki: Rebalancing investments
terms: rebalancing | rebalanced | rebalance | rebalances

Trading back to the weights you want after prices have moved them. If shares rise from 60% to 70% of a portfolio, rebalancing sells some of them and buys the assets that lagged.

It keeps the risk where you set it, and it makes you sell after rises and buy after falls. Against that, trading costs money, and in a long trend it sells the winners early. In the History tab the weights are reset every period; on the method pages it happens once a month and each trade is charged.

## Buy and hold
id: buy_and_hold
wiki: Buy and hold
labels: Market (buy-and-hold) | Market (buy-and-hold) (Diversity weighting) | Benchmark weights as they drift
terms: buy-and-hold | buy and hold | left to drift

Buying a mix once and leaving it alone. Winners grow into a larger share of the portfolio and losers shrink, so after some years the mix can look very different from the one you started with.

It has almost no trading costs and puts off tax, and it does best when one asset keeps winning. The price is that risk drifts: a portfolio that began balanced can end up as a bet on whatever rose most. On the diversity page it plays the part of the market that the strategy is compared with.

## Benchmark
id: benchmark
wiki: Active return | Active management
terms: benchmark

The portfolio that a strategy is compared with. A return of 8% says little on its own; it is a poor result when the benchmark earned 10% and a good one when it earned 3%.

A fair benchmark is something you could really have done instead, with the same assets, dates and costs. That is why every method here has one of its own: the same rebalancing without the cost term, the same optimiser without the views, and so on. The difference then comes from the idea being tested and from nothing else.

## Limits on the weights
id: limits
wiki: Constraint (mathematics) | Constrained optimization
labels: Limits
terms: weight limits | your limits

Rules that the portfolio must obey: no short selling, at most so much in one asset, at least so much in another, at most so much in a group.

Limits always make the calculated result a little worse, because they rule out some mixes. In practice they often make the real result better: they stop the optimiser from putting everything into the asset that happened to do best. If a limit is reached in every portfolio, it decides the outcome, so ask yourself why it is there.

## Solver
id: solver
wiki: Convex optimization | Quadratic programming
labels: Solvers
terms: solver | solvers | convex | quadratic programme

The part of the program that finds the best weights. For the frontier the problem is convex, which means that it has the shape of a single bowl: there is one lowest point, and the solver is certain to find it.

That is not true for every question. The search for the highest deflated Sharpe ratio can have several peaks, so the app starts it from several points and keeps the best result. If a note says that the solver failed for some points, loosen your limits or change the inputs slightly.
