# The fourteen methods

## Methods at a glance
id: glance
wiki: Backtesting | Trading strategy
labels: Methods | Fourteen methods beside the frontier
terms: -

Fourteen ideas from research on portfolios, each tested on your assets against a benchmark of its own after trading costs. They are ordered by how strongly published studies suggest that they raise returns, and the last one judges all the others.

Each card shows one headline number and a verdict. Read the verdict first: most gains, even large ones, turn out to be within what luck can produce. A method is worth a closer look when it helps on several different sets of assets, not just on the one in front of you.

## Run all methods
id: run_all
wiki: Backtesting
labels: Run all | Run all #
terms: -

Runs every method on the assets, dates and currency of the frontier above, and fills one card for each. It takes a few seconds, plus the time to fetch longer price histories on the first run.

The best mix from your frontier run is the starting point for the methods that need one. The results also appear on the methods' own pages, where you can change the settings and compute them again one by one.

## Growth over the benchmark
id: growth_over
wiki: Active return
labels: Growth over * | The headline
terms: growth over the benchmark

How much faster the strategy grew than its benchmark, in percentage points a year after trading costs. If the strategy grew 8.5% a year and the benchmark 7.0%, the figure is +1.5 points.

A point a year sounds small, but over 20 years it adds about a fifth to the final value. Before you get excited, look at the luck test beside it and at the two volatilities in the table: a strategy that takes more risk should grow faster, and that is not skill.

## Growth a year
id: growth_a_year
wiki: Compound annual growth rate
terms: -

The compound yearly growth of each strategy over the test, after trading costs: the steady rate that leads from the first value to the last. This is what an investor would have earned, apart from tax.

Compare the rows and pay little attention to the absolute level, which depends on the years covered. Check volatility and drawdown beside it, because faster growth is often just more risk.

## Information ratio
id: information_ratio
wiki: Information ratio | Tracking error
terms: information ratio

The average gain over the benchmark divided by how much that gain varies, both per year. It measures how steadily a strategy beats its benchmark, just as the Sharpe ratio measures how steadily a portfolio beats cash.

A value of 0.5 held for many years is considered good, and 1.0 is rare. It uses plain averages of daily returns, while the headline uses compound growth. When the two strategies have different volatilities, the two figures can therefore have opposite signs.

## Tracking error (active risk)
id: tracking_error
wiki: Tracking error | Active management
labels: Tracking error
terms: tracking error | active risk

How far a portfolio's returns stray from its benchmark, measured as the standard deviation of the difference and given per year. An index fund has almost none; a fund that picks its own shares may have 3% to 6%.

It is not a measure of loss: a portfolio can have a high tracking error because it did much better. It shows how different the ride is from the benchmark's. A tracking error of 3% means that in about two years out of three the gap is smaller than 3 points either way.

## Turnover a year
id: turnover
wiki: Transaction cost
labels: Turnover a year by cost multiplier
terms: turnover

How much of the portfolio is replaced each year, counting one side of each trade. At 100%, trades worth the whole portfolio are made once a year; at 20%, a fifth of it changes hands.

It drives costs and, in many countries, tax. Each 100% of turnover at 10 basis points costs about 0.2% a year here, because both the sale and the purchase are charged. A method that only wins with very high turnover rarely survives in practice, where prices also move against you as you trade.

## Costs a year
id: costs_a_year
wiki: Transaction cost
terms: -

What the trades cost per year, as a share of the portfolio. It is already taken out of the growth figures, so do not subtract it again.

Compare it with the gain over the benchmark. If the costs are nearly as large as the gain, the result hangs on the cost you assumed: raise the trading cost to 20 or 30 basis points and see whether the advantage is still there.

## Years tested
id: years_tested
wiki: Sample size determination
labels: Years
terms: -

How many years the test covers once the first decisions could be made. It is shorter than the history you asked for, because every method needs some past data before it can start.

Ten years sounds long, but it holds only a few changes between good and bad markets. Differences between strategies below one or two points a year usually cannot be told from luck over that time.

## Trading cost
id: trading_cost
wiki: Transaction cost | Basis point
labels: Trading cost (basis points, one way) | Trades
terms: trading cost | trading costs | transaction costs | ~cost | ~costs

What it costs to buy or sell, in hundredths of a percent of the amount traded. At 10 basis points, selling 1,000 of one asset and buying 1,000 of another costs 1 each time, 2 in total. It stands for fees, the gap between buying and selling prices, and the effect of your own order on the price.

10 is fair for large funds and shares traded through a cheap broker. Use 20 to 50 for small companies, emerging markets or cryptocurrencies. A strategy that looks good at 10 and poor at 30 is fragile.

## Basis point
id: basis_point
wiki: Basis point
terms: basis point | basis points | bp

One hundredth of a percentage point: 100 basis points make 1%. The word avoids confusion. If a rate of 4% "rises by 1%", it could become 4.04% or 5%; if it rises by 100 basis points, it is 5%.

Costs and small differences in return are usually given this way. 10 basis points of 100,000 is 100. A fund that charges 50 basis points a year takes 0.5% of your money each year, which over 30 years adds up to about 14% of the final amount.

## Base portfolio
id: base_portfolio
wiki: Asset allocation
labels: The base portfolio | Base portfolio: *
terms: base portfolio | base mix | base weights

The mix that a method starts from and is compared with. Some methods do not choose a portfolio from nothing; they adjust one you already have, for example by stepping out of an asset for a while or by harvesting its tax losses.

You can use the best mix of your last frontier run or equal weights. The frontier's mix was fitted on much of the same history, so it knows the ending. That flatters both the method and its benchmark, but not the difference between them, which is what you should look at.

## Your frontier run's best mix
id: frontier_mix
wiki: Hindsight bias
terms: -

Uses the portfolio with the highest deflated Sharpe ratio from the Frontier page, or the maximum Sharpe or minimum-variance portfolio when there is none. It is offered only when the frontier was computed for the same assets and currency.

It shows how a method would work on the portfolio you are really considering. Because that mix was chosen with knowledge of these years, the growth lines are higher than anyone could have earned. Compare them with each other, or choose equal weight for a cleaner test.

## Weights at the latest month end
id: latest_weights
wiki: Asset allocation
terms: -

What each version of the method would hold now, based on prices up to the last month end. Each column is one strategy and adds up to 100%.

It is the practical answer to the question of what the method tells you to do. Before acting on it, see how different the columns are: if the method and its benchmark hold nearly the same mix today, the choice between them hardly matters at present.

## How to read this, and the evidence
id: reading_guide
wiki: Evidence-based practice
terms: -

A short explanation of the lines and tables on this page, the studies that the method comes from, and remarks about the data used in this run.

The links lead to the original papers. Published gains are usually larger than what later investors got, and several of these methods showed no significant gain when others tested them. The text says so where that is known.

## Bull and bear markets
id: bull_bear
wiki: Market trend
labels: bull | bear | Each asset's regime week by week: blue bull, red bear (labelled walk-forward)
terms: bull market | bear market | bear markets | bullish | bearish | bull regime | bear regime

A bull market is a long stretch of mostly rising prices, a bear market one of mostly falling ones. The words are said to come from how the animals attack: a bull thrusts its horns upwards, a bear swipes its paw down.

Newspapers often use a fall of 20% from the peak as the start of a bear market. The regimes method uses a statistical definition instead: it sorts days into two groups by their recent losses and swings, and calls the group with the better average return the bull regime.

