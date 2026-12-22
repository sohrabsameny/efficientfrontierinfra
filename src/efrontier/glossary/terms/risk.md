# Risk and return

## Expected return
id: expected_return
wiki: Expected return | Expected value
labels: Expected return (annualised) | Expected return % | Expected return % a year | Return | Expected return, volatility, Sharpe ratio
terms: expected return

The average result you would get if the same year could be repeated many times. It is not the most likely result and not a promise: real years scatter widely around it, by about the volatility.

Here it is estimated from past returns unless you type a view of your own, and it is given per year. It is the least certain input of all: with 20 years of data on a share index, the true average can easily be 4 points higher or lower than the measured one. Volatility is known far better.

## Volatility
id: volatility
wiki: Volatility (finance) | Standard deviation
labels: Volatility % | Volatility (annualised standard deviation)
terms: volatility | volatilities | volatile

How widely returns scatter around their average, measured as the standard deviation of returns and given per year. A broad share index has about 15% to 20%, high-grade bonds around 5%, and a cryptocurrency often 50% or more.

If returns followed a normal distribution, about two years in three would land within one volatility of the average, and 19 in 20 within two. Volatility counts upward jumps as risk too, and it says nothing about how long a loss lasts, so read it together with the maximum drawdown.

## Volatility of the frontier portfolio
id: frontier_volatility_axis
wiki: Volatility (finance)
terms: -

The horizontal axis of the allocation and risk charts: how much each portfolio on the frontier swings in a year. The left edge is the minimum-variance portfolio, and every step to the right accepts more risk for more expected return.

Pick the volatility you could live with, go straight up, and read the mix off the bands at that point. If you are unsure of the number, think of a bad year as the expected return minus twice the volatility, and ask whether you would hold on through it.

## Standard deviation
id: standard_deviation
wiki: Standard deviation
terms: standard deviation

The usual distance of a value from the average of its group. To get it, take each distance from the average, square it, average the squares and take the square root. Values that are close together give a small number.

In finance the standard deviation of returns is called volatility. For bell-shaped data, about 68% of values lie within one standard deviation of the average and 95% within two. With fat tails, the values outside that range are more extreme than these figures suggest.

## Variance
id: variance
wiki: Variance
terms: variance

The square of the volatility: the average squared distance of returns from their mean. Squaring makes large moves count much more than small ones.

Optimisers work with it because the variance of a mix follows exactly from the weights and the covariances, which volatility does not. People find volatility easier, since it is in the same units as returns: a variance of 0.04 is a volatility of 20%.

## Sharpe ratio
id: sharpe_ratio
wiki: Sharpe ratio
labels: Sharpe
terms: Sharpe ratio | Sharpe

Return above the risk-free rate divided by volatility: how much extra return you are paid for each unit of risk. William Sharpe introduced it in 1966. It lets you compare a calm portfolio with a wild one on equal terms.

Over long periods a broad share market comes out at roughly 0.3 to 0.5; a measured value above 1 over several years is rare and deserves suspicion. It treats rises and falls alike and can miss rare disasters, and a value from a short history is very uncertain. The deflated Sharpe ratio deals with that last point.

## Realised Sharpe ratio
id: realised_sharpe
wiki: Sharpe ratio
labels: Realised Sharpe | Realised Sharpe a year
terms: realised Sharpe

The Sharpe ratio that the portfolio would really have had over the window: its average return above the risk-free rate divided by its volatility, both taken from the actual returns and scaled to a year.

It can differ from the Sharpe ratio on the frontier chart, which uses the run's estimates, such as a shrunken covariance or your own expected returns. The luck tests use this one. The mix was chosen with the same data, so the figure is flattering; expect less in future.

## Value at risk (VaR)
id: var
wiki: Value at risk
labels: VaR 95% | VaR 95%, 1 year | VaR and ES 95%, one year
terms: VaR | value at risk

The loss that should not be exceeded in 95% of years. A VaR of 12% means that in about one year out of twenty you would expect to lose more than 12%. A negative figure means that even that bad year would end with a small gain.

It is worked out here from the expected return and the volatility with a normal distribution, for one year. Two cautions: it says nothing about how bad the worst 5% can get, which is what expected shortfall adds, and real markets have more extreme years than the normal distribution allows.

## VaR 95% per period
id: var_period
wiki: Value at risk | Percentile
terms: -

