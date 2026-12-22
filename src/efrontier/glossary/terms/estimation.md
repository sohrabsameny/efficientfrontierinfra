# History and estimates

## History (years)
id: history_years
wiki: Time series
labels: ####-#-# to ####-#-#
terms: price history | ~history

How far back the prices go. Everything the app estimates (returns, volatility, correlations) comes from this stretch of history, so the choice matters more than most settings.

A long history gives steadier estimates and includes more kinds of markets, but it may describe a world that has changed. A short one is up to date and very noisy. Five years is a common compromise; try ten as well and keep only the conclusions that survive both. The youngest asset limits the history that all of them share.

## Return frequency
id: return_frequency
wiki: Time series | Rate of return
terms: return frequency

How often returns are measured: daily, weekly, monthly or quarterly. Five years of history give about 1,250 daily returns, 260 weekly, 60 monthly or 20 quarterly ones.

More returns make volatility and correlations more precise, but daily data has a trap: markets in different time zones close at different hours, so Tokyo and New York look less related than they are. Weekly is a good default. Use monthly or auto when one of your series is only published once a month.

## Weekly returns
id: weekly
wiki: Rate of return
labels: Weekly
terms: weekly returns

The change from the last price of one week to the last price of the next. Five years give about 260 of them, enough for steady estimates of risk.

This is the default because it strikes a balance. A week is long enough for markets in different time zones, and for assets that trade at weekends, to catch up with each other, and short enough to leave plenty of data.

## Daily returns
id: daily
wiki: Rate of return | Trading day
labels: Daily
terms: daily returns

The change from one day's closing price to the next: about 252 a year on stock exchanges and 365 for cryptocurrencies. They give the most data from a short history, which the 6-month windows on the Through time page need.

They also carry the most noise. Extreme days make the tails fat, and Tokyo, London and New York close at different hours, so correlations between regions come out too low. If the results change a lot when you switch to weekly, trust the weekly ones.

## Monthly returns
id: monthly
wiki: Rate of return
labels: Monthly
terms: monthly returns

The change from one month end to the next, twelve a year. They are close to what a long-term investor notices, and extreme moves are milder than in daily data.

Five years give only 60 of them, which is thin evidence for how assets move together, so take at least ten years. Choose monthly when an asset has monthly prices only, such as a house price index or a fund that reports once a month.

## Quarterly returns
id: quarterly
wiki: Rate of return | Real estate appraisal
labels: Quarterly
terms: quarterly returns

The change over three months, four a year. This suits private assets, such as property funds or private equity, whose values are published once a quarter.

Twenty years give just 80 returns, so every estimate is rough. Values of private assets are often appraised instead of traded, which smooths them and makes their risk look smaller than it is. Keep that in mind when you read the volatility, or type figures of your own on the Direct inputs page.

## Automatic frequency
id: auto_frequency
wiki: Time series
labels: Auto (coarsest among the assets)
terms: -

Lets the data decide: every asset is measured at the frequency of the one with the fewest prices. If one of them has month-end values only, all returns become monthly; if all have daily prices, returns are daily.

It is the safe choice when you add data of your own and are not sure how often it is published. The price is that one monthly series turns five years of daily data into 60 returns for everything, so check whether that asset is worth it.

## How expected returns are estimated
id: expected_returns_setting
wiki: Expected return | Arithmetic mean
labels: Expected returns
terms: -

The method that turns past returns into an expected return for each asset. The plain average treats every period alike; the exponentially weighted one gives more say to recent periods.

Neither can see the future, and the difference between the two is a fair picture of how uncertain this input is. The lowest-risk portfolio does not use expected returns at all, while the highest-return end depends on nothing else. Under More settings you can replace any estimate with a view of your own.

## Historical mean
id: historical_mean
wiki: Arithmetic mean
labels: Trailing mean
terms: historical mean | trailing mean | historical averages

The simple average of past returns, scaled to a year. Every period counts the same, whether it was last week or five years ago. On the method pages, trailing mean is the same average over a window that moves forward with the test.

It is the standard choice and easy to explain, but it assumes that the past is a fair sample of the future. Averages settle very slowly: to know the return of a share index to within about 2 points a year, you would need some 80 years of data.

## Exponentially weighted average (EWMA)
id: ewma
wiki: Moving average | Exponential smoothing
labels: Exponentially weighted (EWMA)
terms: EWMA | exponentially weighted

An average in which recent returns count more and old ones fade away smoothly. How fast they fade is set by the half-life: after that many periods, a return has half the weight it began with.

For the covariance it follows changes in risk quickly, which helps after a shock. For expected returns it leans towards whatever has risen lately, so it adds a momentum view without saying so. With a short half-life, the results can change a lot from one month to the next.