## Jump-model regimes
id: regimes
wiki: Market trend | Hidden Markov model
link: [Shu, Yu and Mulvey 2024](https://doi.org/10.1057/s41260-024-00376-x)
labels: Regimes
terms: jump model | regimes | regime

Markets seem to switch between calm rising phases and rough falling ones. A statistical jump model looks at each asset's recent losses and swings, sorts the days into two such phases, and charges a penalty for every switch, so that it does not change its mind at every wobble.

The strategy holds an asset while its phase is good and moves its share to cash while it is bad. It mostly helps by avoiding part of the long declines, so expect a smaller drawdown first and extra growth only when a long bear market falls within the test. In a rising market with short dips, it loses ground by coming back late.

## Regime overlay
id: regime_overlay
wiki: Market timing
terms: -

The strategy itself: your base portfolio, except that any asset whose regime is bearish is sold and its share kept in cash until the regime turns. The trade happens after the delay you set, and the weights are reset once a month.

Look at how it behaves in the falls, not only at the end point. If its line is flatter in the bad years but ends lower, the method has reduced risk at a price. Whether that is a good deal shows in the Sharpe ratio and the drawdown.

## Choose the penalty at each refit
id: choose_penalty
wiki: Hyperparameter optimization | Cross-validation (statistics)
terms: -

Lets the model choose its own patience. Once a year it tries several penalties on the years before, and keeps the one whose in and out rule had the best Sharpe ratio. It never looks at the future while doing so.

This follows the published method. The alternative, a fixed penalty, is simpler, but then you have to choose the number yourself, and choosing it after seeing the result is cheating. The luck test counts all the penalties tried.

## Jump penalty
id: jump_penalty
wiki: Regularization (mathematics)
labels: Jump penalty (when not chosen) | Penalty
terms: jump penalty

What the model pays, in units of its own fit, for changing its mind between bull and bear. A low penalty reacts to every setback and trades a lot; a high one waits for strong evidence and stays with a phase for years.

The slider is used only when the penalty is not chosen automatically. In the table, the column shows the value in use for each asset now. In the original study, usual penalties led to less than one switch a year.

## Training window
id: training_window
wiki: Training, validation, and test data sets
labels: Training window (years)
terms: training window | training years

How many years of history the model studies each time it is fitted. It should cover at least one bad market, or the model has no idea what a bear phase looks like.

Eight years is the default. Longer windows see more kinds of markets, but fewer years are then left for the test itself. For assets with a short history, such as cryptocurrencies, the model starts with at least three years.

## Delay
id: delay
wiki: Slippage (finance)
labels: Delay (days)
terms: -

The number of days between the signal and the trade. The signal is computed from a day's closing price, and nobody can trade at that same price after knowing it, so one day is the realistic minimum.

Set it to 0 to see how much a backtest can be flattered by such a small unfairness, and to 3 or 5 to see whether the method would survive a slower investor. If a few days ruin the result, the strategy depends on a speed you may not have.

## Regime now
id: regime_now
wiki: Market trend
labels: Now @ method_regimes
terms: -

The phase that the model sees for this asset today, bull or bear, using prices up to the latest day.

Treat it as a description of recent weeks and not as a prediction. The model notices a change only after it has begun, so it is late at every turn, both on the way down and on the way up. The next column shows how long the present phase has lasted.

## Since
id: regime_since
wiki: Market trend
terms: -

The day on which the present regime began, as the model labelled it at the time.

Regimes that began only days ago are the least certain, because a few better or worse days can still reverse the label. A phase that has lasted for many months is well established, although nothing in the model says how much longer it will go on.

## Time bullish
id: time_bullish
wiki: Market trend
terms: -

The share of days on which the model labelled this asset as being in a bull regime. The rest of the time the strategy held cash instead.

Share indices are typically bullish 70% to 85% of the time. A much lower figure means that you would have been out of the asset for long stretches, so the result depends heavily on what cash paid and on whether the big recoveries were caught.

## Switches a year
id: switches
wiki: Transaction cost
terms: -

How many times a year the model changed between bull and bear for this asset. Each switch means selling or buying the whole position.

Fewer than one or two a year is what the published method aims for. If you see many more, the asset may be too jumpy for the penalties on offer, and trading costs will eat into the result. A higher jump penalty makes the model more patient.

## The in and out rule on one asset
id: in_out
wiki: Market timing
labels: In/out | In/out growth | In/out Sharpe | In/out drawdown
terms: in/out rule

The regime rule applied to this asset alone: fully invested in its bull regime, fully in cash in its bear regime. These columns show how that would have done in growth, in return for risk, and in the largest fall.

Compare each figure with the Hold column beside it. A rule that works should improve the drawdown for most assets and not cost much growth. If it helps one asset and hurts the others, the success was probably luck.

## Holding the asset
id: hold
wiki: Buy and hold
labels: Hold growth | Hold Sharpe | Hold drawdown
terms: -

Simply keeping the asset the whole time, with no rule at all. These columns are the benchmark for the in and out columns next to them.

For most broad share indices, holding is hard to beat on growth, because a rule that steps out also misses some of the best days. The fair question is whether the rule gives you enough of a smaller drawdown for the growth it gives up.

## Tax-loss harvesting
id: taxloss
wiki: Tax loss harvesting | Capital gains tax
link: [Chaudhuri, Burnham and Lo 2020](https://doi.org/10.1080/0015198x.2020.1760064)
labels: Tax harvesting
terms: tax-loss harvesting | harvesting

Selling an investment that stands at a loss so that the loss lowers your tax bill, then buying it back or buying something similar. The portfolio stays nearly the same, and the tax you save stays invested.

It works only where gains are taxed and you have gains elsewhere to set the losses against. Mostly it puts tax off instead of removing it, because the shares you buy back have a lower cost and a larger gain later. The benefit is greatest in the first years and while new money keeps coming in. This page is a simplified model and not tax advice.

## Tax alpha
id: tax_alpha
wiki: Tax loss harvesting | Internal rate of return
labels: Tax alpha after the final sale
terms: tax alpha

The extra return a year from harvesting, after everything is sold at the end and the last tax is paid. Both portfolios receive the same contributions, so the difference comes from tax alone.

It can be small or even negative, because the final sale brings back much of the tax that was put off. It grows if losses are credited at a high rate and gains taxed at a low one. Your own result depends on your tax rates, on the path of prices, and on whether you ever sell.

## Before the final sale
id: before_final_sale
wiki: Tax deferral
terms: before the final sale

The same comparison while everything is still invested, before the tax on the final sale. It is the larger of the two figures, because the postponed tax has not been paid yet.

It is the better guide if you will not sell for decades, or if your heirs or a charity will never pay that tax. If you plan to sell soon, look at the figure after the final sale instead. The truth for most people lies between the two.

## Losses harvested
id: losses_harvested
wiki: Capital gain
terms: losses harvested

The total of all losses that were realised by selling, in money. It includes losses on small purchases that happened to be made just before a dip.

A large figure is not a bad sign here: these are losses on paper that were turned into tax credits while the portfolio stayed invested. What counts is the credit they earned and when, since a credit in the first years has the longest time to grow.

## Tax credits
id: tax_credits
wiki: Capital gains tax
labels: Tax credit | Tax credits banked each year
terms: tax credit | tax credits

The tax saved by the harvested losses: each loss multiplied by the short-term or long-term tax rate, depending on how long that purchase was held. The model reinvests it at once.

It assumes that you have enough gains elsewhere to use every credit in the same year. Many people do not; tax rules then often let losses be carried forward, which is worth less. The chart shows that most credits come in years of falling prices.

## Initial investment
id: initial_investment
wiki: Investment
terms: -

The amount put in on the first day, split according to the base portfolio. The currency is your base currency, and the size does not change the percentages, only the amounts of money shown.

What does matter is its size compared with the monthly contributions. A large first sum soon stands far above its cost, after which there is little left to harvest. Regular new money creates fresh purchases near today's price, and those are the ones that can fall below cost.

## Monthly contribution
id: monthly_contribution
wiki: Dollar-cost averaging
terms: -

New money invested every month at the base weights. Each contribution is recorded as a purchase of its own, with its own cost, so it can be sold at a loss even when the portfolio as a whole is ahead.

This is what keeps harvesting alive after the first years. Set it to 0 to see how the benefit fades for someone who invests once and waits. With contributions, the average cost of the holdings also smooths out over good and bad months.

## Short-term tax rate
id: short_tax
wiki: Capital gains tax
labels: Short-term tax rate (%)
terms: -

The tax on gains from investments held for less than the period set below, and the rate at which such losses are credited. In the United States these gains are taxed like wages; the default of 35% follows the study behind this page.

Enter the rate that applies to you. Many countries make no difference between short and long holdings; then set both rates to the same number. Where private capital gains are not taxed, set both to 0, and harvesting is worth nothing.

## Long-term tax rate
id: long_tax
wiki: Capital gains tax
labels: Long-term tax rate (%)
terms: -

The tax on gains from investments held longer than the period set below. Several countries charge less on these to reward patience; 15% is the rate for most people in the United States.

The gap between this rate and the short-term one is worth money: a loss credited at 35% and a later gain taxed at 15% leaves you ahead even after everything is sold. With equal rates, harvesting only postpones tax.

## Long-term after
id: long_after
wiki: Capital gains tax
labels: Long-term after (days)
terms: -

How long a purchase must be held before the long-term rate applies. In the United States it is more than one year, which is 365 days here.

It decides how a harvested loss is credited: a purchase that falls below its cost within the period earns the higher short-term credit. Look up the rule where you live. Some countries have longer periods, and some free a gain from tax altogether after a number of years.

## Wash-sale rule
id: wash_sale
wiki: Wash sale
labels: Wash sales
terms: wash-sale rule | wash sale | wash-sale

A rule that stops you from claiming a loss when you buy the same thing back too quickly. In the United States the loss is not allowed if you buy the same or a nearly identical security within 30 days before or after the sale.

When it is on, the money from a sale waits a month in cash before the asset is bought back. That costs you whatever the asset does in that month, good or bad. Many investors buy a similar but not identical fund in the meantime. Rules differ by country and by kind of asset.

## Harvest threshold
id: harvest_threshold
wiki: Tax loss harvesting
labels: Harvest losses larger than (%)
terms: -

How far a purchase must have fallen below its cost before it is sold. At 0, any loss that pays for the trades is taken; at 10, only falls of more than 10% count.

A low threshold catches more losses, but uses up small ones that might have grown and trades more often. A high one waits for big falls and may miss losses that recover. The model also checks that the credit is larger than the cost of selling and buying back.

## With harvesting
id: with_harvesting
wiki: Tax loss harvesting
labels: Lead of harvesting | Value with harvesting over value without, before the final sale
terms: -

The portfolio that sells its losing purchases, collects the tax credits and reinvests them. The chart shows how far its value is ahead of the same portfolio without harvesting, before the final tax.

A line that climbs in falling markets and then flattens is the usual shape: credits come when prices drop, and little is left to harvest once most purchases are well above their cost. Dips in the line come from the month in cash after each sale.

## Without harvesting
id: without_harvesting
wiki: Buy and hold
terms: -

The same contributions in the same mix, never sold until the end. It is the benchmark that shows what harvesting added.

It pays no tax along the way and almost no trading costs. At the end it has the larger untaxed gain, and that is why the comparison after the final sale is the fair one for anybody who will sell some day.

## After-tax return a year
id: after_tax_return
wiki: Internal rate of return | Rate of return
terms: after-tax return

The yearly return on every amount you paid in, counted from the day you paid it, after selling everything and paying the tax. The technical name is the internal rate of return.

It treats each contribution fairly: money that was invested for one year counts for one year. That makes it the right measure for savings plans, and different from the growth figures on the other pages, which follow a single sum from start to end.

## Final value after tax
id: final_after_tax
wiki: Capital gains tax
terms: -

What is left in your hands at the end, once every holding is sold and the tax on the gains is paid.

Compare the two rows: the difference is what harvesting was worth in money over the whole period. It is an amount of today's money only if prices in general did not rise, so for long periods remember that inflation has made each unit worth less.

## Final value
id: final_value
wiki: Market value
terms: -

What the portfolio is worth on the last day before any final tax. Part of it belongs to the tax office if you sell.

The gap between this figure and the value after tax is the tax you still owe. It is larger without harvesting if the cost of the holdings is lower, and the other way round, so do not compare strategies on this column alone.

## Harvests
id: harvests
wiki: Tax loss harvesting
terms: -

How many purchases were sold at a loss in the year. Each monthly contribution to each asset is a purchase of its own, so the number can be large.

Many harvests in a year point to falling prices, or to prices that moved up and down around the cost of recent purchases. Each one is a sale and a purchase you would have to carry out and record, so in practice this is work for software.

## Credit as a share of the portfolio
id: credit_share
wiki: Capital gains tax
labels: Credit / portfolio
terms: -

The year's tax credits divided by the value of the portfolio. It shows how much harvesting gave you that year, on the same scale as a return.

The figure is usually highest in the first years and close to zero later on, when most purchases stand far above their cost. An average over all years hides this fading, which is why the yearly table is worth reading.

## Tax lot
id: tax_lot
wiki: Cost basis
terms: tax lot | tax lots | lots

One purchase of one asset on one day, with its own price. If you buy the same fund every month, you own many lots, and each has its own gain or loss.

Tax rules often let you choose which lot you sell. That choice is what harvesting uses: it sells the lots that stand below their cost and keeps the ones with gains, although they are the same fund.

## Trading costs
id: costs
wiki: Transaction cost
link: [Ledoit and Wolf 2025](https://doi.org/10.1016/j.qref.2025.101962)
terms: -

A monthly strategy that thinks about costs before it trades. An ordinary optimiser jumps to the new best mix each month and pays for it; this one charges itself for every trade while choosing, so it moves only when the gain looks larger than the cost.

The idea is among the most dependable on this list, because costs are certain and forecasts are not. The gain depends on turnover: if the ordinary version trades a lot, there is much to save. It can still lag when the trades it skipped would have worked out well.

## Cost multiplier
id: cost_multiplier
wiki: Regularization (mathematics) | Trade-off
terms: cost multiplier | multiplier

How heavily trades are charged while choosing the mix. At 0 costs are ignored, at 1 they count at their real size, and above 1 the optimiser is more reluctant to trade than the costs alone would justify.

A value above 1 can make sense because the forecasts are noisy: many trades that look worthwhile are reactions to noise. The charts show the result for several values. Choose from a wide flat area, not from a single peak.

## Objective
id: objective
wiki: Mathematical optimization | Loss function
terms: -

What the monthly optimiser tries to achieve. Mean-variance balances expected return, taken from the average of the estimation window, against risk. Minimum variance ignores returns and looks only for the calmest mix.

Mean-variance trades more, since average returns change quickly, so there is more for the cost term to save. Minimum variance is steadier and leaves less to gain. Try both to see how much of the result comes from the forecasts.

## With the cost term
id: with_cost_term
wiki: Transaction cost
labels: Net growth over cost-blind rebalancing | With the cost term (x#)
terms: cost term

The strategy that takes trading costs into account when it chooses its weights. The number in brackets is the cost multiplier in use. The headline is its growth after costs minus that of the version that ignores costs.

Compare the turnover of the two rows first, then the growth. If turnover fell by half and the Sharpe ratio held up, the cost term did its job, even when one of the two happened to grow faster over these years.

## Without the cost term
id: without_cost_term
wiki: Transaction cost
terms: cost-blind

The same monthly optimisation, blind to costs while it chooses, although it still pays them afterwards. It shows what an optimiser from a textbook would do.

It often makes many small trades that achieve nothing and a few large ones that chase last month's winner. It is a benchmark, not a recommendation.

## Net Sharpe ratio by cost multiplier
id: net_sharpe_multiplier
wiki: Sharpe ratio | Hyperparameter optimization
terms: net Sharpe ratio

The Sharpe ratio after costs for each multiplier that was tried. The left end ignores costs, and further right the strategy trades less and less.

A gentle hill or a flat stretch means that any sensible value would have done. A jagged line means that the differences are mostly chance. Each point counts as a try in the luck test, since you could have picked any of them.

## Decision-focused forecasts
id: dfl
wiki: Loss function | Regression analysis
link: [Butler and Kwon 2023](https://doi.org/10.1080/14697688.2022.2162432)
labels: Learned forecasts
terms: decision-focused learning | decision-focused forecasts

Forecasts of returns that are trained by the portfolio they lead to. Usual methods make the forecast error as small as possible and hope that the portfolio will be good. This one asks at once: which forecast would have led to the best portfolio?

The difference matters because some errors are harmless and others are expensive, such as a small mistake about two assets that move together. In the published study the gains were seen without trading costs and shrank once limits were added, so expect little here. The forecasts use only price trends.

## Trend features
id: trend_features
wiki: Momentum (finance) | Trend following
labels: Trend features (days) | * trend #d | 252 @ method_dfl | 126 @ method_dfl | 63 @ method_dfl | 21 @ method_dfl
terms: price trends

What the forecast looks at: each asset's average daily return over the last weeks or months. 252 days is about a year, 63 a quarter and 21 a month.

You can choose several at once, and the model learns how much weight each deserves. A positive weight means that past winners are expected to go on winning, a negative one that they are expected to fall back. More features fit the past better and the future not necessarily.

## First training
id: first_training
wiki: Training, validation, and test data sets
labels: First training (months)
terms: -

How many months of history the model studies before it makes its first decision. After that it is fitted again once a year on everything known by then.

A longer first period gives steadier coefficients and leaves fewer years for the test. With three years there are 36 monthly examples for each asset, which is little for learning anything about returns; the ridge setting is there to keep the model modest.

## Ridge
id: ridge
wiki: Ridge regression | Regularization (mathematics)
terms: ridge | ridge penalty

A brake on the model: it pulls the learned coefficients towards zero, so that the model cannot make bold claims from thin evidence. At 0 there is no brake, and larger values make the model more timid.

With noisy data, a model that is held back usually does better on new data than one that fits the past perfectly. If you raise it far enough, the forecasts stop mattering and the strategy approaches its starting mix.

## Decision-focused
id: decision_focused_series
wiki: Loss function
terms: -

The strategy whose forecasts were fitted to give good portfolio decisions. Each month its forecasts go into the same optimiser, with the same limits and costs as the other lines.

Compare it with least squares, which differs in nothing but the way the coefficients were learned. In the table of coefficients you can see how the two differ: the decision-focused ones take into account which assets move together.

## Least squares
id: least_squares
wiki: Least squares | Linear regression
terms: least squares | least-squares

The classic way to fit a forecast: choose the coefficients that make the sum of the squared errors as small as possible. It is more than 200 years old and still the first thing to try.

It treats an error in one asset like the same error in any other and does not know what the forecast is for. Here it is the benchmark for the decision-focused version. If the two lines are nearly the same, the way of learning made no difference.

## Decision cost
id: decision_cost
wiki: Loss function
terms: decision cost

How costly the forecasts were for the portfolio in the months of the test: the risk taken minus the return earned, before limits and trading costs. Lower is better, and a negative number means that the decisions paid off.

It is the measure that the decision-focused model was trained on, so it should win on this column at least. If it does not, what it learned from the past did not carry over. The limits can turn a better decision cost into the same final portfolio.

## Coefficient
id: coefficient
wiki: Coefficient | Regression analysis
labels: Coefficients at the last refit
terms: coefficient

The number by which a feature is multiplied in the forecast. A coefficient of 0.3 on the yearly trend means that an asset with a trend one point higher gets a forecast 0.3 points higher.

The sign tells you the direction, and the size how much the feature counts. Compare the two columns: large differences show where the two ways of learning disagree. Coefficients that change sign from year to year are a warning that the pattern is not real.

## Intercept
id: intercept
wiki: Y-intercept
labels: * intercept
terms: intercept

The part of the forecast that does not depend on any trend: what the model expects from the asset when its features are zero. It works like a base level for each asset.

It is learned from the average past return, held back by the ridge setting. A high intercept says little more than that the asset did well in the training years, so read it as a memory and not as a prediction.

## Diversity weighting
id: diversity
wiki: Stochastic portfolio theory
link: [Fernholz 2002](https://doi.org/10.1007/978-1-4757-3699-1)
labels: Diversity
terms: diversity-weighted | diversity weighting | stochastic portfolio theory

A rule from stochastic portfolio theory: hold a bit less of the largest positions and a bit more of the smallest than the market does, and reset once a month. No forecasts are needed.

The gain, if there is one, comes from rebalancing between assets that move apart, which sells what has risen and buys what has fallen. The theory was made for broad share markets with hundreds of companies. With a few assets of different kinds, read this page as a comparison between rebalancing and letting a mix run.

## Parameter p
id: parameter_p
wiki: Stochastic portfolio theory
terms: -

How strongly the weights are evened out. At 1 the strategy is the drifting market itself; at 0 every asset gets the same weight; in between, large holdings are trimmed; below 0 the smallest holdings get the most.

0.5 is the usual choice: it moves about halfway from the market to equal weight. The further from 1 you go, the more the strategy trades and the more it depends on small holdings recovering.

## Market capitalisations
id: market_cap
wiki: Market capitalization | Capitalization-weighted index
labels: Capitalisation | Market capitalisations (optional, any one unit, at the end date). Without them the benchmark is the base mix bought once and left to drift
terms: market capitalisation | market capitalisations

The value of all of a company's shares together: the price of one share times the number of shares. Indices such as the S&P 500 give each company a weight in proportion to it.

Fill in the figure for every asset if you want the benchmark to be a true market, such as five large companies. Any unit will do, as long as it is the same for all. Leave the table empty for funds, gold or bonds, and the benchmark is then your base mix, bought once.

## Diversity-weighted portfolio
id: diversity_weighted
wiki: Stochastic portfolio theory
labels: Diversity-weighted (p = #)
terms: -

The strategy with the value of p given in brackets. Its weights are the market's weights raised to the power p and scaled to 100%, and they are reset every month.

Several values are shown so that you can see whether the result depends on one lucky choice. If the lines for 0.5, 0 and −0.5 are ordered neatly, the effect is real for these assets and years; if they cross all the time, it is mostly noise.

## Drift (from rebalancing)
id: drift
wiki: Stochastic portfolio theory | Rebalancing investments
labels: Drift
terms: -

The part of the gain over the market that comes from rebalancing: buying what has fallen behind and selling what has run ahead, month after month, after costs.

The theory expects this part to go on as long as the assets keep moving apart and back together. It is the more dependable of the two parts. It is large when assets are volatile and do not move in step, and small or negative when one asset rises for years while the others stand still.

## Generating function
id: generating_function
wiki: Stochastic portfolio theory
terms: generating function

The part of the gain over the market that comes from a change in how concentrated the market became. When the largest holdings grow even larger, a strategy that holds less of them falls behind, and this part is negative.

It can go either way and tends to even out over very long times. If a good result comes mainly from here, you were lucky with the period: the big became smaller. If a bad one does, the drift may still have worked.

## Log return over the benchmark
id: log_return
wiki: Rate of return
labels: Log return over the benchmark a year: drift and generating function
terms: log return

The gain over the benchmark measured with logarithms, a way of writing growth in which yearly figures can simply be added. For small numbers it is nearly the same as the difference in percentage points.

It is used here because the gain then splits exactly into two parts, the drift from rebalancing and the generating function. The two bars add up to the total difference in growth.

## Signature portfolios
id: signatures
wiki: Rough path | Iterated integral
link: [Cuchiero and Möller 2025](https://doi.org/10.1137/24m1700223)
labels: Signatures
terms: signature portfolios | signature | iterated integrals

The signature of a price path is a list of numbers that describes its shape: not only how far it moved, but in which order things happened. Two assets that both gained 5%, one early and one late, have different signatures.

The strategy tilts your base portfolio towards assets whose shape was followed by good returns in the past. It is mathematically elegant and new. In an independent simulation the order of events added nothing beyond the size of the move, so compare it with the simpler Move only line before believing in it.

## Path window
id: path_window
wiki: Rough path
labels: Path window (days)
terms: -

How many recent trading days form the path whose shape is described. 63 days is about a quarter.

A short window describes the last few weeks and changes quickly, which leads to more trading. A long one captures slow trends. The window decides what "early" and "late" mean in the other features, so changing it changes the whole strategy and counts as another try.

## Signature (levels 1 and 2)
id: signature_levels
wiki: Rough path
labels: levels 1 and 2
terms: -

The full version of the strategy. Level 1 is how far the price moved over the window. Level 2 adds three features about the shape of the path: when the move came, how large it was regardless of direction, and whether the asset led or lagged the others.

The question on this page is whether level 2 earns its place. If this line does not clearly beat Move only, the simpler version is the better choice, because it has fewer coefficients that could have been fitted to noise.

## Move only (level 1)
id: move_only
wiki: Momentum (finance)
labels: level 1 only | Move only
terms: -

The same strategy with a single feature: how far each asset moved over the window. It is an ordinary momentum tilt, towards recent winners or, if the past taught it so, towards recent losers.

It is the control in the experiment. Whatever the full signature earns beyond this line is due to the shape of the path. Many clever strategies turn out to be a simple one in disguise, and a control like this is the way to find out.

## Move
id: feature_move
wiki: Momentum (finance)
labels: move
terms: -

How far the price went from the start of the window to its end, compared with the other assets. A positive coefficient means that the strategy favours recent winners.

It is the only feature of level 1. The bar for it is usually the easiest to interpret: a clear positive value is momentum, a clear negative one is a bet that recent moves will be undone.

## Time area
id: feature_time_area
wiki: Rough path
labels: time area
terms: -

Whether the gain came early or late in the window. It is the area between the price path and a straight line, and it is positive when most of the gain came near the end.

A positive coefficient means that a rise that is still going on is seen as a better sign than one that happened weeks ago and stalled. A plain trend figure cannot tell these two apart.

## Convexity
id: feature_convexity
wiki: Convex function
labels: convexity
terms: -

Half the square of the move: large when the price moved far, whether up or down. It lets the strategy treat extreme moves differently from ordinary ones.

One study found that most of what signatures seem to add comes from this simple feature and not from the order of events. A negative coefficient means that the strategy avoids assets that have just made a very large move.

## Lead-lag area
id: feature_lead_lag
wiki: Lévy process | Cross-correlation
labels: lead-lag area
terms: -

Whether this asset tended to move before the others or after them during the window. If gold rose first and shares followed, gold led.

If one asset really led another, the follower could be bought in time. In liquid markets such patterns are short-lived, since many people look for them, so a large coefficient here deserves the most doubt of all.

## Entropy pooling and CVaR
id: entropy
wiki: Kullback–Leibler divergence | Expected shortfall
link: [Meucci 2008](https://doi.org/10.48550/arXiv.1012.2848)
labels: Views and tail risk
terms: entropy pooling

A way to combine an opinion with history. Every past month keeps its returns, but some months are made more likely and others less, until history agrees with your view. Among all ways to do this, it takes the one that disturbs history the least. The portfolio then balances average return against the average of the worst losses.

The method can only be as good as the view. The backtest uses a simple one that was known at the time: assets that did better over the last year are expected to keep doing better. An independent test found no significant gain. Its real use is to show what your own view implies for the weights.

## Confidence in the views
id: view_confidence
wiki: Bayesian probability | Black–Litterman model
labels: Confidence in the views (%)
terms: -

How far history is bent towards the views. At 0% the views are ignored, at 100% history has to agree with them fully, and at 50% the result is halfway between.

Most people are too sure of their views, so a figure below 50% is a sensible habit. Watch how the weights respond: if a little more confidence turns the portfolio upside down, the view is doing more work than the data.

## Weight of tail loss
id: tail_weight
wiki: Expected shortfall | Risk aversion
terms: -

How much a unit of tail loss counts against a unit of average return when the mix is chosen. The goal is the average monthly return minus this number times the CVaR.

At 0 only the return matters and everything goes into the asset with the best average. At 0.2, the default, a mix must offer an extra 0.2 points of monthly return for each extra point of loss in its worst months. Higher values lead to calmer mixes.

## Scenarios from the last days
id: scenarios
wiki: Historical simulation (finance)
labels: Scenarios from the last (days)
terms: scenarios

How much history supplies the scenarios. Each is the return of all assets together over one month, taken from the last 2 to 5 years, with newer ones counting more.

A longer period includes more kinds of months, and above all more bad ones, which matter most for the tail. If the period holds no crisis, the method does not know that a crisis is possible, and the portfolio will look safer than it is.

## Your views for today
id: views_today
wiki: Black–Litterman model
terms: -

Your own expected return for one or more assets, in percent a year. The method finds the smallest change to history that would make your view true and shows the portfolio that follows.

Leave blank any asset you have no opinion about; its expected return then follows from how it moves with the others. Your views affect only the last column of the weights table and not the backtest, because views formed today would be hindsight there.

## With views
id: with_views
wiki: Momentum (finance)
labels: With momentum views
terms: momentum views | momentum view

The portfolio chosen after history has been reweighted to agree with the views. In the backtest the view is a ranking by the return of the last twelve months, leaving out the most recent one.

The line can differ from the one without views only because of that ranking. If the two are close, the view hardly changed the portfolio. If this one is lower, betting on last year's winners did not pay for these assets.

## Without views
id: without_views
wiki: Expected shortfall
terms: -

The same optimiser on the same past months with no opinion added, apart from giving newer months more weight. It is the benchmark that shows what the views were worth.

Both lines pay the same costs and obey the same limits. The line is not a neutral portfolio: with the average of a few years as its forecast, it can still make large bets on whatever did well.

## With your views
id: with_your_views
wiki: Black–Litterman model
terms: -

The weights that follow from the expected returns you typed in, for today. History is reweighted as little as possible to make your views come true, and the usual balance between return and tail loss is struck on the result.

Compare it with the column without views to see what your opinion does. If a note says that only a few effective scenarios are left, your view is so far from anything in the data that the result rests on a handful of unusual months.

## Effective scenarios
id: effective_scenarios
wiki: Entropy (information theory) | Diversity index
terms: effective scenarios

How many equally likely past months the reweighted history amounts to. If history starts with 127 and your views leave 40, most of the past had to be played down to make room for your opinion.

It is a measure of how unusual your view is. A small drop means that history often looked like this. A large one is a warning: either you know something that the past does not show, or the view is too extreme.

## Momentum
id: momentum
wiki: Momentum (finance) | Momentum investing
labels: momentum ranking
terms: momentum | momentum ranking

The tendency of assets that did well over the last months to go on doing well for a while, and of poor ones to stay poor. It has been found in shares, bonds, currencies and commodities.

It works on average and fails suddenly: after sharp turns such as spring 2009, last year's losers shoot up and momentum strategies lose a lot in weeks. The most recent month is usually left out, because over very short times the pattern tends to reverse.

## Conformal robust optimisation
id: conformal
wiki: Conformal prediction | Robust optimization
link: [Chenreddy and Delage 2024](https://doi.org/10.48550/arXiv.2403.04670)
labels: Calibrated worst case | worst month inside a set
terms: conformal

A cautious portfolio that prepares for the worst month within a set of plausible months. The size of that set is the clever part: it is not taken from theory but measured from how wrong the model's own past forecasts were.

It is a tool for sizing risk and not for earning more. Judge it by the coverage table: if you ask for a set that holds 80% of months, close to 80% should fall inside. When the normal-theory set misses that target and this one meets it, the method has done its job, whatever the growth lines show.

## Target coverage
id: target_coverage
wiki: Coverage probability | Prediction interval
labels: Target coverage (%) | Target
terms: coverage

How often the next month should fall inside the set of plausible months. At 80%, about one month in five may be worse than what the portfolio prepared for.

Higher coverage means a larger set, a more pessimistic worst case and a calmer portfolio. Very high values, such as 95%, leave few past months to learn the limit from, so the size of the set becomes uncertain itself.

## Calibration window
id: calibration_window
wiki: Conformal prediction
labels: Calibration window (months)
terms: -

How many past months are used to measure how far off the forecasts were. With 60, the limit comes from the errors of the last five years.

A short window adapts when markets become wilder or calmer. A long one gives a steadier limit, because it has more examples. The method assumes that recent months resemble the next one, which is roughly true in quiet times and wrong at the start of a crisis.

## Risk aversion of the unprotected mix
id: unprotected_aversion
wiki: Risk aversion
terms: -

How cautious the comparison portfolio is, the one labelled No protection. It uses the same forecasts in an ordinary mean-variance optimiser and has no worst-case set.

It affects only that one line. At low values the unprotected mix makes bold bets on last year's best asset; at high values it comes close to the protected ones. Use it to see how much of the protection could have been had by simply being more careful.

## Conformal set
id: conformal_set
wiki: Conformal prediction
labels: Conformal limit
terms: conformal set

The portfolio, or in the distance chart the limit, that uses the measured size of past forecast errors. The limit moves over time: it widens after months that surprised the model and narrows after calm ones.

In the chart each dot is a month. Dots above the line are months that fell outside the set. With a target of 80%, about one dot in five should be above it, spread over the years and not all in one place.

## Normal-theory set
id: normal_set
wiki: Chi-squared distribution | Normal distribution
labels: Normal-theory limit | normal theory
terms: normal-theory set

The same protection, with its size taken from a formula that assumes normally distributed returns and perfect estimates. Its limit is a flat line, because the formula does not learn from mistakes.

It is the benchmark. Real returns have fat tails and the estimates are never perfect, so this set usually holds fewer months than promised. The shortfall in the coverage table is the reason to measure instead of assume.

## No protection
id: no_protection
wiki: Modern portfolio theory
terms: -

An ordinary mean-variance portfolio on the same forecasts, with no worst case in mind. It takes last year's average returns at face value.

It usually swings far more than the two protected lines. In a period when one asset rises for years it can look brilliant, because it bet on that asset. Look at its drawdown before you envy its growth.

## What happened next month
id: what_happened
wiki: Prediction interval
terms: -

Each dot is one month: how far the real returns ended up from what had been forecast, taking into account how the assets usually move together. Higher means a bigger surprise.

A distance of 2 is ordinary for a few assets, and 5 is a shock. Look for clusters: several high dots in a row mean that the market had changed and the forecasts were slow to notice, which is when every kind of protection is tested.

## Distance from the forecast
id: distance_chart
wiki: Mahalanobis distance
labels: Distance of each month from its forecast, against the two limits
terms: -

The chart measures surprise. A plain difference in percent would not do, because 5% is a large surprise for bonds and a small one for bitcoin, so each difference is scaled by the asset's usual swings and by how the assets move together.

The two lines are the limits that the portfolios prepared for. Compare how many dots lie above each one with the target you set. The better limit is the one whose share of dots above it is closest to what was promised.

## Set
id: set_column
wiki: Coverage probability
terms: -

Which of the two ways of sizing the worst case the row describes: measured from past errors (conformal) or taken from the normal distribution.

Read each row from left to right: what was promised, what was delivered, how large the limit was on average, and over how many months. The number of months matters, because with fewer than about 50 the share inside can miss the target by several points through chance alone.

## Months inside
id: months_inside
wiki: Coverage probability
terms: -

The share of months in the test that really fell within the set. It is the delivered coverage, to be compared with the target beside it.

Clearly below the target means that the portfolio was less protected than it claimed. Clearly above means that it was more cautious than you asked for, which costs return. A few points either way are normal over ten years.

## Average limit
id: average_limit
wiki: Mahalanobis distance
terms: -

The average size of the set over the test, on the same scale as the distance chart. A larger limit prepares for bigger surprises.

If the conformal limit is larger than the normal one, the past forecasts were worse than theory says they should be, which is the usual finding. The gap is a measure of how much a textbook formula would have underestimated the risk.

## Months
id: months_tested
wiki: Sample size determination
terms: -

How many months the coverage was counted over. Every month after the first training years gives one test.

With 100 months and a target of 80%, chance alone moves the delivered share by about 4 points in either direction. Differences smaller than that say nothing about which set is better.

## Nonlinear covariance shrinkage
id: shrinkage
wiki: Shrinkage (statistics) | Estimation of covariance matrices
link: [Ledoit and Wolf 2022](https://doi.org/10.3150/20-BEJ1315)
labels: Covariance shrinkage | Nonlinear shrinkage
terms: nonlinear shrinkage

A finer way to correct a noisy covariance estimate. Ordinary shrinkage pulls everything towards one simple picture by the same amount. The nonlinear version splits the risk into separate factors and corrects each by its own amount, since the smallest ones are the most distorted.

It pays off with many assets and few observations; published tests find about 0.01 to 0.02 more Sharpe ratio with 30 to 100 shares. With a handful of assets, all three lines here will nearly coincide, and that is the correct result. Compare volatility rather than growth, since lower risk is all it aims for.

## Nonlinear (QIS)
id: qis
wiki: Shrinkage (statistics) | Eigenvalues and eigenvectors
terms: QIS

The minimum-variance portfolio built on nonlinear shrinkage. QIS stands for quadratic-inverse shrinkage, the formula published by Olivier Ledoit and Michael Wolf in 2022.

Its weights should be less extreme than those from the raw sample. A method like this is judged by the risk that is actually realised later: if its volatility is lowest among the three, even by a hair, the correction worked.

## Volatility of each principal factor
id: principal_factor
wiki: Principal component analysis | Eigenvalues and eigenvectors
labels: Volatility of each principal factor under the three estimates | factor
terms: principal factor | principal factors

The risk of your assets, split into independent sources. The first factor is the biggest common movement, often the share market as a whole; the last ones are combinations of assets that almost cancel out.

Those last factors are the dangerous ones: they look nearly free of risk in the sample, so an optimiser puts a lot of money on them. Shrinkage raises their bars and lowers the tallest. The larger the correction, the less the raw data could be trusted.

## Hierarchical risk parity and Schur
id: hrp
wiki: Hierarchical Risk Parity | Schur complement
link: [López de Prado 2016](https://doi.org/10.3905/jpm.2016.42.4.059)
labels: Risk tree
terms: hierarchical risk parity

Portfolio building by family tree. Assets that move alike are placed next to each other, the list is split in two again and again, and at every split the calmer half gets more money. No large calculation has to be inverted, so small errors cannot blow up into extreme weights.

Marcos López de Prado proposed it in 2016. A later refinement by Peter Cotton, named after the Schur complement, adds a dial that brings back what the tree ignores: how the two halves move together. Independent tests find it solid, but not reliably better than other ways of spreading risk.

## Schur dial
id: schur_dial
wiki: Schur complement
labels: dial #
terms: dial

Slides between two ways of building a portfolio. At 0 it is pure hierarchical risk parity, which ignores how the two halves of each split move together. At 1 it takes that fully into account and becomes the minimum-variance portfolio.

Values in between trade robustness for precision: further right the portfolio uses more information, and more of the noise in it. The charts show each setting. If the results hardly change along the dial, leave it at the simple end.

## Hierarchical risk parity (dial 0)
id: hrp_series
wiki: Hierarchical Risk Parity | Hierarchical clustering
terms: -

The original method: split the ordered list of assets in half, give each half money in inverse proportion to its risk, and repeat inside each half until single assets are left.

It always spreads money over all assets, which is its main strength. When the benchmark puts nearly everything in one calm asset, this line holds a little more of the others and will grow faster in good years, for that reason alone.

## Schur (between tree and minimum variance)
id: schur_series
wiki: Schur complement
labels: Schur (dial #)
terms: -

The version with the dial at the number in brackets. The tree still decides the order, but each split now takes into account how the two sides move together, to the degree set by the dial.

With the dial at 1 it equals the minimum-variance portfolio, apart from your weight limits, so the two lines should lie almost on top of each other. That is a check that the calculation is right.

## Net Sharpe ratio by dial
id: sharpe_by_dial
wiki: Sharpe ratio
terms: -

The Sharpe ratio after costs at each setting of the dial, from the pure tree on the left to minimum variance on the right.

A steady slope tells you that one end suited these years better. It does not tell you why: the pure tree often wins simply because it held more of the riskier assets while they rose. Look at the volatility chart next to it for that part of the story.

## Volatility by dial
id: volatility_by_dial
wiki: Volatility (finance)
terms: -

The volatility that each setting really had in the test. By design it should fall as the dial moves towards minimum variance.

If it does fall, the extra information was useful. If it rises somewhere on the way, the relations between the assets changed after they were measured, and the simple tree was the safer choice. Note the scale: the differences are often only a tenth of a percentage point.

## Correlation with similar assets side by side
id: correlation_tree
wiki: Hierarchical clustering | Heat map
labels: Correlation, with similar assets side by side
terms: -

The correlation of every pair, with the assets arranged in the order of the tree, so that those that move alike are neighbours. The stronger the colour, the more closely two assets move together.

Blocks of strong colour along the diagonal are families, such as shares or government bonds. The tree works best when such families are clear. If the whole picture has one colour, there are no families to find and the splits are arbitrary.

## Causal graph portfolio
id: causal
wiki: Causal graph | Exploratory causal analysis
link: [Muthu 2026](https://doi.org/10.48550/arXiv.2611.39911)
labels: Causal links
terms: causal graph

Correlation says that two assets move together; a causal graph tries to say which one moves the other. The method learns the direction of the links from weekly returns, drops the weak ones, and builds the calmest portfolio that follows from what is left.

The arrows rest on a strong assumption: that nothing outside the graph moves two assets at once. In markets something always does, such as interest rates or the mood of investors. Read the graph as a description of the data and not as proof of cause and effect. The one careful published test found no significant gain.

## Learn from the last weeks
id: learn_weeks
wiki: Vector autoregression
labels: Learn from the last (weeks)
terms: -

How many weeks of returns the graph is learned from. 208 weeks are four years.

Finding directions needs far more data than measuring correlation, so short windows give graphs that change from month to month. Long ones mix together different times in which the links may have been different. If the arrows flip when you change this setting, do not build a story on them.

## Keep links with |t| above
id: min_t
wiki: T-statistic | Statistical significance
terms: -

How strong the evidence for a link must be before it is kept. The t-statistic is the size of the link divided by its margin of error; above 2 is the usual line for "probably not zero".

With many pairs of assets, a few links pass 2 by chance alone. Raise the bar to 3 or more to keep only the most solid ones. If nothing is left, the honest reading is that this data shows no clear directions.

## t-statistic
id: t_statistic
wiki: T-statistic
terms: t-statistic | \|t\|

The size of an effect divided by its margin of error. A value of 3 means that the effect is three times as large as the typical error of measuring it, in either direction.

As a rough guide, below 2 the effect could easily be zero, and above 3 it is fairly solid, if only one thing was tested. Here many links are tested at once, so treat values between 2 and 3 with caution.

## Links between the assets
id: links_chart
wiki: Directed acyclic graph
labels: Links the data supports now, from cause to effect
terms: -

Each arrow points from the asset that seems to move first to the one that reacts. Thicker arrows are stronger effects. Blue arrows act within the same week, orange ones a week later.

Many arrows leaving one asset mean that it acts as a source of shocks for the others, or that it stands in for something outside the picture, such as interest rates. The graph is learned again every few months, so look at it from time to time to see which links last.

## Moves it the same week
id: same_week
wiki: Structural equation modeling
labels: same week
terms: same-week

A link that acts within one week: when the first asset moves, the second one moves in the same week, over and above what other causes explain.

The direction comes from a subtle clue in the shape of the returns, not from timing, since both moves happen in the same week. That makes these arrows the least certain part of the graph. The size of the link is usually more reliable than its direction.

## Leads it by a week
id: next_week
wiki: Granger causality | Vector autoregression
labels: next week
terms: next-week

A link across time: a move in the first asset this week goes together with a move in the second one next week. Economists call this Granger causality, although it is about prediction more than about cause.

Such links are rare in liquid markets, because anyone who saw one would trade on it until it disappeared. An asset can also be linked with its own past week. Expect these arrows to come and go.

## Causal covariance
id: causal_covariance
wiki: Structural equation modeling | Covariance matrix
terms: causal covariance

The minimum-variance portfolio built on the risk picture that the graph implies. Links that were too weak to keep count as zero, which cleans the estimate much as shrinkage does.

Any difference from the correlation line comes from the links that were dropped or kept. The two are usually close. If this one has a lower volatility over many years, the graph found real structure.

## Correlation covariance
id: correlation_covariance
wiki: Covariance matrix
terms: correlation covariance

The same portfolio on the ordinary covariance of the same weeks, with Ledoit-Wolf shrinkage. It is the benchmark: it knows how strongly assets move together but nothing about direction.

For building a portfolio, direction may not be needed at all, since risk depends only on moving together. That is why causal methods have to show a better estimate of risk, not just an interesting graph.

## From (the cause)
id: link_from
wiki: Causality
labels: From @ method_causal
terms: -

The asset at the start of the arrow, the one whose move comes first in the logic of the graph.

It need not be the true origin. If oil prices drive both an energy share and an airline, but oil is not among your assets, the graph may draw an arrow between the two shares instead. Adding the missing asset can change the picture.

## To (the effect)
id: link_to
wiki: Causality
labels: To
terms: -

The asset at the end of the arrow, the one that reacts. An asset with many incoming links is explained well by the others and adds less diversification than it seems to.

An asset that nothing points to moves for reasons of its own, at least as far as this data shows. Such assets are often the most valuable for lowering risk.

## When
id: link_when
wiki: Granger causality
terms: -

Whether the effect shows up in the same week or in the following one. Same-week links describe how a shock spreads at once; next-week links describe an echo.

Only next-week links could, in principle, help to predict anything, and they are the ones most likely to vanish once you rely on them.

## Effect of a 1% move
id: link_strength
wiki: Regression analysis
labels: Effect of a 1% move (%)
terms: -

How much the second asset moved, on average, when the first one moved by 1%, with other causes held constant. A value of 0.62 means 0.62%; a negative value means the opposite direction.

Keep the volatility of the two assets in mind: an effect of 1.75 from a calm bond fund on a cryptocurrency is small compared with the cryptocurrency's own swings. The t-statistic in the next column tells you how sure the figure is.

## Goals-based planner
id: goals
wiki: Dynamic programming | Target date fund
link: [Das et al. 2019](https://doi.org/10.1007/s10287-019-00351-7)
labels: Goal planner
terms: goals-based | goal planner

Planning for an amount by a date instead of for the best return. Each year the planner looks at how much money there is and how much time is left, and picks the mix with the best chance of reaching the goal.

It takes more risk when you are behind and less once the goal is within reach, which a person finds hard to do under stress. It raises the chance of success, not the expected wealth, and it pays for this with less upside and sometimes worse bad cases. All results are simulations built from past returns.

## Starting amount
id: starting_amount
wiki: Investment
terms: -

The money you have today for this goal. Leave out what you need for emergencies or for other plans.

Together with the yearly additions and the goal, it decides how hard the task is. If the goal can nearly be reached by saving alone, the planner takes little risk. If it is far away, the planner has to gamble, and it may be wiser to save more, wait longer or lower the goal.

## Added each year
id: yearly_addition
wiki: Saving
terms: -

What you put in at the end of each year. The model keeps it the same every year and does not adjust it for inflation.

It is often the strongest lever you have. Compare the chance of success after adding 10% more each year with what the best investment mix can achieve: for short horizons, saving more beats investing better.

## Goal
id: goal
wiki: Financial planner
labels: Goal (0 = what the middle mix reaches half the time) | goal
terms: -

The amount you want to have at the end. The planner counts a future as a success if it ends at this amount or above, and as a failure if it ends below, even by a little.

With 0 the app picks a goal that a middle-of-the-road mix would reach half of the time, so that you can see how the method works. For a real plan, enter your own number, and think in future prices: 100,000 in 20 years buys about as much as 67,000 today if prices rise by 2% a year.

## Years to go
id: horizon
wiki: Compound interest
terms: -

How many years are left until the date of the goal. The planner makes one decision at the start of each.

More time helps in two ways: money has longer to grow, and a bad year can still be made up. It also widens the range of outcomes. In the last year or two the planner usually becomes very cautious or very bold, depending on whether the goal is already in hand.

## Pull expected returns together
id: pull_returns
wiki: Shrinkage (statistics) | Regression toward the mean
labels: Pull expected returns together (%)
terms: -

Moves each asset's expected return towards the average of all of them. At 0% the past averages are used as they are; at 100% every asset is expected to earn the same, and only their risks differ.

Past winners rarely keep all of their lead, so some pull is wise, and half is the default. Without it, a plan that includes an asset with a spectacular past, such as bitcoin, promises far too much.

## Goal planner's chance
id: planner_chance
wiki: Probability | Monte Carlo method
terms: -

The share of simulated futures in which the planner reached the goal. With 4,000 futures and 2,800 successes it is 70%.

Read it together with the chance of the best fixed mix beside it. The difference between the two is more trustworthy than either number alone, because both rest on the same guesses about the future. A plan with less than about 70% probably needs more saving or more time, not a cleverer mix.

## Best fixed mix's chance
id: fixed_chance
wiki: Probability | Monte Carlo method
terms: -

The share of simulated futures in which the best single mix, chosen once and held throughout, reached the goal.

It is a strong benchmark, because the mix was selected for this goal, not taken at random. What the planner adds is flexibility alone. If the two chances are nearly equal, a simple fixed plan will do, and it is much easier to follow.

## Chance of the goal over the best fixed mix
id: chance_over_fixed
wiki: Percentage point
terms: -

How many percentage points the planner adds to the chance of success. If it reaches the goal in 70% of futures and the best fixed mix in 50%, the figure is +20 points.

The gain is largest for goals that are possible but not easy. For a very easy or an impossible goal, no plan makes a difference. Remember that it is a chance in a model: real markets will not follow the simulated futures, though the ranking of the plans is likely to hold.

## Best fixed mix
id: best_fixed_mix
wiki: Asset allocation
terms: -

One mix out of the fifteen that the plan can use, kept for the whole time: the one with the highest chance of reaching the goal. It is reset to its weights every month.

Note how risky it is. For ambitious goals the best fixed mix is often bolder than most people would choose, because a careful mix would certainly fall short. That shows how the size of the goal sets the risk, not your feelings about it.

## Glide path
id: glide_path
wiki: Target date fund
terms: glide path

A plan that starts with the riskiest mix and moves step by step to the safest one as the date approaches, whatever happens in between. Target date funds for retirement work this way.

It is easy to follow and protects the end of the journey. Its weakness is that it never looks at your money: it becomes cautious on schedule even if you are far behind, and stays bold early on even if you have already made it.

## Median wealth in simulated futures
id: median_wealth
wiki: Median | Monte Carlo method
labels: Median wealth in simulated futures, as a share of the goal
terms: -

The middle outcome of all simulated futures at the end of each year, compared with the goal: half did better and half did worse. The dotted line marks the goal.

The median says nothing about the spread. Two plans can have the same middle line while one of them fails badly in a tenth of cases, so look at the worst-tenth column in the table as well.

## The plan
id: plan_chart
wiki: Dynamic programming | Heat map
labels: The plan: how much risk to take, by year and by wealth
terms: -

The complete plan in one picture. Find the year along the bottom and your wealth as a share of the goal on the side; the colour tells you how volatile a mix to hold at that point.

Below the goal it asks for risk, and more of it the less time is left; near and above the goal it turns safe. The dark corner at the bottom right is the desperate zone: little time, little money, and only a bold bet can still succeed. In real life that is the moment to change the goal, not to gamble.

## Wealth as a share of the goal
id: wealth_axis
wiki: Wealth
labels: Wealth, share of the goal
terms: -

How much money you have compared with what you want in the end. At 50% you are halfway there, at 100% you have reached the goal already.

What counts as being on schedule depends on the time left. With ten years to go and regular savings, 40% may be comfortable; with one year to go, it is far behind. The colours in the chart show where the planner sees the border between the two.

## Year (of the plan)
id: plan_year
wiki: Time value of money
labels: Year | Year @ method_goals | #### @ method_taxloss
terms: -

The year that a row or column refers to: a calendar year in the tables of tax losses, and the number of years from today in the goal plan.

In the plan, year 1 is the decision you make now. Later years are not fixed in advance: which row of the plan you will be in depends on how your money has done by then.

## Chance of the goal
id: chance_column
wiki: Probability
terms: -

The share of simulated futures that ended at the goal or above, for each plan. The futures are made of three-month pieces of real history put together at random, so they include real crashes and real recoveries.

The margin of error from the simulation is about one or two points. The error from assuming that the future resembles the past is much larger, and nobody can put a number on it.

## Chance in the model
id: chance_model
wiki: Log-normal distribution | Geometric Brownian motion
terms: -

The chance that the planner expected when it worked out the plan, using a simplified world in which returns follow a smooth bell-shaped law.

It is shown as a check. If it lies close to the simulated chance next to it, the simplification did no harm. If the simulation is several points lower, real markets with their crashes make the goal harder than the model believed.

## Median outcome
id: median_outcome
wiki: Median
labels: Median, of the goal
terms: -

The middle result at the end, as a share of the goal. 110% means that half of the futures ended with more than 1.1 times the goal.

A plan can have a high chance of success and still a median barely above 100%, because it stops taking risk once the goal is safe. That is on purpose: it gives up money it does not need for certainty that it does.

## Worst tenth
id: worst_tenth
wiki: Percentile | Decile
labels: Worst tenth below
terms: worst tenth

The result that one future in ten falls below, as a share of the goal. 50% means that in the worst tenth of cases you end with less than half of what you wanted.

It shows the price of a bold plan. When the planner is behind it raises the risk, and when that goes wrong it ends lower than a steady plan would have. If you could not live with this number, choose a lower goal and not only a different plan.

## Best tenth
id: best_tenth
wiki: Percentile | Decile
labels: Best tenth above
terms: best tenth

The result that one future in ten exceeds, as a share of the goal. It shows how much upside a plan keeps.

The planner's figure is usually modest, since it turns safe once the goal is in reach. A fixed bold mix can end at several times the goal. If you would enjoy a large surplus and not only the goal itself, the planner is not made for your wishes.

## The mix to start with
id: starting_mix
wiki: Asset allocation
terms: -

What the plan tells you to hold in the first year, given the money you have now, the goal and the time.

Only this first step is fixed. A year from now you would look at your new amount, find it in the plan and take the mix shown there. The plan is a set of answers prepared in advance, not a promise about the path.

## Every mix the plan can use
id: all_mixes
wiki: Efficient frontier
terms: -

The fifteen portfolios that the planner chooses from, ordered from the calmest to the riskiest. All of them lie on the efficient frontier of your assets.

The last column but one shows the chance of reaching the goal if you held that mix the whole time. It usually rises with risk up to a point and then falls again, because too much risk makes failure more likely as well.

## Mix number
id: mix_number
wiki: Efficient frontier
labels: Mix
terms: -

The position of the mix on the efficient frontier, from 1 for the calmest to 15 for the one with the highest expected return.

The steps are even in volatility, so each number adds about the same amount of risk. The text under the headline names the number to start with; look it up here to see what it contains.

## Chance if held throughout
id: chance_held
wiki: Probability
terms: -

The chance of reaching the goal with this one mix for all years, according to the model.

Run your eye down the column: the highest value is the best fixed mix. A flat top means that several mixes are about equally good for your goal, and then the calmest of them is the natural choice.

## Reference and total portfolio
id: reference
wiki: Active management | Tracking error
link: [Thinking Ahead Institute 2025](https://www.thinkingaheadinstitute.org/content/uploads/2025/04/FF-TAI_AOPS24_ClosingReport_v4.pdf)
labels: Reference portfolio
terms: reference portfolio | total portfolio approach

A way of running a fund used by large investors such as the Canada Pension Plan and New Zealand's Super Fund. First comes a simple reference portfolio that anyone could hold cheaply. Every departure from it must then earn its place in one shared budget of extra risk.

It replaces separate boxes for shares, bonds and so on with a single question: does this improve the whole portfolio? The success of these funds owes much to skill, scale and private investments, none of which a page can copy. Here you see only the mechanics, with last year's average return as a weak signal.

## Active risk budget
id: active_budget
wiki: Tracking error | Active management
labels: Active risk budget (% a year)
terms: active risk budget

The most that the portfolio may stray from the reference, measured as tracking error. At 3%, the difference in yearly return stays within 3 points about two years out of three.

It sets how much trust you put in the signal. Large funds that use this approach often work with a few percent. With a weak signal, a bigger budget only brings bigger surprises. At a very small one the portfolio is the reference with a slight tilt.

## Total portfolio
id: total_portfolio
wiki: Active management
terms: total portfolio

The reference portfolio plus all active positions, chosen together each month: the highest expected return after costs that keeps within the active risk budget and has no more total risk than the reference.

Because all positions compete for the same budget, an asset gets room only if it promises more for its active risk than the others do. Compare its line with the reference: the gap is what the active decisions were worth after costs.

## Where the active risk went
id: attribution
wiki: Performance attribution
labels: Where the active risk went, and what it added
terms: -

A balance sheet of the active decisions, one row per asset: the weight in the reference, the weight now, the difference, the share of the risk budget it used on average, and what it earned.

Good use of the budget means that the assets that took the most risk also added the most. If one asset used half the budget and added nothing, that is where the approach failed. This kind of accounting is a main reason why large funds like the method.

## Reference weight
id: reference_weight
wiki: Asset allocation
labels: Reference
terms: -

The asset's share in the reference portfolio, which is the base mix you chose. It is the holding you would have with no opinion at all.

An asset with 0% here can still appear in the total portfolio, as an active position. The reference should be something you would be happy to hold for years; if you are not, change it before you look at anything else.

## Weight now
id: weight_now
wiki: Asset allocation
labels: Now @ method_reference
terms: -

The asset's share in the total portfolio at the latest month end, after the active decisions.

Compare it with the reference weight on its left. The next column shows the difference. Large jumps from month to month would mean high costs, so the method charges itself for trades before it makes them.

## Active weight
id: active_weight
wiki: Active management
labels: Active
terms: -

The weight now minus the reference weight. Positive means that the portfolio holds more than the reference, negative that it holds less.

The active weights always add up to zero: every overweight is paid for by an underweight somewhere else. A decision to buy more gold is therefore always also a decision to hold less of something, and it is worth asking whether you meant both.

## Active risk used
id: active_risk_used
wiki: Tracking error
terms: -

The part of the active risk budget that this asset took up, on average over the test. The parts add up to the tracking error that the model expected.

A volatile asset uses a lot of the budget even with a small active weight. That is the point of counting in risk and not in money: a tilt of 2% towards bitcoin can cost more of the budget than 15% towards bonds.

## Return added a year
id: return_added
wiki: Performance attribution | Active return
labels: Return added a year | return added
terms: -

What the active position in this asset contributed to the return each year, before costs. An overweight adds when the asset rises, an underweight adds when it falls.

Add up the column to get roughly the total gain over the reference. If a single asset explains all of it, the result was one good bet and not a method that works across the board.

## Overfitting audit
id: audit
wiki: Overfitting | Multiple comparisons problem
link: [Bailey et al. 2016](https://doi.org/10.21314/JCF.2016.322)
terms: overfitting audit

A check on all the other pages. If you try enough strategies, one of them will look excellent by luck. The audit gathers every strategy tested here, counts them all as tries, and asks whether the best one is better than the luckiest of so many would be.

It does not improve any strategy; it protects you from believing in the wrong one. It is common for not a single strategy to pass, even when several showed a gain on their own page. That is not a fault in the methods but the honest size of the evidence.

## Blocks of history
id: audit_blocks
wiki: Cross-validation (statistics)
terms: -

Into how many equal pieces the history is cut. The audit then picks half of the pieces in every possible way, finds the best strategy there, and looks at how it did in the other half.

With 10 blocks there are 252 ways to split. More blocks give more splits, but each piece is shorter and noisier. The result should not depend much on this choice; if it does, there is too little data for a firm answer.

## Years before the first pick
id: first_pick
wiki: Walk forward optimization
terms: -

How much history the follower of the best strategy waits for before choosing for the first time. After that a new choice is made once a year, always from the record so far.

With one year the first choice is almost random. With many years it is better informed, but little time is left to see how it turns out. Three years is what many people look at when they choose a fund, which is just what this test imitates.

## Probability of overfitting
id: pbo
wiki: Overfitting | Data dredging
link: [Bailey et al. 2016](https://doi.org/10.21314/JCF.2016.322)
labels: probability of backtest overfitting
terms: probability of overfitting | probability of backtest overfitting

How often the strategy that was best in one half of the history landed in the bottom half of the ranking in the other. It answers the question: if I had picked the winner, how likely is it that I would have been disappointed?

At 50% or more, the ranking of these strategies tells you nothing about the future. Below 10% the differences look real, although they may only mean that some strategies take more risk in a rising market. It judges the act of picking, not any single strategy.

## Strategies past the gate
id: past_gate
wiki: Multiple comparisons problem
terms: -

How many of the strategies have a Sharpe ratio too high to be explained by luck, once all of them are counted as tries. The gate is a deflated Sharpe ratio of 95%, measured against cash.

The more strategies are tested, the higher the gate. A strategy can pass on its own page, where only its own variants count, and fail here. This is the stricter and fairer test when you came to the app to look for the best method.

## Following the best so far
id: follow_best
wiki: Trend following | Selection bias
labels: Growth from following the best so far | Best so far, followed for a year | What following the best so far would have held | Yearly choices
terms: -

What would have happened to someone who once a year moved everything into the strategy with the best Sharpe ratio up to that day. No later knowledge is used, but the cost of moving between strategies is not charged.

It copies how many people choose funds. If the line beats holding everything, past success carried over in these years. That can also be a lucky period: check the list of yearly choices to see whether the same strategy was held all the time.

## All strategies equally
id: all_strategies
wiki: Diversification (finance)
terms: -

A bit of every strategy, in equal parts. It is the choice of someone who does not believe that the best one can be recognised in advance.

It is the benchmark for following the best so far, and often a hard one to beat, because mixing strategies smooths out their separate errors. It usually has a lower volatility than most of its parts.

## Where the best strategy ended up
id: rank_chart
wiki: Histogram | Percentile rank
labels: Where the best strategy of one half ended up in the other
terms: -

For each way of splitting the history, the chart shows the rank that the winner of one half reached in the other: 0% is last and 100% is first.

If winners stay winners, the bars pile up on the right. If they are spread evenly, winning was luck. A pile on the left is the worst sign: the strategies that looked best did so because of conditions that later turned against them.

## Rank in the other half
id: rank_axis
wiki: Percentile rank
labels: Rank in the other half of the history (0 worst, 100% best)
terms: -

The horizontal axis: how the chosen strategy ranked among all of them in the half of the history that was not used to choose it.

The dotted line in the middle marks 50%. Everything to the left of it counts as a disappointment, and the share of splits on that side is the probability of overfitting shown above.

## Splits
id: splits
wiki: Combination
terms: -

The number of ways to divide the blocks into two halves that gave this result. With 10 blocks there are 252 of them in total.

The splits are not independent of each other, since they reuse the same pieces of history in different groupings. Read the overall shape of the chart and not the height of a single bar.

## Strategy
id: strategy
wiki: Trading strategy
labels: Strategies
terms: strategy | strategies

One way of choosing and changing a portfolio, with its own rule. In the audit table each row is a strategy, followed in brackets by the page that it comes from.

Strategies that are the same in all but name are counted once. The list includes the benchmarks, because you could have picked those as well: a simple benchmark near the top is a useful reminder of how little the clever ones added.

## DSR as if tried once
id: dsr_one_try
wiki: Statistical significance
labels: As if tried once
terms: -

The probability that this strategy has a Sharpe ratio above that of cash, if it had been the only one ever tested. This is the figure you see in most sales brochures.

Compare it with the next column, which counts every strategy tried here. The drop from one to the other is the effect of searching. Many strategies that look nearly certain on their own become a coin toss.

## DSR for every try
id: dsr_every_try
wiki: Multiple comparisons problem
labels: Deflated for every try
terms: -

The same probability after allowing for all the strategies tested. It asks whether the Sharpe ratio is higher than what the luckiest of so many worthless strategies would have shown.

50% means that the result is just what luck would be expected to produce at best. Only values of 95% or more pass. Tests that you ran elsewhere are not counted, so the real figure is lower still if you searched before you came here.

## From (the date)
id: from_date
wiki: Calendar date
labels: From @ method_audit | ####-#-# @ method_audit
terms: -

The day from which the strategy in the next column was followed, until the next row takes over a year later.

The choice on that day used only the record up to then. If the same name appears in every row, the test says little about skill in choosing, because no real choice was made.

## Capital gains tax
id: capital_gains_tax
wiki: Capital gains tax | Tax
terms: capital gains tax | ~tax | ~taxes | ~taxed

A tax on the profit from selling an investment. As a rule it is due only when you sell, so waiting has a value: the tax you do not pay yet goes on earning for you.

The rules differ widely. Some countries take a fixed share, some tax long holdings less, and in some private gains are free. Apart from the page on tax harvesting, all results in this app are before tax. A strategy that trades a lot can lose its whole advantage to the tax office.

## Forecast
id: forecast
wiki: Forecasting
terms: ~forecast | ~forecasts | ~forecasting

A statement about the future that is made before it happens. In this app all forecasts are made by simple rules from past prices.

Forecasts of risk work fairly well: a wild month is often followed by another. Forecasts of returns are barely better than guessing, even with great effort. For that reason, methods that need no return forecast, such as minimum variance or equal weight, are often hard to beat.