The same idea taken straight from history: in 95% of the past periods (weeks, if you chose weekly returns) the asset lost less than this. No formula for the shape of returns is needed; the periods are sorted and the fifth percentile is read off.

Because it comes from real returns it includes the fat tails that a normal model misses, but it only knows what happened in your window. A quiet five years gives a reassuring number that one bad month can overturn.

## Expected shortfall (ES)
id: es
wiki: Expected shortfall
labels: ES 95%
terms: expected shortfall

The average loss in the worst 5% of cases. Where value at risk marks the edge of the bad zone, expected shortfall says how deep the zone is on average. International bank rules have moved from VaR to this measure for trading risk for that reason.

It is also called conditional value at risk (CVaR). In this table it covers one year and assumes a normal distribution, so read it as a mild estimate: real crashes are worse. A negative figure means that the average of the bad years would still be a gain.

## Conditional value at risk (CVaR)
id: cvar
wiki: Expected shortfall
labels: CVaR | CVaR #%
terms: CVaR | conditional value at risk | tail loss | mean-CVaR

The average loss in the worst cases, for example in the worst 5% of weeks when the level is 95%. It is the same measure as expected shortfall under another name, and the one that optimisers like best, because it leads to problems that can be solved exactly.

In the table it is measured per period (a week, if you chose weekly returns) from the returns that really happened, so fat tails are included. With 260 weeks, the worst 5% is 13 weeks: few enough that a single crash decides the number.

## Diversification ratio
id: diversification_ratio
wiki: Diversification (finance)
labels: Div. ratio

The average volatility of the holdings divided by the volatility of the whole portfolio. If everything moved in step, the ratio would be 1. A value of 1.5 means that the swings of the parts cancel each other enough to cut the risk by a third.

Compare it between portfolios of the same assets: a higher ratio means that more of the risk has been spread away. It does not say that the portfolio is calm, because two wild assets that offset each other can score well.

## Effective N
id: effective_n
wiki: Herfindahl–Hirschman index | Diversity index
terms: effective N

How many equally weighted assets the portfolio amounts to. Four assets at 25% give 4; 85% in one asset and 5% in each of three others give only 1.4. It is one divided by the sum of the squared weights.

A number far below the count of holdings warns that the portfolio depends on a few of them. It only looks at weights, not at how the assets move: ten funds that all hold the same shares would still score 10.

## Compound annual growth rate (CAGR)
id: cagr
wiki: Compound annual growth rate | Volatility tax
labels: Realised CAGR
terms: CAGR | compound annual growth | compound growth

The steady yearly rate that would have turned the starting value into the final one. Money that doubled in ten years grew by 7.2% a year, whatever the path in between.

It is lower than the average of the yearly returns whenever there are swings, since a fall of 50% needs a rise of 100% to get back to the start. As a rule of thumb the gap is half the variance, about 2 points a year at 20% volatility. The figure here is in-sample, so it flatters the optimised portfolios.

## Maximum drawdown
id: max_drawdown
wiki: Drawdown (economics)
labels: Max drawdown | Max drawdown (in-sample) | Worst drawdown | Drawdown
terms: maximum drawdown | drawdown

The largest fall from a high point to the next low before a new high is reached. If a portfolio climbed to 150 and then sank to 105, its drawdown is 30%, even if it started at 100 and is still ahead.

It is the number that tests your nerves, because it is what you would have lived through. A loss of 30% needs a gain of 43% to recover. History only shows the drawdowns that happened, and longer histories show deeper ones: US shares lost about half of their value from 2000 to 2002 and again from 2007 to 2009.

## Sortino ratio
id: sortino
wiki: Sortino ratio
labels: Sortino
terms: Sortino ratio

Like the Sharpe ratio, but it only counts the bad swings. The return above the risk-free rate is divided by the downside deviation, which measures only the periods that fell short of that rate.

It is fairer to assets that jump upwards, which the Sharpe ratio punishes. If Sortino ranks a portfolio much higher than Sharpe does, its big moves were mostly gains. Its values are usually larger than Sharpe ratios, so compare Sortino only with Sortino.

## Calmar ratio
id: calmar
wiki: Calmar ratio
labels: Calmar
terms: Calmar ratio

Growth a year divided by the maximum drawdown: how much yearly return you got for the worst fall you had to sit through. With 9% growth and a 30% drawdown it is 0.3.

Terry Young introduced it in 1991 for funds that trade commodities, and used the last three years. It is easy to grasp but rests on a single event, so one crash inside or just outside the window changes it completely. Use it as a cross-check beside the Sharpe ratio.

