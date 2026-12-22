# Skill, luck and overfitting

## Deflated Sharpe ratio (DSR)
id: dsr
wiki: Sharpe ratio | Multiple comparisons problem
link: [Bailey and López de Prado 2014](https://doi.org/10.3905/jpm.2014.40.5.094)
labels: Deflated Sharpe ratio | DSR | DSR (in-sample) | Deflated Sharpe | Deflated Sharpe chart | Deflated Sharpe ratio of that mix | DSR and PSR(0) | The deflated Sharpe ratio | DSR #%
terms: deflated Sharpe ratio | DSR | deflated Sharpe | deflation

The probability that a portfolio's true Sharpe ratio is better than the best one you would find by chance after searching as hard as you did. David Bailey and Marcos López de Prado introduced it in 2014 to correct for picking winners, short histories, lopsided returns and fat tails.

Read it like a confidence level. At 95% or more the result counts as better than luck here; around 50% it is no better than the best that luck would show. A longer history raises it, and trying more ideas lowers it. It cannot know about searches that you did elsewhere, so enter those yourself under More settings.

## Probabilistic Sharpe ratio, PSR(0)
id: psr0
wiki: Sharpe ratio | Statistical hypothesis test
link: [Bailey and López de Prado 2012](https://doi.org/10.21314/JOR.2012.255)
labels: PSR(0) | PSR(0), no deflation
terms: PSR(0) | probabilistic Sharpe ratio

The probability that the true Sharpe ratio is above zero, in other words that the portfolio really earns more than the risk-free rate. It allows for the length of the history, for lopsided returns and for fat tails.

It is the deflated Sharpe ratio without the deflation: it pretends that this was the only portfolio you looked at. That is why it is the higher of the two. A PSR of 97% next to a DSR of 70% says: probably better than cash, but not clearly better than what a search finds by luck.

## Implied number of tries (implied N)
id: implied_n
wiki: Multiple comparisons problem
labels: Implied N
terms: implied N

The size of your search expressed as a number of independent tries. An optimiser that can choose any mix of four assets is not trying four things, nor a million, but something in between. It is measured here by rerunning the search on returns that have no skill in them.

If it says 3.4, your search finds by luck what the best of 3.4 unrelated strategies would. More assets raise it and tighter limits lower it. A higher number means a higher bar for the Sharpe ratio to clear.

## Number of tries (N)
id: trials_n
wiki: Multiple comparisons problem | Data dredging
labels: Trials N | Your own N (0 = use the choice above) | SR₀ from an N instead
terms: independent tries | number of tries

How many independent things were tried before the best one was picked. One person who throws ten heads in a row would be amazing; let a thousand people throw and somebody will probably manage it. The same holds for strategies.

Enter a number of your own if you tried more than this run shows: other sets of assets, other windows, other settings. Count honestly, since that is the whole value of the test. Close variations of one idea count as fewer than their number, because they are not independent. Leave 0 to use the choice above.

## SR₀, the Sharpe ratio of pure luck
id: sr0
wiki: Extreme value theory | Multiple comparisons problem
labels: SR₀ | SR₀ a year | SR₀ (the best Sharpe ratio expected without skill) from | Luck alone (SR₀) | Luck alone | SR₀ per window
terms: SR₀ | SR0 | luck alone

The best Sharpe ratio that your search would show on average if none of the assets had any skill behind them. It is above zero because the luckiest of several tries always looks good. It is the bar that the real result has to clear.

With SR₀ at 0.42 a year, a portfolio with a Sharpe ratio of 0.72 has beaten luck by 0.30, which may or may not be enough: that depends on how many returns there are. The setting chooses how the bar is worked out. Simulating your own search is the most faithful way, and the default.

## No-skill resamples
id: sr0_simulated
wiki: Bootstrapping (statistics) | Monte Carlo method
labels: Your search on no-skill resamples | No-skill resamples per window | SR₀, by default simulated from your own search
terms: no-skill resamples | resamples | resampled

Each asset's average gain is removed, so that nobody could have skill, and new histories are made by picking past periods at random, with repeats allowed. On every copy the same search runs, and the average of the best results becomes the luck benchmark.

The method keeps what matters from the real data: how the assets move together, their fat tails, your limits and the number of returns. More resamples make the benchmark steadier and slower to compute. With 200, its margin of error is about 0.02 of Sharpe ratio, which is enough.

## N = number of assets
id: sr0_assets
wiki: Multiple comparisons problem
terms: -

Sets the luck benchmark with the formula of the original paper, counting each asset as one independent try. With four assets, the bar is the best that four unrelated strategies without skill would show on average.

It is quick and easy to explain, and it often lands close to the simulated benchmark. Use it to compare with published figures that follow the paper, or when you want a number that does not depend on a simulation. It takes no notice of your weight limits, which the simulation does.

## N = effective number of assets
id: sr0_effective
wiki: Diversity index | Eigenvalues and eigenvectors
terms: effective number of assets

The same formula with a smaller count: assets that move together are treated as fewer separate tries. Twenty shares that mostly follow the market may count as only five.

That sounds fairer, but it sets the bar too low when there are many assets, because an optimiser finds its lucky mixes in just the small differences that this count ignores. In one test with 20 shares and funds it deflated far less than the simulation did. Prefer the simulated choice unless you have a reason.

## Find the highest-DSR portfolio
id: dsr_switch
wiki: Sharpe ratio
labels: Deflated Sharpe ratio: the portfolio most likely to beat luck, after allowing for how many independent tries were made and for skewness and fat tails
terms: -

Switches the luck test on. The app then looks for the portfolio with the highest deflated Sharpe ratio, marks it on the charts and fills the Deflated Sharpe tab.

It takes a few extra seconds, most of them for the resampling. Switch it off for a quick look at the frontier. Direct inputs never have it, because the test needs a real series of returns and not just averages.

## Search among
id: search_among
wiki: Mathematical optimization
labels: Search
terms: -

Which portfolios may compete for the highest deflated Sharpe ratio: every mix that your limits allow, or only those on the efficient frontier.

With historical averages both give nearly the same answer, since the best mix lies on the curve or beside it. They differ when you use views or weighted averages: the frontier is then built from those, while the test scores the returns that really happened, so the winner may lie inside the curve.

## Every mix within your limits
id: search_all
wiki: Mathematical optimization | Sequential quadratic programming
terms: -

The search may use any allowed combination of weights, not just the ones on the curve. It starts from several good candidates and climbs from each of them, so that it does not stop at a lesser peak.

This is the default and the stricter choice, because the luck benchmark then runs the same full search. With short selling allowed and no caps, the best mix can run off towards ever larger positions; the app then shows the best point of the frontier and says so.

## Frontier points only
id: search_frontier
wiki: Efficient frontier
terms: -

Only portfolios on the efficient frontier may win. The result is always efficient by the run's own estimates, which makes it easier to explain.

It is a little faster and gives up little when expected returns are historical averages. Choose it when you plan to pick from the frontier anyway and want to know which of its points is most likely to be better than luck.

## Confidence
id: confidence
wiki: Statistical significance | Confidence interval
labels: Confidence (%) | #% confidence
terms: confidence level | 95% confidence | statistical significance

How sure you want to be before calling a result better than luck. At 95%, a portfolio needs a deflated Sharpe ratio of at least 0.95, which leaves up to a 5% chance of being fooled each time.

95% is a convention from statistics, not a law of nature. Raise it when a mistake would be expensive or when you look at many results: at 95%, about one test in twenty passes by chance alone. Lowering it until something passes defeats the purpose.

## Variance of the tries
id: trials_variance
wiki: Variance
labels: Variance of trial Sharpe ratios, with an N (0 = 1/(T-1)) | V, the variance of the trials' Sharpe ratios
terms: -

How much the Sharpe ratios of the different tries spread out. The more they vary, the better the luckiest one looks, so the luck benchmark rises with it. It is only used when the benchmark comes from a number N.

Zero uses the textbook value for strategies without skill: one divided by the number of returns minus one. If you kept a record of all your backtests, enter the variance of their yearly Sharpe ratios instead. The original paper uses 0.5 in its example, which is a wide spread.

## Years needed to pass
id: years_needed
wiki: Sample size determination
link: [Bailey and López de Prado 2012](https://doi.org/10.21314/JOR.2012.255)
labels: Years for #%
terms: -

How many years of data it would take for this portfolio to pass the luck test, if its returns kept the same average, swings and shape. A Sharpe ratio of 0.7 typically needs well over ten years.

It puts short track records in perspective: three good years prove almost nothing. "Never" means that more data would not help, since the Sharpe ratio is too close to zero or below it. Halving the Sharpe ratio makes the time needed about four times as long.

## Probability (in-sample)
id: probability_axis
wiki: Probability
terms: -

The vertical axis of the luck chart: how likely it is, from 0 to 100%, that each portfolio's true Sharpe ratio beats the bar. One line uses the luck benchmark (DSR), the other uses zero (PSR).

In-sample means that the same returns were used to choose the portfolios and to score them. The deflation corrects for that search, but not for anything else you tried before you came here. Where the line stays under the confidence level, none of the frontier's portfolios can claim to be better than luck.

## Passes
id: passes
wiki: Statistical significance
labels: Passes at #% | Passing the gate | gate
terms: the gate

The deflated Sharpe ratio reached the confidence level you set, so the result is better than what the same search would be expected to find by luck. On the charts it is shown by a filled marker.

Passing is evidence and not proof. It says that luck is an unlikely explanation for the past, not that the future will look the same. If you look at 20 results that all have no skill, one of them will pass at 95% on average.

## Does not pass
id: fails
wiki: Statistical significance | Statistical hypothesis test
labels: does not pass at #%
terms: does not pass

The deflated Sharpe ratio stayed below the confidence level. Luck alone could explain a result this good, given how much was searched and how little data there is. On the charts it is shown by a hollow marker.

It does not mean that the portfolio is bad, only that the data cannot tell. This is the usual outcome for short windows, even for sensible mixes. Look at how far below the line it is, and at the years needed to pass.

## More than luck?
id: more_than_luck
wiki: Statistical significance | Statistical hypothesis test
terms: more than luck | ~skill | without skill

A test of the strategy's gain over its benchmark, day by day: how likely it is that the strategy is truly better and did not just have a good run. It is the deflated Sharpe ratio of the daily difference, lowered for the number of variants that were tried.

95% or more passes. Values in between mean that the data cannot tell, which is the usual outcome for small gains over ten years. A strategy that trails its benchmark cannot pass. A pass is still one test on one history: the overfitting audit looks at all the methods together.

## Verdict
id: verdict
wiki: Statistical hypothesis test
terms: verdict

The test in one sentence: the strategy trails its benchmark, its gain could be luck, or its gain is more than luck. It follows the growth over the benchmark after costs and the deflated Sharpe ratio of that gain.

Read the wording literally. "Could be luck" does not say that it was luck, only that the evidence is too thin to rule luck out. Two of the methods have a verdict of another kind: tax-loss harvesting depends on fixed tax rules, and the goal planner is a simulation.

## Overfitting
id: overfitting
wiki: Overfitting | Data dredging
terms: overfitting | overfitted

Fitting the accidents of past data instead of the pattern behind them. A rule with enough settings can explain every past move and still know nothing about the next one, like a pupil who memorises last year's answers.

The signs are great backtests with many adjustable settings, results that collapse when a setting changes slightly, and short histories. The defences used here are few settings, tests on later data, counting every try, and comparison with very simple portfolios.

## Backtest
id: backtest
wiki: Backtesting
link: [McLean and Pontiff 2016](https://doi.org/10.1111/jofi.12365)
terms: backtest | backtested | backtesting

Replaying a strategy on past prices to see how it would have done, with each decision using only what was known on that day. It is the financial version of a flight simulator.

A good backtest charges trading costs, uses a fair benchmark and never peeks ahead. Even then it shows only the one path that history happened to take. Published ideas do worse in real life: in a study of 97 of them, returns were 58% lower after publication.

## Walk-forward
id: walk_forward
wiki: Walk forward optimization
terms: walk-forward

Testing a rule the way time really runs: fit it on the past, use it for the next stretch, then move forward and fit it again. No decision ever uses data from its own future.

It is stricter than splitting the history once, because the rule meets many different markets. It also shows how stable the rule is: if the fitted settings jump around from one year to the next, the strategy is chasing noise.

## Hindsight
id: hindsight
wiki: Hindsight bias | Leakage (machine learning)
terms: hindsight

Knowing how things turned out. Any choice made with it looks wise, and a portfolio that is best in hindsight was never available to someone who had to decide at the time.

It slips into results easily: through assets picked because they are famous today, through settings tuned on the full history, or through a base mix fitted on the same years as the test. The app says where hindsight is present. In those places, compare the strategies with each other and ignore the absolute numbers.

## Standard error
id: standard_error
wiki: Standard error
terms: standard error

How far an estimate would typically move if you could collect the data again. A Sharpe ratio of 0.7 with a standard error of 0.45 could easily be 0.2 or 1.2 in truth.

It shrinks with the square root of the amount of data, so four times as many years halve it. For a Sharpe ratio measured over ten years it is about 0.3, larger than most differences between strategies. That is why the app tests gains instead of just ranking them.

## Expected best of N tries, E[max]
id: expected_max
wiki: Order statistic | Extreme value theory
labels: E[max]
terms: E[max] | E[max of N]

If you roll one die, you expect 3.5 on average. If you roll ten and look only at the highest, you expect almost 6. The best of many tries is good even when no single one is special.

The same happens with strategies. With 10 worthless ones, the best looks about 1.5 standard errors better than it is; with 100 about 2.5. The deflated Sharpe ratio takes this expected bonus off before it judges the winner.

## Probability
id: probability
wiki: Probability
labels: chance
terms: probability

How likely something is, from 0% (impossible) to 100% (certain). A probability of 70% means that in ten similar situations it would happen about seven times.

All probabilities in this app come from a model or from past data, and they are only as good as those. A chance of 95% also means that one time in twenty it goes the other way. If you look at twenty results, expect one of them to mislead you.

## Deterministic effect
id: deterministic
wiki: Deterministic system
terms: deterministic

An effect that follows from the rules with certainty and does not depend on luck. If you sell at a loss and the law grants you a credit for it, you get the credit.

Such results need no test for luck, and that is why tax harvesting shows none. The size still depends on the path that prices took and on your tax rates, so a different period would give a different number.

## Statistically significant
id: significant
wiki: Statistical significance
terms: statistically significant | significant gain | significant

A result is called significant when it would be surprising if only chance were at work, usually with a probability below 5%.

It does not mean large or important. And it holds for a single test: whoever tries twenty worthless ideas will find one "significant" result on average. This app therefore raises the bar with the number of tries, which is what the deflated Sharpe ratio does.
