# Finding your way in the app

## Analyse (menu)
id: analyse
wiki: Portfolio optimization
labels: Analyse
terms: -

The three pages that build portfolios: the frontier for one period, the best mix through time, and a frontier from numbers you type in.

Start with Frontier. Once you have a result you understand, Through time shows whether it would have been the same ten or twenty years ago, which is often a sobering sight. Direct inputs is for assumptions of your own.

## Help (menu)
id: help
wiki: User guide
labels: Help
terms: -

The guide and the glossary. The guide explains how to add assets and how every number is calculated, with formulas. The glossary explains the words.

If a number surprises you, look it up in the guide's second part. It names the exact formula and the paper behind it, so that you or somebody else can check the result independently.

## Guide
id: guide
wiki: User guide
labels: The guide explains every rule, with examples
terms: -

Two chapters: how to bring your own assets and data into the app, and how the frontier and all other results are computed.

The second chapter is written for people who want to check the method. If formulas are not your thing, read only its last section, on where the estimates mislead. It is the most useful page in the whole app.

## Glossary
id: glossary
wiki: Glossary
labels: Search the glossary | Topic | Topics | # results | # result | Portfolios and the frontier | History and estimates | Skill, luck and overfitting | Robustness | The fourteen methods | Currencies and interest rates | Assets and data | The shared assets | Mathematics and statistics | Finding your way in the app
terms: ~glossary

Every term used in the app, explained in at least two paragraphs, with links to Wikipedia or to the original paper. Search for a word, or read a topic from top to bottom as a short course.

The same explanations appear when you rest the pointer on a phrase anywhere in the app. The page is the better choice on a phone, with a keyboard or a screen reader, or when you want to compare several terms.

## Explain phrases on hover
id: explain_hover
wiki: Tooltip
labels: Explain phrases when the pointer rests on them
terms: -

When this is on, resting the pointer on a phrase for half a second opens a card that explains it. Terms inside a sentence have a dotted line below them. Move the pointer into the card to scroll or to open a link; press Esc to close it.

Turn it off if you know the terms and the cards get in your way. The question marks next to the settings keep working, and the glossary stays available under Help.

## Language
id: language
wiki: Internationalization and localization
labels: Language · اللغة · 语言 · زبان | Language | English | العربية | 简体中文 | فارسی
terms: -

The language of the whole app: its pages, charts, messages, reports, guide and these explanations. You can choose English, Arabic, Simplified Chinese or Persian. For Arabic and Persian the page turns round, because they are written from right to left; the axes of the charts still run from left to right, as they do in technical work in all four languages.

Your choice is remembered in this browser only. Tickers, currency codes, the names of funds and papers, and a few short forms that professionals use everywhere, such as DSR, stay in English. Files for other programs (CSV, JSON and YAML) are the same in every language, so that a file saved in one opens in another.

## Compute frontier
id: compute_frontier
wiki: Portfolio optimization
labels: Compute
terms: -

Starts the calculation with the settings above. Nothing is updated while you change a setting, so that you can prepare a run in peace; the results on the screen belong to the last time you pressed the button.

The first run takes longer because prices have to be fetched, and later ones use the stored prices. If you have changed something and the results look the same, check whether you pressed the button again.

## Open (a method's page)
id: open_method
wiki: Web page
labels: Open
terms: -

Goes to the method's own page, where you find its settings, its charts and tables, and the evidence for it.

The result you just computed comes along, so you do not have to run it again. Change one setting at a time there, and remember that each new attempt makes it easier to find something that looks good by luck.

## Downloads
id: downloads
wiki: File format
terms: -

Everything the run produced, as files: a report to read, tables for a spreadsheet, the full data for a program, and the settings so that the run can be repeated.

The files are made on the spot and not stored anywhere. If you want to keep a result, download at least the report and the configuration. Prices are revised now and then, so the same run may give slightly different numbers next month.

## Interactive report (HTML)
id: report_html
wiki: HTML
terms: -

