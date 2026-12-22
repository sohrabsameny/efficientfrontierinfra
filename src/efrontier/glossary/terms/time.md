# Through time

## Through time
id: through_time
wiki: Walk forward optimization | Time series
labels: Through time: the maximum-DSR mix in rolling windows | Maximum-DSR portfolio through time
terms: -

This page repeats the search for the best mix in one stretch of history after another, for example every two-year window of the last 25 years. A single run gives one answer; this shows whether that answer would have been the same in other times.

Most people are surprised by how much the best mix changes. If it jumps from one asset to another each year, the winner of any single window says little about the next. Assets that keep a place in most windows are the ones the data really supports.

## Window
id: window
wiki: Time series
labels: Window length | Window # | Window #-# | Window * | ####-#### @ through_time | * ####-* #### @ through_time | * · DSR #%, * @ through_time
terms: rolling window | rolling windows | windows

One stretch of history, treated as if nothing else existed. The app estimates returns and risk from its prices alone, finds the mix with the highest deflated Sharpe ratio, and moves on to the next window.

A short window, such as 6 months, follows the market closely but rests on few returns, so its mix is mostly noise and rarely passes the luck test. Two or three years are steadier. Daily returns are needed for short windows, because an estimate takes at least 30 returns.

## Step between windows
id: window_step
wiki: Time series
terms: -

How far apart the windows are. With 2-year windows and a step of one year, each window shares half of its history with the next one.

Overlap makes the picture smoother but also makes neighbours look more alike than they really are, because they are partly the same data. For independent pieces of evidence, set the step equal to the window. A smaller step gives more windows and a longer wait.

## Go back
id: go_back
wiki: Time series
labels: Go back (years)
terms: -

How many years before the end date the oldest window starts. With 25 years, the picture covers the crash of 2000 to 2002, the financial crisis of 2008, the pandemic of 2020 and the rise in interest rates from 2022.

Few assets have prices for the whole time. An asset joins only the windows that its own prices cover, so the early windows may hold just the oldest ones. Going back further costs a little time and gives more kinds of markets to learn from.

## Each window's short-term rate
id: rf_window
wiki: Risk-free rate | United States Treasury security
labels: Risk-free rate per window
terms: short-term rate

Uses the interest rate that cash really earned in each window, in your base currency, averaged over the window. For US dollars it is the 3-month Treasury bill.

This matters more than it seems. Over 25 years the bill rate went from almost zero to above 5%, and the best mix moves with it: when cash pays 5%, a bond fund that returned 4% has a negative Sharpe ratio. Choose this unless you have a reason to compare all windows on one rate.

## One fixed rate
id: rf_fixed
wiki: Risk-free rate
labels: Fixed rate (% a year)
terms: -

Uses the same risk-free rate in every window, the one you type in. It answers a different question: how would these mixes compare if cash had always paid this much?

It keeps one thing constant, so that every change you see comes from the assets. The catch is that it judges old windows by a rate nobody could get at the time. The same number is also used for any window in which the real short-term rate is missing.

## Compute through time
id: compute_through_time
wiki: Walk forward optimization
terms: -

Runs the whole search once per window and shows the results as they fit together. With the default settings that is 24 windows at about one second each, plus the time to fetch the prices on the first run.

You can change settings freely before pressing it; nothing is computed until you do. The line under the form tells you how many windows your choices make, and warns you when they would hold too few returns.

## Windows computed
id: windows_computed
wiki: Time series
terms: -

How many of the windows gave a result. A window fails when fewer than two of your assets have prices for it, or when it holds too few returns for an estimate.

Missing windows are nearly always the oldest ones, from before some of your assets existed. To fill them, add an asset with a long history, such as a broad share index, a government bond fund or gold. Each asset you add also changes what the search can choose from.

## Mix passes the luck test
id: mix_passes
wiki: Statistical significance | Multiple comparisons problem
labels: Mix passes at #% confidence | Many looks
terms: -

In how many windows the best mix had a Sharpe ratio higher than the same search reaches on luck alone, at your confidence level.

Expect a small number. Two years of returns are seldom enough to prove anything, and with 24 windows about one would pass by chance even if nothing had skill. A run of neighbouring windows that pass is more convincing than a few scattered ones, although neighbours share part of their data.

## Change between windows
id: change_between
wiki: Rebalancing investments
labels: Change | Change from the previous window: bought above zero, sold below | average #% | #% changed
terms: -

How much of the portfolio would have to be traded to move from one window's best mix to the next: 0% for the same mix, 100% for a complete switch.

An average of 33% a year means that a third of the portfolio is replaced each time. Large changes have two costs: the trades themselves, and the doubt they cast on the method, since a truly good mix should not look wrong a year later. On the chart, bars above zero were bought and bars below were sold.

## Largest holding most often
id: largest_holding
wiki: Asset allocation
terms: -

The asset that had the biggest weight in the largest number of windows, with the count.

It is a quick measure of what has mattered over the years. An asset that led in many windows spread over time was useful in different kinds of markets. One that led only in neighbouring windows had a single good spell, which is a much weaker reason to rely on it.

## Window to inspect
id: window_to_inspect
wiki: Data and information visualization
terms: -

