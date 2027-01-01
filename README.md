# NEPSE Stock Cards

An interactive page that teaches beginners how the Nepal share market works, with a card for every listed security on NEPSE. It updates itself on GitHub Actions and is served by GitHub Pages. There is no server and no paid service.

**This is for learning. It is not advice to buy or sell.**

## What it does

- Price, fundamentals and quarter by quarter profit for each company
- Four ways to read a chart: price action, ICT, breakout and wave theory
- Hourly, daily, weekly and monthly trend for each share
- A watchlist, price targets and IPO dates, with optional phone alerts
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
mkdir public && cp site/* data/*.json public/
python -m http.server -d public
```

## Data credits

Market data comes from these public projects:
[zeutonx/NEPSE-Data](https://github.com/zeutonx/NEPSE-Data),
[simple1314z/nepse-auto-data](https://github.com/simple1314z/nepse-auto-data),
[menaceXnadin/nepse-historical-market-data-csv](https://github.com/menaceXnadin/nepse-historical-market-data-csv),
[jagdishsah126/nepse-floorsheet-archive](https://github.com/jagdishsah126/nepse-floorsheet-archive),
[mekalimaicha/nepse-floorsheet](https://github.com/mekalimaicha/nepse-floorsheet) and
[Shubhamnpk/yonepse](https://github.com/Shubhamnpk/yonepse).
If one of them stops updating, that part of the page stops updating too. Check official figures at [nepalstock.com](https://www.nepalstock.com).
