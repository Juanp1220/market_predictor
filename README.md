# Market Predictor

A phone app for stocks, crypto and NBA games, backed by a Python machine-learning server.

| Tab | What it does |
|---|---|
| **Predict** | Type a ticker and get today's BUY / SELL / HOLD signal, the model's probability of an up day, a price chart, and a full backtest against buy-and-hold |
| **Watchlist** | Signals for all your tickers at once |
| **Paper** | A fake-money account: manual buys and sells, and an **auto-trader** that runs the strategy across your watchlist |
| **NBA** | Today's games with win probabilities, fair odds, a sportsbook-line value checker, power rankings, and the model's tested accuracy |

**To run it on your phone, see [PHONE_APP_SETUP.md](PHONE_APP_SETUP.md).**

The rest of this README covers the trading engine underneath. It also works from the command line.

---

A machine-learning trading system for stocks and crypto. It predicts whether tomorrow's close will be higher than today's. It then decides each day whether to **stay in the market or pull out to cash**, combining the model's confidence with stop-loss, take-profit and trailing-stop rules.

All results come from a **walk-forward backtest**: the model only ever sees data that would have existed at the moment it made each prediction. Every result is reported **after trading costs** and next to plain **buy-and-hold**.

![Demo backtest on synthetic data](docs/demo_backtest.png)
*Demo chart on synthetic prices (`python -m predictor demo`). Run it on real tickers to get real results.*

---

## Features

- **Data:** daily OHLCV from Yahoo Finance for any stock, ETF or crypto pair (`AAPL`, `SPY`, `BTC-USD`, `ETH-USD`), or from a CSV.
- **20+ engineered features:** momentum over 1 to 63 days, distance from the 10/20/50/200-day moving averages, RSI, MACD histogram, Bollinger %B, volatility regime, volume z-score, candle shape and drawdown.
- **Three models:** logistic regression, gradient boosting and random forest (scikit-learn).
- **Walk-forward training:** the model retrains every 21 bars on past data only, so it imitates trading in real time.
- **Exit logic** (the strategy is long or cash):
  - **Model exit:** sell when P(up) drops below the exit threshold.
  - **Stop-loss:** sell after a fixed % drop from the entry price.
  - **Take-profit:** sell after a fixed % gain.
  - **Trailing stop:** sell after a % drop from the highest close since entry.
  - **Cooldown** after a stop-out, plus an optional 200-day trend filter on entries.
