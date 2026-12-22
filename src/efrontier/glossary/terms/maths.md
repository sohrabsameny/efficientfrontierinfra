# Mathematics and statistics

## Average (mean)
id: average
wiki: Arithmetic mean | Average
labels: Mean | Average
terms: ~mean | ~means | ~average | ~averages | arithmetic mean

The sum of all values divided by how many there are. Three monthly returns of 1%, 2% and -3% have an average of 0%.

An average hides the spread around it and reacts strongly to a few extreme values. For returns there is a second catch: gaining 50% and losing 50% has an average of zero, but your money has shrunk by a quarter. For growth over time, use the compound rate and not the average.

## Median
id: median
wiki: Median
terms: median

The middle value: half of the results are higher and half are lower. In the list 1, 2, 3, 4, 100 the median is 3, while the average is 22.

It is the better answer to "what is typical?" when a few results are huge. Wealth after many years is such a case: a small number of lucky paths pull the average far up, and most investors end below it. Half of them end below the median.

## Percentage point
id: percentage_point
wiki: Percentage point
labels: # pts a year | # pts
terms: percentage points | percentage point | points a year | points of probability

The difference between two percentages. If a return rises from 4% to 6%, it has risen by two percentage points, and by 50 percent.

The two are easily confused, and advertising sometimes makes use of that. In this app, "points a year" always means percentage points: a gain of +1.5 points a year is the step from 7.0% to 8.5%.

## Percentile
id: percentile
wiki: Percentile
terms: percentile | percentiles | quantile | quantiles

The value below which a given share of all results lies. If a loss is at the 95th percentile, only one result in twenty is worse.

Percentiles describe the bad and good ends without assuming any formula. The further out you go, the fewer examples there are: for the worst 1% of months in ten years, you have a single month to learn from.

## Logarithm
id: logarithm
wiki: Logarithm | Natural logarithm
terms: logarithm | logarithms | log points | log price | log prices

A way to turn multiplication into addition. Growth of 10% followed by 20% is multiplied, 1.10 times 1.20, but the logarithms of the two can simply be added.

That makes growth over many periods easy to split into parts and to compare. For small changes, the logarithm and the plain percentage are nearly the same: a rise of 2% is 1.98 log points. For large ones they differ: a rise of 100% is only 69 log points.

## Probability distribution
id: distribution
wiki: Probability distribution
terms: probability distribution | distribution | distributions | return distribution

A description of all possible outcomes and how likely each of them is. For one die, it says that each number has a chance of one in six.

For returns nobody knows the true distribution. You only see one history that came out of it. Some methods use this history as it is, others assume a neat formula such as the normal distribution. Robust methods prepare for a whole range of distributions near the one that was seen.

## Compounding
id: compounding
wiki: Compound interest
terms: compounded | compounding | compound interest

Earning a return on earlier returns. At 7% a year, 100 becomes 107 after one year and 114.49 after two, because the second year also earns something on the first 7.

Over long times this matters more than anything else: at 7%, money doubles in about ten years and becomes almost eight times as much in thirty. It also works against you, since small yearly costs compound just as well. Losses weigh more than gains, because after losing half you need to double the rest to get back.

## Estimate
id: estimate
wiki: Estimator | Statistical inference
terms: estimator | estimators | ~estimate | ~estimates | ~estimated

A value worked out from a sample because the true one cannot be known. The average return of the last ten years is an estimate of the expected return.

Every estimate has a margin of error, and an estimator is the rule used to compute it. For returns the margin is wide: after ten years of a share index, the true average could easily be 5 points higher or lower. The optimiser does not know that and treats every estimate as a fact.

## Noise
id: noise
wiki: Randomness | Overfitting
terms: noise | noisy

The part of the data that is chance and will not repeat, as opposed to the signal, the part that means something.

In financial data the noise is far larger than the signal. The daily change of a share is almost entirely noise. A method that explains the past very well has often learned the noise, and will be wrong about the future for that reason.

## Statistical sample
id: sample
wiki: Sampling (statistics) | Data set
terms: ~sample | ~samples | sampling

The part of reality that you have data for. Here, the sample is the price history of the chosen years.

A sample can mislead in two ways: it can be too small, or it can be one-sided. Ten years without a crisis are both. No formula can repair that, which is why it helps to try periods with bad years, such as 2008 or 2022.

