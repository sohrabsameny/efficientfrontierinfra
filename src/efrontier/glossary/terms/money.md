# Currencies and interest rates

## Risk-free rate
id: risk_free_rate
wiki: Risk-free rate | United States Treasury security
labels: Risk-free rate (% a year) | Risk-free | Cash and the risk-free rate
terms: risk-free rate | risk-free

What your money would earn over the same time with practically no risk of loss, usually read from short-term government bills in the currency you count in. Every risky investment has to promise more than this, or nobody would hold it.

It is subtracted from returns in the Sharpe ratio, and it is where the capital market line starts. Raising it makes calm portfolios look less attractive and moves the best mix towards riskier assets. Use a rate that fits your currency and period: US bills paid almost nothing in 2021 and more than 5% in 2023. Changing the base currency sets it to that currency's latest short-term rate.

## Cash
id: cash
wiki: Cash and cash equivalents | Money market
labels: Prices and cash | Cash: *
terms: cash

Money that is not invested in any of your assets. On the method pages it earns the short-term interest rate of the base currency, day by day, as money in a savings account or a money market fund would.

It is the yardstick for everything else: a strategy that takes risk should beat it. It is also a place to go. The regimes method moves an asset's share into cash when its market turns bad, and any part of a portfolio that is not used stays there.

## Base currency
id: base_currency
wiki: Foreign exchange risk | Functional currency
terms: base currency

The currency you count in. Every price is converted to it at the exchange rate of its day before returns are measured, so gains and losses from currencies are part of the result, as they are for a real investor.

The same asset has a different return and risk in each currency: for someone who counts in yen, US shares also rise when the dollar rises. Choose the currency you will spend the money in. Changing it also sets the risk-free rate to that currency's latest short-term rate; no hedging and no conversion fees are included.

## Exchange rate
id: exchange_rate
wiki: Exchange rate | Currency pair
labels: Exchange rates | Rates | Into * only (CSV)
terms: exchange rate | exchange rates

The price of one currency in another: 1 EUR = 1.10 USD means that a euro buys 1.10 dollars. It changes all day on the largest market in the world, moved by interest rates, trade, inflation and expectations about all of them.

For an investor it is a second asset hidden inside every foreign one. If a foreign share gains 5% while its currency loses 5%, you end up almost where you started. This page shows the rates that the app uses to convert prices, so you can see how much of an asset's story is really about its currency.

## One unit in the base currency
id: unit_in_base
wiki: Exchange rate
labels: 1 * in * | #% since *
terms: -

How much one unit of this currency is worth today in your base currency, with the change since the start of the period below it.

The change tells you what holding that currency alone would have done for you, before any interest. A currency that has lost ground often paid higher interest in return, so the picture is not complete without the short-term rate in the table further down.

## Value of each currency over time
id: currency_chart
wiki: Exchange rate | Logarithmic scale
labels: Value of each currency in *, first day = 100
terms: -

All the currencies against your base currency, each set to 100 on the first day so that they can be compared. A line at 120 means that this currency now buys 20% more of your base currency than at the start.

Long, slow moves of 20% to 40% are normal between large currencies, and they can last for years. Compare that with the returns you expect from your assets, and you will see why the choice of base currency can change which portfolio looks best.

## Every conversion today
id: conversion_table
wiki: Exchange rate | Currency pair
labels: in * @ currencies | One unit @ currencies | Every conversion
terms: -

One row for each currency, showing what one unit of it buys in each of the others at the latest rate. Read across: the row says what you have, the column says what you get.

All 20 conversions go through the US dollar, so they fit together exactly: going from yen to euros and on to pounds gives the same result as going to pounds directly. Real money changers add a margin of up to a few percent, which is not included.

## US dollar (USD)
id: usd
wiki: United States dollar
labels: USD | 1 USD | USD · US dollar | US dollar
terms: US dollar

The currency of the United States and the most widely used one in world trade and finance. Most commodities are priced in it, and central banks hold more of their reserves in dollars than in any other currency.

It tends to rise in crises, when investors look for safety, which softens the losses of someone who counts in another currency and holds US assets. If you count in dollars, foreign assets bring the opposite: their currencies often fall at the same time as their prices. Cash here earns the 3-month US Treasury bill rate.

## Chinese yuan (CNY)
id: cny
wiki: Renminbi
labels: CNY | 1 CNY | CNY · Chinese yuan | Chinese yuan
terms: yuan

