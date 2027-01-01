# NEPSE Stock Cards

An interactive page that teaches beginners how the Nepal share market works, with a card for every listed security on NEPSE. It updates itself on GitHub Actions and is served by GitHub Pages. There is no server and no paid service.

**This is for learning. It is not advice to buy or sell.**

## What it does

- Price, fundamentals and quarter by quarter profit for each company
- Four ways to read a chart: price action, ICT, breakout and wave theory
- Hourly, daily, weekly and monthly trend for each share
- A watchlist, price targets and IPO dates, with optional phone alerts
- A plain-words story for each share: today's candle, the trend from 30 minutes to a month, what lines up with the move and which levels to watch
- Who owns it: promoters, public, unlock dates and mutual fund holdings
- Which brokers' clients bought and sold, from one day to three years
- Reserves, debts, loans, and ten years of bonus, cash and right shares, with side by side comparison
- A full-screen chart with averages, EMA, RSI, MACD, Bollinger bands and volume, going back ten years
- A fair test of 24 chart rules on ten years of prices, after fees
- Search by typing or speaking, and a button that sends a share's numbers to Claude with your question
- A small neural network that retrains itself every morning and keeps score of its own forecasts

## How good is the forecast?

Tested on days it had not seen, the network was right 52.7% of the time. A version that never relearned scored 49.7%, and a simple "calm shares" rule scored 55.1%, which is better than the network. The edge is smaller than the cost of trading. The page shows these results too.

## How it updates

| When (Nepal time) | What runs |
|---|---|
| About 7:36 am, Tuesday to Saturday | Rebuilds all data, recalculates trends, retrains the network |
| About 11:19 am to 4:19 pm, hourly, Monday to Friday | Newest prices, then alerts |

GitHub can start scheduled runs late. Results are kept in a separate `data` branch that is replaced each time, so the repository stays small.

| File | Job |
|---|---|
| `site/index.html` | The whole page, in plain JavaScript |
| `scripts/refresh.py` | Prices, fundamentals, quarters |
| `scripts/trends.py` | Trends in four timeframes |
| `scripts/history.py` | Ten years of adjusted daily candles |
| `scripts/backtest.py` | The test of chart rules |
| `scripts/brokers.py` | Buying and selling by broker |
| `scripts/company.py` | Owners, balance sheets, dividends, rights, news, fund holdings |
| `scripts/forecast.py` | The neural network, written in NumPy |
| `scripts/live.py` | Hourly prices |
| `scripts/alerts.py` | Watchlist and IPO alerts |
| `scripts/update.py` | Runs the steps in order |

## Set it up

1. Put these files in a **public** repository, on a branch named `main`.
2. Open **Settings > Pages** and set **Source** to **GitHub Actions**.
3. Open **Actions > Update page > Run workflow**. Your page address appears when the run finishes.

### Phone alerts (optional)

1. Install the free **ntfy** app and subscribe to a long, random topic name. Anyone who knows the name can read the alerts, so keep it private.
2. In **Settings > Secrets and variables > Actions**, add two repository secrets:
   - `NTFY_TOPIC`: the topic name
   - `WATCHLIST`: for example `NABIL, NTC, CHCL>600, GVL<400`

The watchlist on the page is saved in each browser. It is separate from the `WATCHLIST` secret, which decides the phone alerts.

## Run it on a computer

```
pip install -r requirements.txt
python scripts/update.py full
mkdir public && cp -r site/* data/*.json data/h public/
python -m http.server -d public
```

Charts use [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts) (Apache 2.0).

## Data credits

Market data comes from these public projects:
[zeutonx/NEPSE-Data](https://github.com/zeutonx/NEPSE-Data),
[simple1314z/nepse-auto-data](https://github.com/simple1314z/nepse-auto-data),
[menaceXnadin/nepse-historical-market-data-csv](https://github.com/menaceXnadin/nepse-historical-market-data-csv),
[jagdishsah126/nepse-floorsheet-archive](https://github.com/jagdishsah126/nepse-floorsheet-archive),
[mekalimaicha/nepse-floorsheet](https://github.com/mekalimaicha/nepse-floorsheet),
[mekalimaicha/Nepse-Index-Scarper](https://github.com/mekalimaicha/Nepse-Index-Scarper),
[SamirWagle/Nepse-All-Scraper](https://github.com/SamirWagle/Nepse-All-Scraper),
[Sawan-Mukhiya/NEPSE-news](https://github.com/Sawan-Mukhiya/NEPSE-news),
[mazinod13/mutual-funds-datasets](https://github.com/mazinod13/mutual-funds-datasets) and
[Shubhamnpk/yonepse](https://github.com/Shubhamnpk/yonepse).
If one of them stops updating, that part of the page stops updating too. Check official figures at [nepalstock.com](https://www.nepalstock.com).