## Simulation
id: simulation
wiki: Monte Carlo method | Simulation
terms: simulated | simulation | simulations | simulate

Playing through many invented versions of the future or the past with a computer and looking at how they end. The usual name is Monte Carlo method, after the casino.

It shows the range of what could happen, where a formula only gives one number. The result is as good as the rules that were put in: if the rules know no crash, no simulated future contains one. More runs reduce the random error of the result and not the error in the rules.

## Random seed
id: random_seed
wiki: Random seed
terms: fixed seed | random seed

A starting number for the computer's random numbers. With the same seed, a simulation produces exactly the same "random" values again.

That way a run can be repeated and checked by others. The choice of the seed should not matter: if a different one changes the conclusion, there were too few simulated cases.

## Regression
id: regression
wiki: Regression analysis | Linear regression
terms: regression | regressions | regress

Finding the line, or the formula, that fits the data best. For example: by how much does a share move, on average, when the market moves by 1%?

A regression describes a relation and does not explain it. Two things can move together because a third moves both. Every additional explaining variable improves the fit to the past, even a meaningless one, so a good fit alone proves nothing.

## Residual
id: residual
wiki: Errors and residuals
terms: residual | residuals

What is left over when a formula has explained as much as it can: the actual value minus the value the formula gives.

Residuals show what the model missed. If they look random, the model has caught the pattern. If they are large in crises and small otherwise, the model works only in calm times. In the causal graph, the residuals tell which asset moved for reasons of its own.

## Eigenvalue
id: eigenvalue
wiki: Eigenvalues and eigenvectors | Principal component analysis
terms: eigenvalue | eigenvalues | eigenvectors | eigenvector

A table of how assets move together can be split into independent directions. Each direction is a mix of the assets (an eigenvector), and its eigenvalue says how much risk lies in it.

The first direction is usually "everything moves together" and has by far the largest eigenvalue. The smallest ones belong to mixes that seem to have almost no risk. Those are mostly errors of measurement, and an optimiser falls for them, which is why several methods here correct the eigenvalues.

## Autocorrelation
id: autocorrelation
wiki: Autocorrelation
terms: autocorrelation | autocorrelated | lag-1 autocorrelation

The correlation of a series with its own past. A value of 0.5 from one month to the next means that a good month tends to be followed by another good one.

Prices that are really traded have almost none, because everybody would use the pattern. A high value is typical for estimated or averaged data, such as house price indices. It means that the volatility you see is too low, and that the calculated luck tests are too kind.

## Standardised value (z-score)
id: standard_score
wiki: Standard score
terms: standardised | z-score

A number expressed as its distance from the average, in standard deviations. A value of 2 means "two standard deviations above average".

It makes different things comparable, such as a move of 1% in bonds and a move of 5% in bitcoin. For normally distributed data, values beyond 2 occur about once in twenty, and beyond 4 practically never. In markets, values beyond 4 do happen.

## Downside deviation
id: downside_deviation
wiki: Downside risk
terms: downside deviation | downside risk

Like volatility, but only results below a target count; everything above it is treated as if it had hit the target. Here the target is the risk-free rate.

The idea is that nobody complains about surprises on the upside. It is the lower part of the Sortino ratio. For assets that swing evenly in both directions, it tells you nothing that volatility does not. It differs for assets with rare but large losses.

## Independence
id: independence
wiki: Independence (probability theory)
terms: statistically independent | not independent

Two results are independent if knowing one tells you nothing about the other, as with two rolls of a die.

Many formulas assume that months are independent. That is roughly true for the direction of markets and wrong for their swings: wild days come in groups. Results from overlapping windows are not independent either, so ten similar results from them count for much less than ten.

## Chi-squared distribution
id: chi_squared
wiki: Chi-squared distribution
terms: chi-squared | χ² distribution | χ²

The distribution you get when you add up the squares of several normally distributed values. It tells how far a point with several coordinates usually lies from its centre.

Here it answers: how big must a set be to contain 80% of all months, if returns were normal and the estimates perfect? Neither is true, so sets of this size contain fewer months than they should. The conformal method measures the size instead.

## Dirichlet distribution
id: dirichlet
wiki: Dirichlet distribution
terms: Dirichlet distribution | Dirichlet distributions

