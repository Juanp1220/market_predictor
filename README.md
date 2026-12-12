# Market Predictor

A personal analytics platform for **stocks, crypto and sports**. It's a phone app (React Native / Expo) backed by a Python machine-learning server. It makes predictions, shows how reliable they've been in the past, and explains the reasoning behind each one.

> Educational project. Nothing here is financial or betting advice.

## What's in the app

| Tab | What it shows |
|---|---|
| **Predict** | Search any stock, ETF or crypto by name or ticker. Get today's BUY / HOLD / SELL signal, the model's probability of an up day, a price chart, recent news with sentiment, and a full backtest against buy-and-hold |
| **Watchlist** | Signals for all your tickers at once |
| **Portfolio** | Track what you actually own (tracking only, no trading): value, daily change, gain/loss vs. your cost, each position's weight, and the model's current view on each holding |
| **Sports** | Win probabilities, fair odds and power rankings for 20+ leagues, each with the model's tested accuracy |
| **Settings** | Server address and connection test |

**Alerts:** turn them on for any ticker. The server checks every 10 minutes and notifies you when a price moves more than your threshold, or when the model's signal changes (for example, HOLD → BUY).

### Sports covered

- **Football:** NFL, College Football
- **Basketball:** NBA, WNBA, Men's and Women's College Basketball
- **Baseball:** MLB
- **Hockey:** NHL
- **Soccer:** Premier League, La Liga, Serie A, Bundesliga, Ligue 1, MLS, Liga MX, Champions League (with draw probabilities)
- **Head-to-head:** ATP and WTA tennis, UFC
- **Leaderboards:** PGA, LPGA, Formula 1, NASCAR (standings only, no win probabilities)

## How the models work

### Stocks and crypto
- **Data:** daily prices from Yahoo Finance.
- **20+ features:** momentum over 1 to 63 days, distance from the 10/20/50/200-day moving averages, RSI, MACD, Bollinger %B, volatility regime, volume z-score, candle shape and drawdown.
- **Models:** gradient boosting (default), logistic regression and random forest (scikit-learn).
- **Walk-forward training:** the model retrains every 21 trading days using past data only, so it behaves as it would have in real time.
- **Signal:** BUY when the model leans up *and* the price is above its 200-day average; SELL when it leans down; otherwise HOLD. Every signal comes with a plain-English explanation.

### Backtesting (how reliable is the signal?)
Every ticker can be backtested over roughly 10 years: what would have happened if you had followed the signal, **after trading costs**, compared with simply buying and holding. The report includes CAGR, Sharpe, Sortino, max drawdown, win rate and time in the market. The strategy rules include stop-loss, take-profit and trailing-stop exits.

### Sports
- **Elo ratings** for every team or player, rebuilt from about 18 months of ESPN results. They account for home advantage, margin of victory (where it makes sense) and partial resets between seasons.
- **Soccer** gets a third outcome, the draw, calibrated to each league's real draw rate.
- **Honest evaluation:** games are replayed in date order and each one is predicted *before* its result is used. The app shows the model's accuracy and log loss on these predictions.
- **Odds tools:** fair odds from the model's probability, and the implied probability and expected value of any sportsbook line. It never places bets.

### News sentiment
Headlines are tagged positive, negative or neutral using a finance word list (for example "beats" and "upgrade" vs. "miss" and "lawsuit"). It handles simple negation ("did not miss"). It's fast and transparent, but it can't read sarcasm or context.

## Avoiding look-ahead bias

Most "profitable" backtests online are wrong because the model accidentally trains on the future. This project guards against that:

1. **Point-in-time features.** Each day's features use only prices up to that day's close. A test multiplies every price after day *T* by 3 and checks that no feature up to *T* changes.
2. **Walk-forward predictions.** A second test changes future prices and checks that earlier predictions stay identical.
3. **Realistic execution.** A decision at today's close only earns tomorrow's return, and every trade pays fees and slippage.
4. **A real benchmark.** Every result sits next to buy-and-hold over the same period.

## Honest limitations

- **Daily price direction is close to a coin flip.** Expect accuracy around 50 to 55%. The strategy's value usually comes from avoiding big drawdowns, not from beating buy-and-hold in a bull market.
- Yahoo data has no survivorship-bias protection, and tuning settings on the same period you report overfits.
- Sports Elo uses only results, not injuries, lineups or trades.
- ESPN's data feed is unofficial and can change without notice.

## Running it

You need **Python 3.11+**, **Node.js (LTS)**, and the **Expo Go** app on your phone. Your phone and computer must be on the same Wi-Fi.

**1. Start the server** (Windows shown; on Mac/Linux use `source .venv/bin/activate`):

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m server
```

Note the **"Phone app server address"** it prints, such as `http://192.168.1.25:8000`, and keep the window open.

**2. Start the app** in a second terminal:

```
cd PredictorApp
npm install
npx expo start
```

Scan the QR code with your phone (Camera on iPhone, Expo Go on Android). In **Settings**, enter the server address and tap **Save & test connection**.

### Command line

The prediction engine also runs without the app:

```
python -m predictor demo                       # offline run on synthetic prices
python -m predictor backtest SPY BTC-USD       # walk-forward backtest on real data
python -m predictor compare SPY QQQ BTC-USD    # every model on every ticker
python -m pytest                               # run the tests
```

## Project structure

```
PredictorApp/   React Native (Expo) phone app: App.js, src/screens/*, alerts, news, search
server/         Starlette API: market service, sports service, alerts, holdings
predictor/      price data, features, models, walk-forward backtest, news sentiment
sports/         ESPN data, league catalog, Elo model, NBA model, odds math
tests/          pytest tests: look-ahead bias, strategy rules, alerts, sentiment, sports models
```

## Tech

Python, pandas, NumPy, scikit-learn, Starlette, uvicorn, REST APIs, React Native, Expo, JavaScript, pytest

Sports data comes from ESPN. Price data comes from Yahoo Finance.