## Skewness
id: skewness
wiki: Skewness
terms: skewness | skewed

Whether the big surprises are mostly good or mostly bad. Zero means that rises and falls are balanced. A negative value means that rare large losses stretch the left side, which is typical of share markets; assets that behave like lottery tickets are often positive.

Two portfolios with the same return and volatility can feel very different because of it. Strategies that earn small steady gains and now and then lose a lot have negative skewness, and their Sharpe ratio makes them look better than they are. The deflated Sharpe ratio takes it into account.

## Kurtosis
id: kurtosis
wiki: Kurtosis
terms: kurtosis

How often extreme returns turn up compared with a normal distribution, which scores 3. A value of 8 means that the tails are much fatter: most periods are quiet, and a few are far larger than the volatility alone would suggest.

Daily returns usually have higher kurtosis than monthly ones, because big shocks average out over time. High kurtosis makes every risk figure based on the normal distribution too optimistic, and it makes a Sharpe ratio harder to trust, so the deflated Sharpe ratio takes it into account.

## Excess kurtosis
id: excess_kurtosis
wiki: Kurtosis
terms: excess kurtosis

Kurtosis minus 3, so that a normal distribution scores zero. Anything above zero means more extreme returns than the bell curve would give. The Assets table uses this version.

One crash in the window can raise it a lot, so a high value may describe a single event and not a habit. Compare it between assets over the same dates, and look at the worst and best periods beside it to see which moves caused it.

## Worst period
id: worst_period
wiki: Tail risk
terms: -

The lowest return of any single period in the window: the worst week if you chose weekly returns, the worst month with monthly ones. It shows what has happened, with no model behind it.

Put your own amount next to it: a worst week of 15% on 50,000 is a loss of 7,500 in five trading days. The next bad one can be worse, since a longer window would have had more chances to catch a bigger fall.

## Best period
id: best_period
wiki: Efficient-market hypothesis
terms: -

The highest return of any single period in the window, such as the best week. It is the mirror image of the worst period, and in volatile assets the two often come within weeks of each other.

Much of the long-run gain of such assets comes from a handful of these periods. That is one reason why stepping in and out of the market is hard: missing a few of the best weeks can cost a large part of the total return.

## Risk contribution
id: risk_contribution
wiki: Risk parity | Diversification (finance)
labels: Risk @ frontier | Risk @ inputs | Risk contributions | Risk contribution chart | Share of variance | Risk contributions along the efficient frontier | *: risk
terms: risk contribution

The share of the portfolio's total risk that comes from one asset. It depends on the asset's weight, its own swings and how it moves with the others. The shares add up to 100%, and a negative one means that the asset cushions the others.

This is where surprises hide: in a classic mix of 60% shares and 40% bonds, the shares carry about 90% of the risk. If one asset has a far larger share of risk than of weight, the portfolio is really a bet on that asset, however many others it holds.

## Correlation
id: correlation
wiki: Correlation | Pearson correlation coefficient
labels: Correlations | Correlation chart | Correlation matrix | Correlation values as a table
terms: correlation | correlated | uncorrelated

How closely two assets move together, from −1 to 1. At 1 they rise and fall in step, at 0 there is no pattern, and at −1 one gains when the other loses. The lower the correlation, the more a mix of the two smooths the ride.

Correlations are not fixed. Shares of different countries that look only loosely linked in calm years tend to fall together in a crisis, just when you count on the difference. Treat the table as an average over your window, and look for pairs near 1: they are almost the same bet.

## Covariance
id: covariance
wiki: Covariance | Covariance matrix
terms: covariance | covariance matrix

How the assets swing and move together, gathered in one table: each asset's own variance, and for every pair a number that is positive when they move together. The optimiser needs it to work out the risk of any mix.

The choice here is how to estimate it from past returns. Shrinkage is the default because the plain sample version is noisy, and an optimiser seeks out the errors. The difference is small with a few assets and a long history, and large with many assets and little data.

## Growth of 1
id: growth_of_1
wiki: Compound interest | Logarithmic scale
labels: Growth of 1 (log scale) | Growth of 1 *, after costs | Growth of 1, after costs
terms: growth of 1

What one unit of money invested at the start would have become, with all gains reinvested. A line that ends at 1.8 means a total gain of 80%. It shows the path, which a single growth rate hides.