A way to pick random weights that are all positive and add up to 100%. It produces the cloud of random portfolios behind the frontier.

One setting decides whether the weights come out even or lopsided. The app mixes several settings, so that the cloud contains balanced portfolios as well as ones with nearly everything in one asset.

## Prior and posterior
id: prior_posterior
wiki: Prior probability | Posterior probability
terms: prior probabilities | posterior probabilities | posterior

What you believe before and after taking new information into account. The prior is the starting point, and the posterior is the result.

In entropy pooling, the prior gives every past month a weight, with recent ones counting more. Your view is the new information. The posterior weights are the ones closest to the prior that agree with the view.

## Euclidean distance
id: euclidean
wiki: Euclidean distance
terms: Euclidean distance | Euclidean

The ordinary distance in a straight line, extended to more than three dimensions. Two months are close when all assets had similar returns in both.

It treats every asset alike, so a difference of 1% counts the same for bonds and for bitcoin. That is one reason why the robust portfolio moves towards equal weights as the radius grows.

## Closed form
id: closed_form
wiki: Closed-form expression
terms: closed form | closed-form

An answer that can be written as a formula and computed at once, with no search. The frontier with short selling and no limits has one, found by Robert Merton in 1972.

As soon as you add a rule such as "no short selling", the formula no longer applies, and a solver has to look for the answer step by step. In the end the result is just as exact.

## SLSQP
id: slsqp
wiki: Sequential quadratic programming | Gradient
terms: SLSQP | gradient

A method that walks towards the best point step by step. At each step it looks at the slope (the gradient), replaces the difficult problem by an easier one nearby, and solves that.

It is used for the highest deflated Sharpe ratio, a problem with possibly more than one peak. Such a walk ends at the nearest peak, so the app starts it from several places and keeps the best result.

## CVXPY and Clarabel
id: cvxpy
wiki: Convex optimization
link: [CVXPY](https://github.com/cvxpy/cvxpy) · [Clarabel](https://github.com/oxfordcontrol/Clarabel.rs)
terms: cvxpy | Clarabel

Two free software packages that this app uses to find the best weights. CVXPY lets a programmer write the problem down almost as in a textbook, and Clarabel solves it.

Both are used in research and industry. You do not have to know them to use the app. They are named so that others can check the results or repeat them with their own tools.

## Invertible matrix
id: invertible
wiki: Invertible matrix | Definite matrix
terms: invertible | positive semi-definite | inverse covariance

A table of numbers that can be "divided by", as one divides by a number other than zero. Many formulas for the best portfolio divide by the covariance matrix.

That fails when one asset is an exact copy of a mix of others, or has no risk at all. It becomes unreliable when it is nearly so, because then tiny errors turn into huge weights. A matrix of correlations typed in by hand can also be impossible, for example when A moves with B and B with C but A against C; the app refuses it.

## Viterbi algorithm
id: viterbi
wiki: Viterbi algorithm | Dynamic programming
terms: Viterbi

A quick way to find the most plausible sequence of hidden states behind a series of observations. It was invented for radio signals and is also used in speech recognition.

Here the hidden states are bull and bear markets. The method weighs how well each day fits a state against the penalty for switching, and finds the cheapest sequence over all days without trying every one of them.

## LiNGAM
id: lingam
wiki: Exploratory causal analysis | Independent component analysis
terms: DirectLiNGAM | LiNGAM

A method that tries to find out what causes what from data alone. It uses the fact that the leftover part of a cause looks random while that of an effect does not, provided that the data are not normally distributed.

It works well in simulations that meet its assumptions: straight-line effects, no loops, and no hidden common cause. Markets break the last one all the time. Its arrows are suggestions to think about.

## Exchangeable data
id: exchangeable
wiki: Exchangeable random variables
terms: exchangeable

Data whose order does not matter: if you shuffled the months, nobody could tell. The guarantee of conformal prediction rests on this.

Markets are only roughly like that, because calm and wild times come in stretches. That is why the promised coverage is met on average over many years and can fail for months when a crisis begins.

## Duality
id: duality
wiki: Duality (optimization)
terms: through its dual | dual problem

Many optimisation problems have a twin with the same answer that is much easier to solve. The twin is called the dual.

In entropy pooling, the original problem has one unknown for every past month, often more than a hundred. The dual has one for every view, often only one or two. That is why the answer appears at once.