The currency of mainland China, officially called the renminbi, with the yuan as its unit. Until July 2005 it was fixed at about 8.28 to the dollar. Since then it has been managed: China's central bank sets a daily reference rate and lets the market move only a little around it.

That makes it calmer than other major currencies, so for someone who counts in yuan, dollar assets behave almost as they do for an American. Do not read the calm as freedom from risk, since a managed rate can be changed in steps. Cash here earns the 3-month interbank rate in China.

## Japanese yen (JPY)
id: jpy
wiki: Japanese yen
labels: JPY | 1 JPY | JPY · Japanese yen | Japanese yen
terms: yen

The currency of Japan. One yen is a small amount, less than one US cent in recent years, so prices look large. For most of the last 25 years interest rates in Japan were close to zero.

Because borrowing in yen was so cheap, many investors borrowed there to invest elsewhere, and in crises they paid the loans back in a hurry, which often made the yen jump. For someone who counts in yen, foreign assets therefore carry noticeable currency risk in both directions. Cash here earns the overnight call rate.

## Euro (EUR)
id: eur
wiki: Euro
labels: EUR | 1 EUR | EUR · Euro
terms: euro

The common currency of the euro area. It was introduced for accounts and markets on 1 January 1999 and as notes and coins in 2002. The European Central Bank in Frankfurt sets its interest rates.

Its history therefore starts in 1999, and charts in euros cannot go back further. For someone in the euro area, a home bond fund has no currency risk, while a US one swings with the dollar, often more than the bonds themselves do. Cash here earns the euro overnight rate, €STR since October 2019.

## Pound sterling (GBP)
id: gbp
wiki: Pound sterling
labels: GBP | 1 GBP | GBP · British pound | British pound | GBp
terms: pound sterling | pounds

The currency of the United Kingdom, and one of the oldest still in use. Shares in London are quoted in pence, a hundredth of a pound, which the app writes as GBp and converts for you.

It has had sudden breaks: it left the European exchange rate system in September 1992 and fell sharply on the day after the vote on EU membership in June 2016. Large British companies earn much of their income abroad, so their shares often rise when the pound falls. Cash here earns the overnight rate SONIA.

## Short-term rate
id: short_term_rate
wiki: Overnight rate | Interest rate
terms: -

The interest that very safe money earns for a few days to three months in each currency, given per year. It is what cash earns here in the backtests and in the Through time page.

Compare the currencies: a higher rate is not a free gift, because currencies with high rates have often lost value over time. Changing the base currency on any page also sets the risk-free rate to that currency's figure in this column.

## Where the rates come from
id: rates_source
wiki: Federal Reserve Economic Data | Reference rate
labels: Federal Reserve
terms: H.10 | noon buying rates | Federal Reserve

The daily exchange rates are the noon buying rates in New York that the Federal Reserve publishes in its H.10 release. The most recent days, not yet in that release, come from Yahoo Finance.

One official source for all currencies means that the numbers agree with each other and reach back decades. A noon rate in New York differs a little from the closing time of a share in Tokyo or London, which matters for daily returns and hardly at all for weekly ones.

## Treasury bill
id: tbill
wiki: United States Treasury security
labels: 3-month T-bill
terms: Treasury bill | T-bill | T-bills | Treasury bills

A loan to the US government for a year or less. It pays no coupon; you buy it slightly below its face value and get the full amount at the end. The 3-month bill is the usual stand-in for a risk-free investment in dollars.

Its rate follows the policy of the Federal Reserve closely: near zero from 2009 to 2015 and again from 2020 to early 2022, above 5% in 2023. When it is high, a portfolio has to earn a lot more before it is worth any risk.

## Interbank rate
id: interbank
wiki: Interbank lending market | Shibor
terms: interbank rate | interbank

The interest that banks charge each other for short loans without security. For Chinese yuan the app uses the 3-month rate of this kind as the return on cash.

It is usually a little higher than the rate on government bills, because a bank can fail and a government that prints its own money rarely does. In calm times the difference is small. In a banking crisis it opens up quickly, which makes it a well-known warning sign.

## Overnight call rate
id: call_rate
wiki: TONAR | Call money
terms: overnight call rate | call rate

The interest at which Japanese banks lend yen to each other from one day to the next, without security. Its average is known as TONAR, and the Bank of Japan steers it as its main policy rate.

It was close to zero or slightly below it for most of the last 25 years, and began to rise in 2024. For someone who counts in yen this means that cash earned almost nothing for a very long time, so nearly any asset looked good against it.

