# Assets and data

## Asset
id: asset
wiki: Asset | Portfolio (finance)
labels: Assets
terms: ~asset | ~assets

Anything you can put money into and that has a price: a share, a fund, a bond, gold, a cryptocurrency. For this app an asset is a list of dates and prices with a short name, and it knows nothing else about it.

Pick between two and about ten to begin with. What matters most is not how good each one is but how differently they behave: a second share fund adds little to the first, while government bonds or gold can change the picture. With many assets and a short history, the optimiser finds patterns that are only noise.

## Category
id: category
wiki: Asset classes
labels: Categories | From the asset class
terms: asset class | asset classes

What an asset is exposed to: equities, bonds and cash, real estate, commodities, crypto, currencies, or something else. Assets of one category tend to rise and fall for the same reasons.

Use the buttons to shorten the list in the asset picker. The category follows what a fund holds and not its legal form: a fund that holds shares is under equities, although it is an ETF. When you add your own asset, choose the category yourself if it is a fund, because the app cannot see what is inside.

## Assets by category
id: assets_by_category
wiki: Asset classes
labels: Assets by category (#)
terms: -

A table of every asset you can choose, grouped by what it is exposed to, with its type, its currency and the place its prices come from.

Use it to look up what a short key stands for before you add it. A good starting portfolio takes one or two assets from several groups. If your favourites all come from one group, the frontier will be short and steep, because there is little risk to spread.

## Equities (shares)
id: equities
wiki: Stock | Stock market
labels: Equities
terms: equities | shares | share prices | equity

Shares are parts of companies. Whoever holds one owns a small piece of the business and gets a part of its profit through dividends and a rising price. "Equities" is the word professionals use for shares and share funds.

They have earned more than bonds and cash over long periods, and the price for that is deep falls: broad share funds lost more than half of their value between 2007 and 2009 and took years to recover. A single company can lose everything, which is why most portfolios use funds that hold hundreds of them.

## Bonds and cash
id: bonds_and_cash
wiki: Bond (finance) | Cash and cash equivalents
labels: Bonds
terms: bonds | bond fund | bond funds

Bonds are loans to governments or companies: you lend money, receive interest and get the loan back on a set date. Cash here means very short loans, such as Treasury bills, whose value hardly moves.

They are the calm part of most portfolios. A bond's price falls when interest rates rise, and more so the longer it runs: in 2022 long US government bonds lost almost a third. Bonds often rise when shares crash, but not always, and 2022 was a year when both fell together.

## Real estate
id: real_estate
wiki: Real estate investment trust | Real estate
labels: real_estate
terms: real estate | REIT | REITs

Offices, shops, warehouses and homes. The funds in this group hold the shares of companies that own buildings and pay out most of the rent, known as real estate investment trusts, or REITs.

Because REITs are traded on the stock exchange, they move much more like shares than like the house next door: US property funds fell by about 70% from 2007 to 2009. House price indices look far calmer, partly because they are averages published once a month. Do not compare the volatility of the two as if they were measured in the same way.

## Commodities
id: commodities
wiki: Commodity market | Commodity
labels: Commodity
terms: commodities | commodity

Raw materials that are the same wherever they come from: oil, wheat, silver, gold. They pay no interest and no dividends, so the only gain is a higher price.

Most funds do not store the goods but hold futures, contracts for later delivery that must be renewed again and again. Renewing can cost or earn money, which is why a fund can lose while the price in the news stays the same. Commodities can help when inflation surprises, and they can lose for a decade.

## Gold
id: gold
wiki: Gold as an investment
terms: gold

A metal that people have used to store wealth for thousands of years. It earns nothing, but it cannot go bankrupt, and it often holds up when trust in money or governments weakens.

Its price has little to do with shares, so a small holding often lowers the risk of a portfolio. It is not calm by itself: its volatility is close to that of a share index, and it fell by about 45% from 2011 to 2015. An optimiser that has just seen a good decade for gold will give it too much weight.

## Crypto
id: crypto
wiki: Cryptocurrency | Blockchain
terms: cryptocurrency | cryptocurrencies | crypto

Digital coins and tokens recorded on a public ledger called a blockchain that no single company runs. Bitcoin and Ethereum are the largest. They trade every day of the week, day and night.

Their volatility is several times that of shares, and all of the coins in the list have fallen by more than 80% at least once. A weight of 5% can supply three times that share of a portfolio's risk, so look at the risk contributions and not only at the weights. Their history is short and began with a rise that cannot be repeated from today's size.

## Currency pair
id: currency_pair
wiki: Currency pair | Foreign exchange market
labels: Currencies | fx
terms: currency pair | currency pairs

The price of one currency in another. EUR/USD at 1.10 means that one euro costs 1.10 US dollars. On Yahoo Finance such pairs end in =X, as in EURUSD=X.

As an asset, a pair shows only the change of the rate and not the interest you would earn on the foreign money, so the return is not complete. If you simply want to see your portfolio in another currency, change the base currency instead of adding a pair.

## Other (assets)
id: other
wiki: Alternative investment
labels: Other
terms: -

Everything that fits no other group, and also funds added without a category, because the app does not know what they hold.

If one of your own assets is listed here although it is, say, a share fund, remove it and add it again with the right category. The category only affects how assets are grouped and shown. It has no influence on the calculation.

## Name
id: name
wiki: Ticker symbol
terms: -

The full name of the asset, such as "iShares 20+ Year Treasury Bond ETF" for TLT. Charts use the short key because names are too long for them.

For your own assets you can write whatever helps you to remember what it is. If you leave it empty, the app takes the name from the source, or uses the key.

## Type
id: type
wiki: Security (finance)
labels: Asset class | instrument type
terms: -

What kind of thing the asset is: a stock, a fund, a futures contract, a currency pair, a series from a public database, or data of your own. The category next to it says what it is exposed to, which is a different question: a gold ETF and a gold futures contract have different types and the same category.

The type tells you what to watch for. Funds charge yearly fees that are already in their price, futures have to be renewed, and index values cannot be bought as such.

## Stock
id: stock
wiki: Stock | Public company
labels: Stocks | equity
terms: stock | stocks | company share

A share of a single company. Its price depends on the fortunes of the whole market and on what happens to that one firm.

The second part can be spread away by holding many companies, and you are not paid extra for bearing it. Single stocks also look better in a list like this one than they should: you know the names because they did well. The ones that failed are not here, and a frontier built from famous winners promises too much.

## ETF
id: etf
wiki: Exchange-traded fund | Index fund
labels: ETFs
terms: ETF | ETFs | exchange-traded fund | exchange-traded funds | index fund | index funds

An exchange-traded fund: a basket of many shares or bonds that you can buy and sell like a single share. Most follow an index, so they aim to match a market and not to beat it.

They are the simplest building blocks for a portfolio, because one ETF already holds hundreds of securities. Broad ones cost less than 0.1% a year, special ones 0.5% or more. The fee is taken out of the price every day, so the returns in this app are after fees.

## Fund
id: fund
wiki: Investment fund | Mutual fund
labels: Funds
terms: mutual fund | mutual funds

Money from many investors that is managed together. The fund publishes the value of one unit, its net asset value, usually once a day.

Funds without a price on an exchange can be added here with a file of their unit values. Check whether the values include the payouts: if a fund pays out income and the file shows only the unit value, the return is too low. Funds that own things without a daily market, such as buildings, look calmer than they really are.

## Index
id: index
wiki: Stock market index
labels: Indices
terms: index | indices | share index | share indices

A number that sums up a market, such as the S&P 500 for 500 large US companies. It is calculated by a set of rules and cannot be bought as such; index funds copy it.

Many well-known indices leave out dividends. The S&P 500 as quoted in the news shows 1.5 to 2 points a year less than an investor would have earned. When you have the choice, use an index fund or a version called "total return" instead of the plain index.

## Bond
id: bond
wiki: Bond (finance) | Duration (finance)
terms: bond | government bond | government bonds | Treasury bond | Treasuries

A loan with a contract: the borrower pays interest at fixed times and returns the full amount at the end. After it is issued, a bond can be sold to others, and its price changes from day to day.

The main risk of a good bond is a rise in interest rates, because then older bonds that pay less are worth less. The longer the bond runs, the more it falls. As a rough rule, a bond that ends in seven years loses about 6% when rates rise by one point. The other risk is that the borrower cannot pay.

## Futures
id: futures
wiki: Futures contract | Contango
labels: Futures contract | front-month futures
terms: futures contract | futures contracts | gold futures | front-month

A contract to buy or sell something at a fixed price on a later date, traded on an exchange. Prices for oil, gold and wheat are mostly set there. The contract nearest to its end is called the front month.

The series in this app joins one front month to the next. When the next contract costs more than the old one, the chart jumps up although nobody who held futures earned that jump. So a futures series shows the price of the material, and an investor's result can differ from it by several percent a year.

## FRED series
id: fred_series
wiki: Federal Reserve Economic Data
labels: FRED (St. Louis Fed) | FRED
terms: FRED

A series from FRED, the free database of the Federal Reserve Bank of St. Louis with hundreds of thousands of economic figures: interest rates, prices, exchange rates, house prices.

Use only series that are prices or index levels. An interest rate or an unemployment rate is a percentage, and its change from one month to the next is not a return. Some series arrive late: a house price index for September may be published at the end of November, so the newest value is already old.

## Synthetic asset
id: synthetic
wiki: Compound interest
labels: Synthetic | A synthetic asset
terms: synthetic asset | synthetic assets | synthetic

An asset that exists only as a formula, such as one dollar that grows by 6% a year, or an amount of gold that grows by 9% a year. The app computes its price for every day.

It answers questions like "what would a deposit at 6% do to my portfolio?". Take care: the formula knows no default, no delay and no bank closing its doors. An asset that grows steadily without any swings attracts all of the optimiser's money, and that result says more about the formula than about the world.

## Fixed-rate note
id: note
wiki: Mark-to-market accounting | Bond (finance)
labels: A fixed rate held as notes | A fixed-growth unit measured daily
terms: marked to market | mark to market | 2-year note | notes

A loan that pays a fixed rate for a few years. If market rates rise after you bought it, nobody would pay you the full price for it, so its value falls for a while; at the end you get the full amount back.

Marking to market means valuing it at what it would fetch today and not at what it promises for the end. That is the honest way to compare it with assets that have a daily price. A two-year note paying 6% would have moved by about 1% a year since 2000, while the same rate as a plain formula shows no movement at all.

## Your own data
id: own_data
wiki: Time series
labels: Your data | Your own data: the file | Two columns are enough: a date and a value | one date column and one value column | Adding assets and your own data | Adding assets, including your own data
terms: -

Prices or returns that you bring yourself, in a file or by pasting. It is the way to include something no public source knows: a pension fund, a private investment, or the record of your own account.

The smallest file has two columns, a date and a value. It should reach back several years, because the estimates only use dates that all chosen assets share, and one short history shortens the test for all of them. In the public app the data stays in the memory of your session and is gone when you close the page.

## Direct inputs
id: direct_inputs
wiki: Expected return | Efficient frontier
labels: Frontier from direct inputs | Direct input
terms: direct inputs

A frontier from numbers that you type in: an expected return and a volatility for each asset, and how strongly each pair moves together. No price history is needed.

Use it for assets without a price history, or to work with the long-term assumptions that banks and pension funds publish each year. It is also the best place to learn how the frontier reacts: change one return by half a point and see how much the weights move. Results that depend on past data, such as the deflated Sharpe ratio, are not available here.

## Priced in
id: priced_in
wiki: ISO 4217 | Currency
labels: Currency
terms: ISO code | ~currency | ~currencies

The currency in which the source quotes the price, as a code of three letters: USD for the US dollar, EUR for the euro. London prices are often quoted in pence, written GBp, where 100 make one pound.

The app converts every price into your base currency with the exchange rate of the same day. If you add your own data and leave the currency empty, the values are used as they are. A wrong code does not cause an error message but a wrong result, so check it.

## Source
id: source
wiki: Market data
labels: Data quality | Data source | yahoo:* | coingecko:* | binance:* | fred:* | synthetic:* | manual:* | csv:*
terms: -

Where the prices come from. "yahoo:SPY" means the symbol SPY at Yahoo Finance, "fred:DCOILBRENTEU" a series at FRED, "manual:MYFUND" your own data.

Free sources are good but not perfect: a stock split can be entered late, a price can be missing or wrong. If an asset shows a sudden jump that nothing explains, compare it with a second source before you trust the result. The same price can also differ slightly between sources because they close at different times of the day.

## Added by you
id: added_by_you
wiki: Session (computer networking)
terms: -

Marks the assets that you added yourself. All others are part of the app and the same for everyone.

In the public app your own assets last only as long as your session. Open "Your assets" and export them to a file if you want to use them again. On your own computer they are kept until you remove them.

## Key
id: key
wiki: Unique identifier | Ticker symbol
terms: -

The short code by which the app knows an asset, such as SPY or MYFUND. Charts, tables and configuration files use it. It may contain letters, digits and a few signs, up to 40 characters, and must be unique.

Choose something you will recognise in a crowded chart: five to eight letters are ideal. If the key is taken, pick another one, or tick the box that replaces your older asset with the same key.

## Aliases
id: aliases
wiki: Ticker symbol
terms: alias

Other names under which an asset is known: "gold" for GLD, "S&P 500" for SPY. In a configuration file or on the command line you can write either.

They save you from remembering ticker symbols. When a word could mean several things, the app follows its list: "gold" is the fund GLD, and "gold spot" is the price per ounce, XAU.

## From (origin)
id: origin
wiki: Provenance
labels: From @ library | built in | shared catalogue
terms: shared catalogue

Tells you how the asset got into the list. "Built in" assets come with the app. Those from the shared catalogue were suggested by visitors, checked automatically and approved by the maintainer.

Both kinds use public prices, and nobody is paid to be listed. Being in the list is no recommendation. It only means that the symbol works and that enough prices are available.

## Added (date)
id: added_date
wiki: Calendar date
labels: Added
terms: -

The day on which you added the asset. It says nothing about how far its prices go back.

To see the length of the history, select the row: the app then shows the number of prices with the first and the last date. If the last date is old, the source has stopped updating, and the asset will shorten every calculation it takes part in.

## Add an asset
id: add_asset
wiki: Security (finance)
labels: Add assets
terms: -

Brings an asset into the app that is not in the list yet. There are three ways: a file with your own data, the symbol of something traded publicly, or a description in plain words that a language model turns into a symbol.

Before you add a tenth share fund, ask what it brings that the others do not. A new asset helps most when it moves for different reasons. Prefer assets with at least five to ten years of history, since every calculation is limited to the period that all assets share.

## Which way to use
id: which_way
wiki: Market data
terms: -

A table that leads you to the right way of adding an asset. If it is traded publicly, use its symbol. If you have a file, use your own data. If you only know a name, let a language model search for it. If there is no history at all, use direct inputs.

The symbol is the best choice whenever it exists, because the prices update by themselves. Your own file has to be extended by hand.

## Rules (for a data file)
id: data_rules
wiki: Data validation | Comma-separated values
labels: Rules
terms: -

What a file must look like so that the app reads it correctly. The rules are generous: most files from a bank or a fund company work as they are.

If something is unclear, the app says how it understood the file and shows a preview. Take a moment to look at it. A wrong date order or percentages read as decimals do not stop the calculation, but they make the result worthless.

## Date column
id: date_column
wiki: Calendar date | ISO 8601
labels: Dates | Column names | No header row?
terms: -

The column that holds the dates. The app finds it by its heading, for example "date" or "month", or by its content.

The safest way to write a date is year-month-day, as in 2024-01-31, an international standard that cannot be misread. If the app picks the wrong column, because the file has two date columns for instance, choose the right one here.

## Value column
id: value_column
wiki: Column (database)
terms: -

The column that holds the prices or returns. If the file has only one column with numbers, the app takes that one.

With several, choose the one that includes dividends, often called "adjusted close" or "total return". The opening price, the highest price of the day or the trading volume would produce a result that looks reasonable and means nothing.

## Columns and sheet
id: columns_and_sheet
wiki: Spreadsheet
terms: -

Settings for files in which the app cannot find the right column by itself. Leave them empty at first and look at the preview.

You need them when a file has several columns of numbers, unusual headings, or an Excel workbook whose data is not on the first sheet.

## Excel sheet
id: excel_sheet
wiki: Microsoft Excel | Spreadsheet
labels: Excel
terms: Excel

The name of the sheet in an Excel workbook that holds the data. Without a name, the first sheet is used.

Only files ending in .xlsx work. If yours ends in .xls, open it and save it in the newer format. The app reads the results of formulas and not the formulas themselves, so save the workbook once after the last change.

## The values are
id: values_are
wiki: Rate of return
labels: What the values are
terms: -

Tells the app whether your numbers are prices or returns. It cannot know: a column with 1.2, 0.8 and 1.5 could hold prices, percentages or decimals.

Prices are levels, such as 101.20 and 103.75. Returns are changes, such as 2.5% or 0.025. If you choose wrongly, the preview shows it at once: a fund that supposedly earned 4,000% is almost certainly a list of percentages read as decimals.

## Prices or index levels
id: values_prices
wiki: Share price | Net asset value
terms: -

Choose this when each number is a level: a share price, the unit value of a fund, an index. All of them must be above zero.

The best series include dividends and other payouts, often called adjusted prices. With plain prices, a fund that pays out 3% a year looks 3 points worse than it is, and the optimiser will unfairly prefer funds that keep their income.

## Returns in %
id: values_pct
wiki: Percentage | Rate of return
labels: Returns in percent
terms: -

Choose this when each number is the change over one period in percent: 1.25 means a gain of 1.25%, and -3 a loss of 3%.

Monthly fund reports usually come in this form. The app chains the returns to an index that starts at 100. Make sure that they are all for the same length of time, and that a yearly total at the end of each row is not included.

## Returns as decimals
id: values_decimal
wiki: Decimal | Rate of return
terms: -

Choose this when a gain of 1.25% is written as 0.0125. Programs and spreadsheets often store returns this way, even when the cell shows a percent sign.

If in doubt, look at the size: typical monthly returns are below 0.1 as decimals and between -10 and 10 as percentages. The app warns you when the numbers look too large for the choice you made.

## Date order
id: date_order
wiki: Calendar date | ISO 8601
labels: Detect | Day first (31/01/2024) | Month first (01/31/2024)
terms: -

Whether 03/04/2024 means 3 April or 4 March. Most of the world writes the day first, the United States the month.

"Detect" looks at the whole file and takes the order that puts the rows in sequence, which is nearly always right. Set it yourself when the preview shows a strange start or end date. Dates written as 2024-04-03 have no such problem.

## Numbers (in a file)
id: number_format
wiki: Decimal separator
labels: Numbers
terms: -

How numbers may be written. A decimal point and a decimal comma both work, and so do thousands separators, percent signs, currency signs and brackets for negative values.

The app decides from the whole column whether 1.234 means a little more than one or more than a thousand. Check the preview if your numbers have exactly three digits after the separator, the only case that is truly ambiguous.

## Frequency (of the data)
id: data_frequency
wiki: Sampling (signal processing) | Time series
labels: Frequency
terms: -

How often the asset has a value: daily, weekly, monthly or quarterly. The app works it out from the typical gap between the dates.

The calculation can only be as fine as the coarsest asset. One quarterly fund among daily shares means that all of them are measured quarterly, with only four values a year. If that leaves too little data, run once without that asset and compare.

## Length (of the data)
id: data_length
wiki: Sample size determination
labels: Length
terms: -

How much history is needed. The app accepts three values but refuses to estimate with fewer than 30 returns, which is two and a half years of monthly data.

That is a technical minimum and not a sensible amount. Risk can be judged from a few years; for expected returns even 20 years leave wide margins of error. When one asset is much younger than the others, consider whether an older fund on the same market can stand in for it.

## Overlap
id: overlap
wiki: Missing data
terms: -

The period in which all chosen assets have prices. Only this period is used, because a relation between two assets can be measured only when both have a value.

Adding a coin that began in 2020 cuts a twenty-year history to the years since 2020, and the crash of 2008 disappears from view. The data notes tell you which asset limits the period. The page Through time handles this better, since assets join there as soon as they have prices.

## Comments and size
id: comments_size
wiki: Comment (computer programming) | Comma-separated values
terms: -

Lines that start with # are skipped, so you can keep notes in the file, such as where the data came from.

A file may have up to 200,000 rows and 20 megabytes, enough for several centuries of daily prices. If yours is larger, it probably holds prices for every minute; reduce it to one value a day first.

## Untidy rows
id: untidy_rows
wiki: Data cleansing
terms: -

What happens to damaged data. If a date appears twice, the later row counts. Rows whose date or value cannot be read are left out, with a message.

If more than a fifth of the rows are unreadable, the app stops, because then the choice of column or the date order is almost certainly wrong. Do not ignore the message about skipped rows: if they are all from one crisis year, the asset will look safer than it was.

## Upload a file
id: upload
wiki: Comma-separated values
labels: Upload | #MB per file • *
terms: CSV

Choose a file from your computer or drop it onto the field. CSV files, plain text and Excel workbooks work. CSV is the simplest format for tables: one line per row, with a comma between the columns.

The file goes to the server that runs this app, is read there and stays in the memory of your session. In the public app nothing is saved. If your data is confidential, run the app on your own computer, where it never leaves the machine.

## Or paste the data
id: paste
wiki: Cut, copy, and paste
terms: -

Copy the rows from a spreadsheet or a web page and put them here instead of uploading a file. Both columns are recognised, whether they are separated by commas, semicolons, tabs or spaces.

It is the quickest way for a short series of monthly values. For anything longer than a few hundred rows a file is safer, because copying from a web page can lose lines without telling you.

## Template
id: template
wiki: Comma-separated values
labels: Template: * | Template: prices or index levels | Template: returns in % | Template: returns as decimals
terms: -

An example file with the right columns and twelve invented rows. Open it in a spreadsheet, replace the rows with your own and save it as CSV.

There is one for prices, one for returns in percent and one for returns as decimals. Choose the same type on this page after uploading. The numbers in the template are made up and mean nothing.

## Preview
id: preview
wiki: Data validation
terms: -

Shows how the app understood your data: how many values, from when to when, how often, the total return and a chart.

Check three things: the first and last date, the total return, and that the line has no sudden jump. A mistake found here costs a few seconds. Later, it hides behind a frontier that looks perfectly normal.

## Market symbol
id: market_symbol
wiki: Ticker symbol
labels: A market symbol
terms: ticker | ticker symbol | ticker symbols | market symbol

Adds something traded publicly by its short code. The app then fetches the prices from the source each time they are needed, so the asset stays up to date.

The code must be the one the source uses. The same company can have several: Toyota is TM in New York and 7203.T in Tokyo. The prices are in different currencies and have different trading hours, so choose the exchange where most of the trading happens.

## Symbol
id: symbol
wiki: Ticker symbol
terms: -

The code of the asset at the chosen source. On Yahoo Finance, plain letters are US shares (AAPL), an ending marks another exchange (.L London, .T Tokyo, .DE Xetra in Frankfurt), a caret marks an index (^GSPC), =X a currency pair and =F a futures contract.

If you do not know it, type the name into the search field first. CoinGecko uses names such as "bitcoin", Binance uses pairs such as BTCUSDT, and FRED uses the code at the end of the page address of the series.

## Search Yahoo Finance
id: yahoo_search
wiki: Yahoo Finance
labels: Yahoo Finance
terms: Yahoo Finance

Finds the symbol for a name. Type a company, a fund or an index and choose from the results. Yahoo Finance is a free website with prices for shares, funds, currencies and coins from most of the world's exchanges.

Look at the exchange in each result: the same company is often listed several times. The prices used here include dividends and stock splits. They are free and unofficial, so errors are rare but possible.

## CoinGecko
id: coingecko
wiki: Cryptocurrency
link: [CoinGecko](https://www.coingecko.com)
terms: CoinGecko

A website that collects prices for thousands of cryptocurrencies from many exchanges and publishes an average weighted by trading volume.

Use it for coins that Yahoo Finance does not know. Its free service gives only the last year of history, too short for most calculations. For larger coins, Yahoo Finance or Binance reach further back.

## Binance
id: binance
wiki: Binance
terms: Binance

One of the world's largest exchanges for cryptocurrencies. Its prices are public, so the app can read them without an account, back to the day a coin was first traded there.

Prices are quoted against another coin, usually USDT, a token meant to be worth one US dollar. The app treats it as a dollar. In calm times the difference is a tiny fraction of a percent; in a crisis of trust it could be large.

## Check and add
id: check_and_add
wiki: Data validation
terms: -

Fetches the prices first and adds the asset only if that works. A mistyped symbol therefore never reaches your list.

Afterwards the asset is already selected on the Frontier page. Look at the message: it gives the number of prices and the first and last date. If the history is much shorter than you expected, the symbol may belong to a different or a newly listed product.

## Find with an LLM
id: find_llm
wiki: Large language model
terms: LLM | language model | large language model

Lets a language model, the technology behind chatbots, look for the asset you describe. It searches the data sources, checks that prices come back and proposes an entry. You decide whether to add it.

It is useful when you know what you want but not its symbol: "a cheap fund on Japanese shares in euros". Models can be confidently wrong, so compare the name and the first date with what you expected. This is the only part of the app that uses a language model. No calculation depends on it.

## Provider
id: provider
wiki: Large language model
labels: anthropic | openrouter | auto @ add_assets
terms: -

The company whose language model does the search: Anthropic, or OpenRouter, which passes requests on to models of many makers. "Auto" recognises it from the beginning of your key.

You need an account with one of them. They bill you for each search by the amount of text the model reads and writes. The app takes no part in it and adds nothing to the price.

## API key
id: api_key
wiki: API key
terms: API key | API keys

A secret code that lets a program use a paid service in your name. Whoever has it can spend your money, so treat it like a password.

The app uses the key only for requests from your own session, keeps it in memory and never saves or logs it. Create a separate key with a low spending limit for uses like this one, and delete it when you no longer need it. Never put a key into a file that you share.

## Model
id: model
wiki: Large language model
labels: Model (optional)
terms: -

Which language model to use. Leave it empty for the default, which is good at this task.

Larger models are slower and cost more, and smaller ones are more likely to pick the wrong share class or exchange. Enter the name exactly as the provider writes it, for example with the maker in front if you use OpenRouter.

## Describe the asset
id: describe_asset
wiki: Natural language processing
labels: Find it
terms: -

Write what you are looking for in your own words, in any language: a company, a fund with certain features, a coin.

The more exact, the better: name the market, the currency and the exchange if you care about them. "World shares" fits hundreds of funds; "an ETF on the MSCI World, in euros, on Xetra" fits a handful.

## Preferred key
id: preferred_key
wiki: Unique identifier
labels: Preferred key (optional)
terms: -

The short code that you would like the asset to have. Leave it empty and the model suggests one, usually the ticker symbol.

A key of your own helps when the symbol says little, as with Asian shares, whose symbols are numbers: TOYOTA is easier to read in a chart than 7203.T.

## Proposal
id: proposal
wiki: Large language model
labels: Discard
terms: -

What the language model found: the symbol, the source, the name, the currency, how sure it is, and other candidates. Nothing has been added yet.

Check that the currency and the exchange are what you want and that the prices go back far enough. "Discard" throws the proposal away and changes nothing. If it is wrong, describe the asset more precisely and try again.

## Add to your assets
id: add_to_assets
wiki: Portfolio (finance)
labels: Use on the Frontier page | Go to the Frontier page
terms: -

Puts the asset into your list and selects it on the Frontier page, so that the next calculation includes it.

Adding it does not change any result by itself. Press "Compute frontier" afterwards and compare the new frontier with the old one: if it hardly moves, the asset brings nothing that the others do not already have.

## Your assets
id: your_assets
wiki: Portfolio (finance)
terms: -

The assets that you added yourself. Select a row to see its prices, use it on the Frontier page, suggest it for everyone or remove it.

In the public app this list lives in your browser session and disappears with it. Export it to a file before you leave. Nobody else can see your list.

## Suggest for the shared catalogue
id: suggest
wiki: GitHub | Open-source software
labels: Share an asset with everyone
terms: -

Proposes your asset for the list that every visitor sees. It opens a form on GitHub, the website where the source code of this app lives, with the details filled in. You need a free account there.

Only public symbols can be shared, never your own data. A program checks that prices arrive, and then a person decides. It can take a few days, and the asset appears for everybody with the next version of the app.

## Remove
id: remove
wiki: File deletion
terms: -

Takes the asset out of your list. If it was your own data, the imported values are deleted as well, and there is no undo. Export your assets first if you might need them again.

Results you have already computed stay on the screen until the next calculation. Shared assets cannot be removed; you simply leave them unselected.

## Export and import
id: export_import
wiki: JSON
labels: Export your assets (JSON) | Import a bundle | Import | Replace assets with the same key | Replace the existing asset *
terms: bundle

Saves all of your own assets, with their data, to one file called a bundle, and loads such a file again. Use it to keep your work between visits or to move it to another computer.

The file is in JSON, a text format that both people and programs can read. It contains your data in plain form, so store it where you would store the original files. If one of your assets already has the same key, the import stops and says so, unless you choose to replace it. API keys are never part of the file.

## Built-in and shared assets
id: shared_assets
wiki: Asset classes
terms: -

The list that every visitor starts with: funds for the main asset classes, some well-known companies from five markets, precious metals, oil, wheat and the largest cryptocurrencies.

It is meant for learning and trying things out. Most of the companies are household names that did very well, so a frontier built from them looks far better than anything you could have chosen at the start. Use broad funds for serious questions.

## Net asset value (NAV)
id: nav
wiki: Net asset value
labels: NAV
terms: NAV | NAVs | net asset value

What one unit of a fund is worth: everything the fund owns minus what it owes, divided by the number of units. Funds publish it once a day, and some private funds only once a quarter.

An ETF's price on the exchange can differ slightly from it. For funds whose holdings have no daily price, such as buildings or private companies, the value is an estimate that changes slowly. The fund then looks calmer than what it owns.

## Price
id: price
wiki: Share price | Market data
labels: Prices | Level | Index (start = 100)
terms: closing price | closing prices | ~price | ~prices

What one unit of an asset cost at a point in time. The app uses one price a day, the closing price: the last one at which it was traded before the exchange closed.

A price alone tells you nothing about whether something is cheap. A share at 10 can be dearer than one at 1,000, because it depends on how many shares there are. Only the change from one day to the next counts here, which is why the app turns all prices into returns before it does anything else.

## Total return
id: total_return
wiki: Total return | Dividend
terms: total return | total-return | dividend-adjusted | dividends | dividend

The gain from an investment including everything it paid out, as if each dividend and each interest payment had been reinvested on the same day.

It is the fair way to compare assets, since some pay out much and others nothing. For shares, dividends have made up a large part of the long-term gain. The prices from Yahoo Finance in this app are adjusted in this way. Series from FRED and many index values are not.

## Smoothed series
id: smoothed
wiki: Real estate appraisal | Autocorrelation
labels: Riskless and smoothed assets
terms: smoothed

Values that are estimated or averaged and not taken from daily trading: house price indices, private equity funds, property funds valued once a quarter. Bad news reaches them slowly and in small steps.

Their volatility and their correlation with shares come out much too low. An optimiser loves them for that reason and gives them far too much weight. Limit such assets with a maximum weight, or replace them with something traded that owns similar things.

## Riskless assets
id: riskless
wiki: Risk-free rate | Division by zero
terms: riskless

An asset whose value never swings, such as money that grows by a fixed rate. Its volatility is zero, and that breaks several calculations.

If it earns more than the risk-free rate, the Sharpe ratio becomes infinitely large, because it is divided by zero. Measures that weight by risk cannot be computed either, so they are skipped with a note. In the real world, no investment that beats the risk-free rate is without risk.

## Publication lags
id: publication_lag
wiki: Publication
terms: -

The time between the period that a number describes and the day on which it is published. The US house price index for a month appears about two months later.

In a backtest this matters: on 30 September nobody knew the September value. The app labels such values with the month they belong to and not with the day they became known, so do not read a trading signal into them.

## Market
id: market
wiki: Financial market | Efficient-market hypothesis
terms: ~market | ~markets | financial market | financial markets

All buyers and sellers of something, and the prices they agree on. "The market rose" usually means that a broad share index went up.

Prices already contain what is publicly known, because thousands of professionals compete to use every piece of news first. That makes it hard to do better than the market with public data, and nearly impossible after costs. Results in this app that seem to do so easily deserve doubt.

## Trading day
id: trading_day
wiki: Trading day
terms: trading day | trading days | trading calendars | business days

A day on which an exchange is open. The New York exchange has about 252 a year, while cryptocurrencies trade on all 365.

Holidays differ from country to country. When assets from several exchanges are combined, only the days on which all of them traded can be used: about 220 a year for New York, London, Tokyo and Shanghai together. Weekly returns avoid most of the trouble.

## Capital market assumptions
id: capital_market_assumptions
wiki: Expected return
terms: capital-market assumptions | capital market assumptions

Estimates by banks and asset managers of what each asset class will return over the next ten years or so, with volatilities and correlations. Many publish them every year.

They rest on today's yields and valuations and not on past returns, which makes them more sensible inputs for a frontier. The experts disagree by several points, so try the figures of two or three of them and see which conclusions stay the same.

## Private assets
id: private_assets
wiki: Private equity | Alternative investment
terms: private assets | private asset | private equity

Investments that are not traded on an exchange: companies, buildings, loans, infrastructure. Their value is estimated a few times a year by experts.

Large funds hold a lot of them and often report high returns with little swing. Part of the calm comes from the rare estimates. If you put such numbers into the app as they are, private assets will take over the portfolio. A common correction is to raise the reported volatility to that of similar listed companies.