One file with all charts and tables of the run. It opens in any browser, works without an internet connection, and the charts can be zoomed. These explanations are included.

It is the best format for showing somebody a result, because it also contains the settings and the data notes. Send the whole file and not a picture of one chart: a frontier without its period and its assumptions cannot be judged.

## Tables (CSV)
id: csv_tables
wiki: Comma-separated values
labels: Tables (CSV, zip) | Table (CSV) | Growth (CSV) | All 20 conversions, daily (CSV)
terms: -

The numbers behind the charts in CSV, a plain text format that every spreadsheet opens. Several tables come together in one zip file, which you unpack first.

The files use a decimal point and commas between the columns. If your spreadsheet puts everything into one column, use its import function and choose the comma as separator. Weights and returns are written as decimals, so 0.25 means 25%.

## Report (JSON)
id: report_json
wiki: JSON
labels: Everything (JSON)
terms: JSON

The complete result in JSON, a text format made for exchange between programs. It contains every number at full precision, the settings and all warnings.

It is meant for programmers who want to use the results in their own tools. To read the results yourself, take the HTML report or the tables instead.

## Configuration (YAML)
id: config_yaml
wiki: YAML | Configuration file
labels: In a configuration file | config
terms: configuration file | config file | YAML

A small text file with all the settings of the run. With it, the command-line version of this app can repeat the calculation exactly.

Keep it with every result that matters to you. In a year nobody remembers which assets, years and limits were used. The file never contains API keys. Your own data is not in it either; only its key is mentioned.

## Static charts (PNG)
id: charts_png
wiki: PNG
terms: -

The charts as pictures, for a document or a slide. They can be printed but not zoomed.

When you use a picture, write below it which period and which currency it shows. Without these, the reader cannot tell a forecast from a look back, and in this app every chart is a look back.

## Interactive page (HTML)
id: interactive_page
wiki: HTML
terms: -

The chart through time as one file that you can open in any browser, with the play button, the window slider and the explanations. It works without a connection.

It is a good way to keep the state of a run or to share it. The file contains only results and no prices of your own data.

## On the command line
id: command_line
wiki: Command-line interface
terms: command line | command-line

The same calculations without the web page: you type a command such as "efrontier frontier SPY AGG GLD" into a terminal, and the program prints the result and saves the files.

It is useful for repeating a calculation every month or for running many variations. It needs Python on your computer and one installation step, described on the project's page. The results are the same as here, because both use the same library.

## From Python
id: python
wiki: Python (programming language)
labels: Python
terms: Python

How to use the calculations inside your own programs in Python, a programming language that is popular for data analysis.

You get all results as objects and tables that you can work with. If you do not write programs, skip this part. Nothing on the web pages requires it.

## Through the REST API
id: rest_api
wiki: REST | API
labels: REST API
terms: REST API

A way for other programs to ask for calculations over the network: they send the settings to an address and receive the result as JSON.

You start this service yourself on your own computer or server. The public website does not offer it. It asks for no password unless you set one, so do not open it to the internet without.

## Public mode
id: public_mode
wiki: Session (computer networking)
labels: public mode: nothing you add is stored
terms: public mode

The app is running on a server that anybody can visit. What you add belongs to your session only: other visitors cannot see it, and it is gone when you close the page or after a longer break.

Export your assets and download your results before you leave. For confidential data, or if you want to keep a permanent list, run the app on your own computer, where it works in local mode.

## Local mode
id: local_mode
wiki: Web application
terms: local mode

The app is running on your own computer. Your assets, your imported data and the stored prices are kept in a folder there and are available the next time.

Nothing is sent anywhere except the requests for public prices and, if you use the search with a language model, your description of the asset. Keys for such services are read from your computer's settings and are never written to the app's folder.

## Not investment advice
id: not_advice
wiki: Financial adviser
labels: Not advice | for analysis and education, not investment advice
terms: investment advice | not investment advice