Chooses one window to look at closely. It is outlined on the chart, and its weights, luck test and other numbers appear below.

Move it slowly from the first window to the last and watch what enters and leaves the mix. Good places to stop are the windows around 2008, 2020 and 2022, when shares, bonds and cash behaved in very different ways.

## River of weights
id: river
wiki: Alluvial diagram | Area chart
labels: Maximum-DSR mix per * window | River
terms: -

Each column is the best mix of one window, stacked to 100%. Ribbons join an asset's block in one window to its block in the next, so you can follow it as it swells, shrinks or disappears.

A ribbon that keeps its width is an asset the search trusted all along. Ribbons that burst open and vanish show how much the answer depends on the years you happen to look at. Hatched columns could not be computed.

## Weight curves
id: curves
wiki: Line chart
labels: Each asset's weight, window by window (a gap where it has no prices) | Curves
terms: -

The same weights as in the river, but one line per asset, each measured from zero. This makes it easy to follow a single asset, which is hard in a stack.

Look for lines that stay at a similar height, and for pairs that mirror each other: when one always rises as the other falls, the search treats them as substitutes. A gap in a line means that the asset had no prices in that window.

## Weights across windows
id: weights_across
wiki: Box plot | Interquartile range
labels: ■ * avg #% · led # | * avg #% · led #
terms: -

One row per asset. Each tick is its weight in one window, the band covers the middle half of the windows, and the dot marks the average. "Led" counts the windows in which it was the largest holding.

A narrow band means that the search wanted about the same amount every time. A wide one, with ticks piled up at 0% and near 100%, means all or nothing: the asset was either the favourite or left out, and its average describes neither case.

## Path of the mix
id: path_of_mix
wiki: Ternary plot
terms: -

With three assets, every mix is a point in a triangle: each corner is 100% in one asset, and the middle is an equal split. The line joins the best mixes of all windows in order of time, thicker and darker for the recent ones.

A path that circles in one area shows a stable answer. One that runs from corner to corner shows that the winner kept changing, and with it the reason for choosing any one of these mixes. Larger dots are windows with a higher deflated Sharpe ratio.

## Return against volatility
id: return_vs_volatility
wiki: Scatter plot | Efficient frontier
terms: -

Where the best mix of each window landed: its risk from left to right and its return from bottom to top. The line joins the windows in order of time.

The scatter is the lesson. The same search on the same assets gave very different returns and risks in different years, so a single frontier is one snapshot of a moving picture. The most recent windows are shown stronger.

## Price history coverage
id: coverage
wiki: Survivorship bias
labels: Price history: filled where the asset covers the window | price history
terms: -

One row per asset: a filled dot means that its prices cover the window, a hollow one that it was not listed yet, so the window was computed without it.

Keep this in mind when you compare early and late windows, because they may have been choosing from different assets. Assets that exist today are also the ones that survived; the failures of the past are missing from the list, which makes every early window look a little better than it was.

## Risk-free rate over time
id: rf_lane
wiki: Risk-free rate
labels: Risk-free rate: *
terms: -

The interest rate on cash used for each window. It is shown because the best mix depends on it: the higher the rate, the more an asset must earn before it deserves a place.

Compare its long swings with the weights above. When cash paid almost nothing, bonds were often a large part of the best mix. As the rate rose, their lead over cash disappeared and other assets took over.

## Not computed
id: not_computed
wiki: Missing data
labels: Not computed: *
terms: -

The window has no result, and the reason is given beside it: too few assets with prices, or too few returns for an estimate.

Nothing is filled in or guessed for such a window, so the chart shows a gap or a hatched column. A longer window, a higher return frequency or an asset with a longer history usually solves it.

## Not listed
id: not_listed
wiki: Survivorship bias
labels: Which assets take part
terms: not listed

Assets that had no prices for this window, usually because they did not exist yet. The mix was chosen from the others.

An asset counts as listed when its prices begin by the start of the window, give or take a few weeks, and run into its second half. A long list here means that this window had less choice than the later ones, so compare its result with care.

## Play
id: play
wiki: Animation
labels: ▶ Play | ❚❚
terms: -

Walks through the windows one after another, highlighting each on every part of the chart. Press pause to stop at one that interests you.

Watching the mix change in order shows things that a table hides, such as slow shifts and sudden breaks. Look at the largest block first, then at the luck test of the same window: the most dramatic mixes often come from the least reliable windows.

## Every window as a table
id: every_window_table
wiki: Table (format)
labels: Every window
terms: -

All windows and their numbers in rows: weights, deflated Sharpe ratio, luck benchmark, return, volatility, change and the assets that were missing.

Click a column heading to sort by it. Sorting by the deflated Sharpe ratio shows which periods suited these assets best, and sorting by change shows when the answer flipped. The same table can be downloaded below as a CSV file.

## How to read the chart
id: how_to_read_chart
wiki: Data and information visualization
labels: Right | Left
terms: -

A short guide to each part of the picture, from the river of weights at the top to the price history at the bottom, and what the shapes and colours mean.

Read it once with the chart in view. The most important sentence in it is the last one: each mix is the best in hindsight for its own window, not a forecast, and with many windows a few will look convincing by chance.