- **Backtester:** fees and slippage, CAGR, Sharpe, Sortino, max drawdown, Calmar, win rate, time in market, a trade log CSV and an equity/drawdown chart.
- **Paper trading:** a local simulated account, or the [Alpaca](https://alpaca.markets) paper API (fake money, real prices).
- **Tests:** 26 pytest tests. These include **look-ahead-bias tests**, which change future prices and check that past predictions stay the same.

## Quick start

```bash
git clone <your-repo-url> market-predictor
cd market-predictor
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m predictor demo                       # offline sanity check
python -m predictor backtest SPY BTC-USD       # real data
python -m pytest                               # run the tests
```

Charts and trade logs go to `results/`.

## Commands

| Command | What it does |
|---|---|
| `backtest AAPL BTC-USD` | Walk-forward backtest, printed report, chart and trade CSV for each ticker |
| `compare SPY QQQ BTC-USD ETH-USD` | Runs every model on every ticker and saves `results/comparison.csv` |
| `live BTC-USD` | One paper-trading step: retrain, predict today, buy/sell/hold in a local paper account |
| `live AAPL --alpaca` | The same, but sends orders to your Alpaca **paper** account |
| `demo` | Offline run on synthetic prices |

Useful options: `--model {logreg,gbm,rf}`, `--entry 0.55`, `--exit 0.48`, `--stop-loss 0.05`, `--take-profit 0.15`, `--trailing-stop 0.08`, `--fee-bps 5`, `--slippage-bps 5`, `--start 2015-01-01`, `--no-trend-filter`. Pass `0` to turn off a stop. Run `python -m predictor backtest --help` for the full list.

### Example output

```
=== BTC-USD | gbm | out-of-sample 2018-... to 2026-... ===
Direction accuracy ..% (always-up baseline ..%), AUC ...
                    Strategy  Buy & hold
Total return            ...         ...
CAGR                    ...         ...
Max drawdown            ...         ...
Sharpe                  ...         ...
Trades .., win rate ..%, time in market ..%, costs 10 bps/side
Exit reasons: model_exit .., trailing_stop .., stop_loss ..
```

## Paper trading every day

The `live` command does a single step, so schedule it to run once a day after the market close.

- **Local paper account:** state is saved in `state/`, starting with $10,000 (`--cash` to change).
- **Alpaca paper account:** sign up for free, create *paper* API keys, then:

  ```bash
  export ALPACA_API_KEY=...        # Windows PowerShell: $env:ALPACA_API_KEY="..."
  export ALPACA_SECRET_KEY=...
  python -m predictor live AAPL --alpaca
  ```

- **Scheduling.** Example cron line for weekdays at 4:15 PM ET:

  ```
  15 16 * * 1-5  cd /path/to/market-predictor && .venv/bin/python -m predictor live SPY >> state/log.txt 2>&1
  ```

  Crypto trades every day, so use `* * *` for the day field. On Windows, use Task Scheduler.

The broker code points only at Alpaca's paper endpoint on purpose.

## How it avoids fooling itself

Most "profitable" backtests online are wrong because of **look-ahead bias**: the model is trained on data from after the point where it is predicting. This project guards against that in four ways:

1. **Point-in-time features.** Every feature on day *t* uses only prices up to the close of day *t*. A test multiplies all prices after day *T* by 3 and checks that no feature up to *T* changes.
2. **Walk-forward predictions.** To predict day *t*, the model is trained only on rows whose outcome was already known. A second test changes the future and checks that earlier predictions are identical.
3. **Realistic execution.** A decision at the close of day *t* only earns the return from *t* to *t+1*. Every buy and sell pays fees plus slippage.
4. **A real benchmark.** Every result sits next to buy-and-hold over the same period. The `compare` command shows whether the model beats the "always up" baseline.

## Honest limitations

- **Daily price direction is close to a coin flip.** Expect accuracy in the 50 to 55% range. The value of the strategy usually comes from **cutting drawdowns** (sitting in cash during crashes), not from beating buy-and-hold's total return in a bull market.
- Stops are checked on daily closes, so real intraday stops would fill at different prices.
- Yahoo data has no survivorship-bias protection, and tuning thresholds on the same data you report on overfits. To avoid this, choose settings on an earlier period (`--end`) and report a later one (`--start`).
- **This is an educational project, not financial advice.** Don't connect it to real money.

## NBA model

- **Data:** five seasons of games from stats.nba.com (via `nba_api`), cached locally.
- **Features:** computed before each tip-off from information available at that time: Elo rating difference (with home-court advantage and a margin-of-victory adjustment), rest days, back-to-backs, and the last 10 games' point margin and win rate.
- **Model:** logistic regression, tested on a full season it never trained on, against two baselines: Elo alone, and "always pick the home team."
- **Odds tools:** fair American odds from the model's probability, and the implied probability and expected value of a sportsbook line. It doesn't place bets.

## Project structure

```
mobile/         React Native (Expo) phone app: App.js + src/screens/*
server/         Starlette API server the app talks to (python -m server)
sports/         NBA data loader, Elo + form model, odds math
predictor/
  data.py       Yahoo / CSV / synthetic price loading
  features.py   technical indicators and the next-day target
  model.py      classifiers, walk-forward prediction, accuracy and AUC
  strategy.py   entry/exit rules (model, stop-loss, take-profit, trailing stop)
  backtest.py   simulation, metrics, charts
  broker.py     local paper broker and Alpaca paper REST client
  live.py       one live trading step
  cli.py        command-line interface
tests/          26 pytest tests: look-ahead bias, strategy rules, NBA model, and the HTTP API end to end
```

## Resume bullets (edit to match your real results)

- Built a full-stack mobile app (React Native/Expo + Python REST API) that serves machine-learning trading signals for stocks and crypto, backtests, a paper-trading account with an automated strategy, and NBA game win probabilities.
- Designed a walk-forward backtesting engine with transaction-cost modeling and risk metrics (Sharpe, max drawdown), and verified it is free of look-ahead bias with automated pytest tests.
- Built an NBA prediction model (Elo ratings + rest and recent-form features, logistic regression) and evaluated it on a held-out season against baselines (*X%* accuracy vs *Y%* for always picking the home team).

**Tech:** Python, pandas, scikit-learn, Starlette/uvicorn, REST APIs, React Native, Expo, JavaScript, pytest