On a log scale equal distances are equal percentages, so a straight line is steady growth and you can compare slopes anywhere on the chart. Lines that start together and end apart tempt you to pick the top one; look first at how deep each of them fell on the way.

## History
id: history
wiki: Backtesting
labels: History chart | Key portfolios over the estimation window | In-sample history
terms: -

How the marked portfolios would have done over the window that the estimates came from, as growth of 1 and as drawdowns. The weights are held fixed and reset every period.

These paths are in-sample: the optimised mixes were chosen with the same data, which is like betting on a race after seeing the result. They show what holding the mix would have felt like, not what to expect. The Methods pages test choices on data that came later.

## In-sample
id: in_sample
wiki: Training, validation, and test data sets | Overfitting
terms: in-sample

Measured on the same data that was used to make the choice. A portfolio that was picked because it did best over five years will, of course, look good over those five years.

In-sample results describe the past and flatter the winner, and the more options were tried, the more they flatter. Look for out-of-sample results, where the choice came first and the data after it, before you rely on a number.

## Out-of-sample
id: out_of_sample
wiki: Training, validation, and test data sets | Cross-validation (statistics)
terms: out-of-sample

Measured on data that played no part in the choice, so the result is a fair test. The backtests on the Methods pages work this way: the mix for a month is chosen from earlier prices only.

Results almost always drop when they move from in-sample to out-of-sample, and how far they drop tells you how much of them was noise. Even then, trying many ideas on the same later period slowly turns it into in-sample data, which is what the overfitting audit measures.

## Fat tails
id: fat_tails
wiki: Fat-tailed distribution | Tail risk
terms: fat tails | fat-tailed | fat tail

Extreme returns that happen far more often than the normal distribution says. By that yardstick, the fall of more than 20% in US shares on 19 October 1987 should not have happened once in the life of the universe.

They matter because the simplest risk formulas leave them out. Measures that use real returns (CVaR, historical VaR, drawdown) include whatever tails the window had. The deflated Sharpe ratio and the Wasserstein DRO portfolio are two answers to the same worry.

## Normal distribution
id: normal_distribution
wiki: Normal distribution
terms: normal distribution | normally distributed | normal model | normal theory

The symmetrical bell curve that describes many everyday measurements. About two thirds of outcomes fall within one standard deviation of the average and 95% within two. It needs only a mean and a volatility, which makes it convenient.

Yearly returns of a diversified portfolio come fairly close to it. Daily and weekly returns do not, because large moves are more common than it says. Figures here that rely on it, such as the one-year VaR, say so; read them as a calm-weather estimate.

## Annualised
id: annualised
wiki: Rate of return
labels: Annualisation | Arithmetic annual returns
terms: annualised | annualise

Converted to a yearly figure, so that numbers from daily, weekly and monthly data can be compared. Average returns are multiplied by the number of periods in a year, and volatility by the square root of that number.

With weekly data, an average of 0.15% becomes 7.8% a year, and a weekly volatility of 2% becomes 14.4% and not 104%, because ups and downs partly cancel. The rule assumes that one period does not predict the next. Where it does, as in slow-moving house price series, the yearly volatility comes out too low.

## Rate of return
id: return
wiki: Rate of return
terms: ~return | ~returns | rate of return | simple returns

The gain or loss over a period, as a share of the starting value. If 100 becomes 104, the return is 4%.

All calculations here work with returns and not with prices, because returns can be compared: a move from 10 to 11 and one from 1,000 to 1,100 are the same 10%. Unless something else is stated, dividends are included and taxes are not. A high past return is no promise, and it usually came with a lot of risk.

## Risk
id: risk
wiki: Financial risk | Volatility (finance)
labels: Risk and return
terms: ~risk | ~risks

The chance that things turn out differently from what you hoped. In portfolio theory it is measured by volatility, how much the returns swing around their average.

That is a useful simplification with blind spots. A borrower who will fail one day shows no swings until then. For most people, risk means something else again: not having the money when they need it. Look at several measures, such as volatility, the largest fall and the average of the worst cases, and think about when you will need the money.

## Gain and loss
id: gain_loss
wiki: Capital gain
terms: ~gain | ~gains | ~loss | ~losses

The change in what your investment is worth. A gain or loss on paper becomes a real one when you sell.

The two are not mirror images. After a loss of 20% you need 25% to get back, after 50% you need 100%. Most people also feel a loss about twice as strongly as a gain of the same size, which leads many to sell at the bottom. In some tables a loss is shown as a positive number, as with value at risk; the explanation there says so.