The app calculates what would have been, from data and assumptions that you choose. It does not know your income, your debts, your plans, your taxes or how well you sleep when prices fall, and a good adviser would ask about all of these first.

Use it to learn how risk and return are connected and to question what others tell you. For a decision about a large part of your savings, talk to an independent adviser who is paid by you and not by the products they sell.

## Source code
id: source_code
wiki: Open-source software | Source code
terms: source code | open source

The program behind this app is public. Anybody may read, use and change it, free of charge, under the MIT licence.

For you this means that every number can be checked. If you find an error or miss an explanation, you can report it on the project's page on GitHub. There is no warranty: the software comes as it is.

## Version
id: version
wiki: Software versioning
labels: efrontier v#
terms: -

The number of the release that is running. It goes up with every published change; the project's page lists what changed each time.

Write it down with any result you want to repeat later. The same settings can give slightly different numbers in a newer version when a method was corrected or a default was changed. The change log tells you which.

## Theme
id: theme
wiki: Dark mode
labels: Auto | Light | Dark
terms: -

Whether the page is dark on light or light on dark. "Auto" follows the setting of your device. The colours of the lines are chosen separately for each, so that they stay easy to tell apart.

It has no influence on the results. For printing, choose light, because a dark page uses a lot of ink and the thin lines get lost.

## When something goes wrong
id: troubleshooting
wiki: Troubleshooting
terms: -

A list of the messages that can appear while you add data, with the cause and the remedy.

Most problems have one of three causes: the wrong column was read, dates were understood the wrong way round, or percentages were taken for decimals. The preview shows all three at a glance. If a source does not answer at all, wait a minute and try again.

## Step by step in the web app
id: steps_web
wiki: User guide
labels: Add assets → Your own data
terms: -

The way from a file on your computer to an asset on the Frontier page, in nine steps. The first time takes about five minutes.

The step that people skip is the preview, and it is the one that finds the mistakes. The last step is easy to forget in the public app: export your assets if you want to have them again next time.

## How the frontier is computed
id: how_computed
wiki: Modern portfolio theory
labels: From prices to inputs
terms: -

The path from prices to a frontier: take the prices, convert them into one currency, turn them into returns, estimate the average return, the risk and the common movement, and find the best mix for each level of risk.

Every step contains a choice, such as weekly or monthly returns, and each choice changes the result a little. When a conclusion survives a different choice at every step, you can start to trust it.

## Measures in the tables
id: measures
wiki: Financial risk | Modern portfolio theory
terms: -

The definitions of all figures in the result tables, with the exact formulas: return, volatility, the ratios built from them, and the measures of bad cases.

Figures with the same name can be defined differently elsewhere. Some sites compute the Sharpe ratio from monthly returns, or the value at risk from past data and not from a formula. Compare numbers from two sources only when you know that they mean the same.

## Where the estimates mislead
id: estimates_mislead
wiki: Overfitting | Survivorship bias
labels: Expected returns are the weak point | In-sample results flatter | Normal tails are thin | The DSR deflates only for the tries it knows about | Robustness has a radius | Neighbouring windows overlap
terms: estimation error

An honest list of the weak points. The most important is the first: average past returns say little about future ones, and an optimiser trusts them completely.

The other points follow the same pattern. Everything here is measured on the past, the best portfolio was chosen because it fitted that past, and the formulas assume a calmer world than the real one. Treat the results as an upper limit for what you can expect, and prefer mixes that look good under many different settings.

## Timing of prices
id: timing
wiki: Time zone | Stock exchange
labels: Timing
terms: -

Exchanges close at different times: Tokyo long before London, and London before New York. A price from "the same day" can therefore be up to 15 hours older than another.

News that arrives in between moves one market today and the other tomorrow, so daily returns of distant markets look less connected than they are. An optimiser would see diversification that does not exist. Weekly returns make the problem nearly disappear, which is one reason why they are the default.