## €STR
id: estr
wiki: Euro short-term rate
terms: €STR | euro short-term rate

The euro short-term rate: the average interest at which banks in the euro area borrow overnight from other financial institutions. The European Central Bank has published it since October 2019.

It replaced an older rate called EONIA, which had come to rest on too few real transactions. It was below zero until 2022, so cash in euros lost a little money each year. The app uses it from October 2019, and an overnight interbank rate for the years before.

## SONIA
id: sonia
wiki: SONIA (interest rate)
terms: SONIA

The Sterling Overnight Index Average: the average interest on overnight borrowing in pounds without security. The Bank of England publishes it every working day.

It took the place of LIBOR as the main reference rate in pounds after LIBOR was found to have been manipulated. Because it is based on real transactions and lasts one night only, it is about as close to risk-free as a market rate gets.

## Currency hedging
id: hedging
wiki: Foreign exchange hedge | Foreign exchange risk
labels: No hedging, no conversion costs
terms: hedging | hedged | unhedged | currency risk | exchange-rate risk

Protection against changes in exchange rates. A hedged fund on US shares for investors in euros agrees today on the rate at which it will change the dollars back, so that only the shares matter and not the dollar.

The app assumes no hedging: a foreign asset earns its own return plus the change of its currency. For shares, that adds some risk and sometimes spreads it. For foreign bonds, the currency often moves more than the bond, so an unhedged foreign bond is no safe asset. Hedging costs roughly the difference between the two countries' interest rates.

## Interest rate
id: interest_rate
wiki: Interest rate | Central bank
terms: interest rate | interest rates

The price of borrowing money for a year, in percent. Central banks set the rate for very short loans; rates for longer ones form in the market.

It touches everything: when rates rise, existing bonds lose value, saving pays more, and shares and property usually become less attractive. In this app it appears as the risk-free rate, the bar that every risky investment has to clear.

## Inflation
id: inflation
wiki: Inflation | Real and nominal value
terms: inflation

The rise of prices in general. At 2% a year, money loses about a third of its buying power in twenty years; at 5%, almost two thirds.

All results in this app are in plain money, without taking inflation off. For a long period, subtract about the yearly inflation rate from a return to see what is really left. An account that pays 2% while prices rise by 3% loses value, however safe it looks.

## Yield
id: yield
wiki: Yield to maturity | Yield curve
terms: Treasury yield | Treasury yields | yields | bond yield | bond yields

What a bond earns per year if you buy it at today's price and hold it to the end. It moves opposite to the price: when a bond becomes cheaper, its yield rises.

The yield of a good government bond is a fair estimate of what it will return over its remaining life, much better than its past return. After a long fall in yields, past bond returns look great and cannot be repeated.

## Maturity
id: maturity
wiki: Maturity (finance)
terms: maturity | maturities

The day on which a bond or a loan is paid back, or the time left until then.

The longer the maturity, the more the price reacts to interest rates. Two-year notes hardly move, thirty-year bonds can fall by a third. Match it to your plans: money that you need in two years belongs in something that matures in about two years.

## Credit risk
id: credit_risk
wiki: Credit risk | Bond credit rating
terms: credit risk | default risk

The danger that a borrower does not pay back, or not in full. Rating agencies grade it with letters, from AAA for the safest downwards.

It is the hidden side of high interest: whoever pays much more than a government has to, because lenders see a risk. Such an investment can look perfectly calm for years and then lose a large part at once. Volatility measured before that day gives no warning.

## Liquidity
id: liquidity
wiki: Market liquidity | Liquidity risk
terms: liquidity | liquidity risk | illiquid | liquid markets

How quickly you can sell something without pushing its price down. Large share funds are very liquid; a house or a stake in a private company is not.

The problem shows in a crisis, when many want to sell at once and buyers disappear. Assets that are hard to sell also have few prices, so they look calmer than they are. The app does not know how large your orders are and assumes that you can always trade at the closing price.

## Securitisation
id: securitisation
wiki: Securitization | Collateralized loan obligation
terms: securitisation | securitisations

Bundling many loans, such as mortgages or company loans, and selling slices of the bundle to investors. The safest slice is paid first and the riskiest last.

The best slices have rarely lost money, even in 2008, but some of those built from bad mortgages did. The idea works as long as the loans do not all fail for the same reason. The fund JAAA in this app holds such slices of company loans.