## EWMA half-life
id: halflife
wiki: Half-life | Exponential decay
labels: EWMA half-life (periods, 0 for the default)
terms: half-life | half-lives

The number of periods after which a return counts half as much as the newest one. With weekly returns and a half-life of 26, returns from half a year ago have half the weight, and those from a year ago a quarter.

It only matters when you chose an exponentially weighted estimate. Zero uses the default for the frequency: 126 days, 26 weeks, 12 months or 8 quarters. A shorter one reacts faster and is noisier; a longer one comes closer to a plain average.

## Ledoit-Wolf shrinkage
id: ledoit_wolf
wiki: Shrinkage (statistics) | Estimation of covariance matrices
labels: Linear (Ledoit-Wolf)
terms: Ledoit-Wolf | linear shrinkage | shrinkage | shrunken

A way to calm a noisy covariance estimate by pulling it towards a simpler picture, here one in which every pair of assets has the same correlation. How strongly to pull is worked out from the data: the noisier the sample, the stronger the pull.

Olivier Ledoit and Michael Wolf showed that this gives portfolios that hold up better, because extreme values in a sample are more often errors than facts. It is the default here. You will notice steadier weights, and correlations that lie a little closer to each other than in the raw data.

## Sample covariance
id: sample_covariance
wiki: Sample mean and covariance
labels: Sample
terms: sample covariance

The covariance computed straight from the returns, with no correction. It is unbiased, which means that it is right on average, yet any single estimate can be far off when there are many assets or few periods.

An optimiser makes this worse, because it picks exactly the pairs whose risk was underestimated. With 4 assets and 260 weeks the damage is small; with 50 assets it is severe. On the covariance shrinkage page it is included so that you can see what shrinkage changes.

## Start date
id: start_date
wiki: Time series
labels: Start date (optional)
terms: -

The first day of price history to use. It overrides the History slider, which is useful when you want to begin at an event, such as the launch of the euro or the low of March 2009.

Choosing a start date is choosing a story: beginning right after a crash makes every later return look better, and beginning at a peak does the opposite. Try a few dates before you conclude anything, and leave the field empty when you have no reason for one.

## End date
id: end_date
wiki: Backtesting
labels: End date (optional)
terms: -

The last day of price history to use; blank means today. On the Through time page the newest window ends here, and the others step back from it.

Set it in the past to see what the app would have told you at that time: stop at the end of 2019, note the best mix, then look at what the following years did to it. It is one of the simplest ways to learn how much to trust an optimiser.

## Returns used
id: returns_used
wiki: Sample size determination
labels: Returns | # weekly | # daily | # monthly | # quarterly
terms: -

How many periodic returns went into the estimates, and how often they were measured. Only dates on which every chosen asset has a price can be used, so the youngest asset, or the one with the most holidays, decides the count.

The more the better: as a rough rule, have at least ten returns for each asset, and far more if you plan to trust the expected returns. If the number is lower than you expected, look for an asset with a short history; removing it may add years to all the others.

## Data notes
id: data_notes
wiki: Data cleansing
labels: Data notes (#) | Warnings and data notes | Warnings
terms: -

Remarks about the data that did not stop the run: a history that starts later than you asked for, a currency conversion, missing days, or assets that trade on different days.

Read them when a result surprises you. The most common cause is one asset that shortened the common history for all of them. The note names it, and you can remove it or accept the shorter window.

## Estimation window
id: estimation_window
wiki: Walk forward optimization
labels: Estimation window (days)
terms: estimation window

How many past trading days are used each month to estimate returns and risk: 252 is about a year, 126 half a year. The window moves forward with the test, so each decision only uses prices known at the time.

Short windows adapt quickly and are noisy, which also means more trading. Long ones are steady and slow to notice change. There is no right answer, and picking the one with the best backtest is a classic way to fool yourself: choose one for a reason and leave it.

## Log scale
id: log_scale
wiki: Logarithmic scale
labels: Growth charts on a log scale
terms: log scale | logarithmic scale

An axis on which equal distances mean equal percentages: the step from 1 to 2 is as long as the step from 2 to 4. A steady 7% a year then appears as a straight line.

On an ordinary axis the early years of a long chart look flat and the last ones look wild, although the percentage moves were similar. Keep the log scale for long histories and for assets that grew many times over; switch it off to see plain amounts.

## More settings
id: more_settings
wiki: Parameter
terms: -

Choices that most people can leave alone: weight limits, views, comparison mixes, exact dates, chart options and the details of the two luck and robustness tests. Closed or open, the current values apply.

Change one thing at a time and compare the results, or you will not know what caused the difference. If you try many combinations and keep the best, tell the luck test how many you tried; otherwise its answer is too kind.
