"""Business logic behind the API. Data loaders are injectable so tests can run
offline on synthetic data."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from predictor import data as pdata
from predictor.backtest import run_backtest
from predictor.features import make_dataset
from predictor.live import latest_signal
from predictor.model import classification_report, walk_forward_predict
from predictor.strategy import StrategyConfig
from sports.nba_model import NBAPredictor
from sports.odds import evaluate_line, prob_to_american

from .alerts import AlertStore
from .holdings import Holdings
from .portfolio import Portfolio

DEFAULT_WATCHLIST = ["SPY", "AAPL", "NVDA", "BTC-USD", "ETH-USD"]


class TTLCache:
    def __init__(self, ttl: float):
        self.ttl, self.store, self.lock = ttl, {}, threading.Lock()

    def get_or_set(self, key, fn: Callable):
        with self.lock:
            hit = self.store.get(key)
            if hit and time.time() - hit[0] < self.ttl:
                return hit[1]
        value = fn()
        with self.lock:
            self.store[key] = (time.time(), value)
        return value


def _clean_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    if not s or len(s) > 15 or not all(c.isalnum() or c in "-.^=" for c in s):
        raise ValueError(f"Invalid ticker: {symbol!r}")
    return s


def _downsample(series: pd.Series, n: int = 150) -> list[dict]:
    idx = np.unique(np.linspace(0, len(series) - 1, min(n, len(series))).astype(int))
    s = series.iloc[idx]
    return [{"date": str(d.date()), "value": round(float(v), 4)} for d, v in s.items()]


class MarketService:
    def __init__(self, data_dir: str | Path,
                 price_loader: Callable[[str], pd.DataFrame] | None = None,
                 cfg: StrategyConfig | None = None, model: str = "gbm",
                 searcher: Callable[[str], list[dict]] | None = None,
                 news_fetcher: Callable[[str], list[dict]] | None = None):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.price_loader = price_loader or (lambda s: pdata.load_yahoo(s, start="2015-01-01"))
        self.cfg = cfg or StrategyConfig()
        self.model = model
        self.price_cache = TTLCache(15 * 60)
        self.signal_cache = TTLCache(15 * 60)
        self.backtest_cache = TTLCache(6 * 3600)
        self.portfolio = Portfolio(self.data_dir / "portfolio.json")
        self.watchlist_path = self.data_dir / "watchlist.json"
        self.holdings = Holdings(self.data_dir / "holdings.json")
        self.alerts = AlertStore(self.data_dir / "alerts.json")
        self.news_fetcher = news_fetcher
        self.news_cache = TTLCache(30 * 60)
        self.searcher = searcher or pdata.search_symbols
        self.search_cache = TTLCache(24 * 3600)

    # ---- search -------------------------------------------------------------
    def search(self, query: str) -> list[dict]:
        """Company name or ticker -> matching tickers."""
        q = " ".join(query.split())[:60]
        if len(q) < 1:
            return []
        return self.search_cache.get_or_set(q.lower(), lambda: self.searcher(q))

    # ---- prices and signals -------------------------------------------------
    def prices(self, symbol: str) -> pd.DataFrame:
        symbol = _clean_symbol(symbol)
        return self.price_cache.get_or_set(symbol, lambda: self.price_loader(symbol))

    def signal(self, symbol: str, model: str | None = None) -> dict:
        symbol, model = _clean_symbol(symbol), model or self.model

        def compute():
            px = self.prices(symbol)
            sig = latest_signal(px, model)
            close = px["Close"]
            p, cfg = sig["prob_up"], self.cfg
            if p >= cfg.entry_threshold and sig["above_trend"]:
                rec, why = "BUY", "Model leans up and price is above its 200-day average."
            elif p >= cfg.entry_threshold:
                rec, why = "HOLD", "Model leans up, but price is below its 200-day average (downtrend)."
            elif p < cfg.exit_threshold:
                rec, why = "SELL", "Model leans down. The strategy would be out of the market."
            else:
                rec, why = "HOLD", "No strong signal either way."
            return {
                **sig, "symbol": symbol, "model": model, "recommendation": rec, "explanation": why,
                "change_1d": float(close.iloc[-1] / close.iloc[-2] - 1),
                "change_1m": float(close.iloc[-1] / close.iloc[-22] - 1) if len(close) > 22 else None,
                "history": _downsample(close.iloc[-126:], 60),
                "crypto": pdata.is_crypto(symbol),
            }

        return self.signal_cache.get_or_set((symbol, model), compute)

    def backtest(self, symbol: str, model: str | None = None) -> dict:
        symbol, model = _clean_symbol(symbol), model or self.model

        def compute():
            px = self.prices(symbol)
            X, y = make_dataset(px)
            probs = walk_forward_predict(X, y, model)
            res = run_backtest(px, probs, self.cfg, pdata.periods_per_year(symbol))
            trades = res.trades.tail(20).iloc[::-1]
            return {
                "symbol": symbol, "model": model,
                "start": str(res.equity.index[0].date()), "end": str(res.equity.index[-1].date()),
                "strategy": res.metrics, "buy_and_hold": res.benchmark_metrics,
                "classification": classification_report(probs, y),
                "equity": _downsample(res.equity), "benchmark": _downsample(res.benchmark),
                "recent_trades": [
                    {"entry_date": str(t.entry_date.date()), "exit_date": str(t.exit_date.date()),
                     "return": float(t["return"]), "exit_reason": t.exit_reason}
                    for _, t in trades.iterrows()
                ] if len(trades) else [],
            }

        return self.backtest_cache.get_or_set((symbol, model), compute)

    # ---- watchlist ----------------------------------------------------------
    def watchlist(self) -> list[str]:
        if self.watchlist_path.exists():
            return json.loads(self.watchlist_path.read_text())
        return list(DEFAULT_WATCHLIST)

    def _save_watchlist(self, items: list[str]) -> list[str]:
        self.watchlist_path.write_text(json.dumps(items))
        return items

    def add_to_watchlist(self, symbol: str) -> list[str]:
        symbol = _clean_symbol(symbol)
        self.prices(symbol)  # fails early on unknown tickers
        items = self.watchlist()
        if symbol not in items:
            items.append(symbol)
        return self._save_watchlist(items)

    def remove_from_watchlist(self, symbol: str) -> list[str]:
        symbol = _clean_symbol(symbol)
        return self._save_watchlist([s for s in self.watchlist() if s != symbol])

    def watchlist_signals(self) -> list[dict]:
        out = []
        for s in self.watchlist():
            try:
                sig = self.signal(s)
                out.append({k: sig[k] for k in ("symbol", "price", "prob_up", "recommendation",
                                                 "change_1d", "date")})
            except Exception as exc:  # one bad ticker shouldn't break the list
                out.append({"symbol": s, "error": str(exc)})
        return out

    # ---- news ---------------------------------------------------------------
    def news(self, symbol: str) -> dict:
        from predictor import news as pnews

        symbol = _clean_symbol(symbol)
        fetch = self.news_fetcher or pnews.fetch_news
        items = self.news_cache.get_or_set(symbol, lambda: fetch(symbol))
        return {"symbol": symbol, "items": items, **pnews.summarize(items)}

    # ---- alerts -------------------------------------------------------------
    def alerts_view(self, since: int = 0) -> dict:
        return {"rules": self.alerts.rules(), "events": self.alerts.events(since),
                "latest_id": self.alerts.latest_id()}

    def set_alert(self, symbol: str, move_pct=None, signal=True) -> dict:
        symbol = _clean_symbol(symbol)
        try:
            move = 3.0 if move_pct in (None, "") else float(move_pct)
        except (TypeError, ValueError):
            raise ValueError("Move size must be a number") from None
        self.alerts.set_rule(symbol, move, bool(signal))
        # Remember today's state now, so the first background check doesn't fire right away.
        self.alerts.check(self.signal, only=symbol)
        return self.alerts_view(self.alerts.latest_id())

    def remove_alert(self, symbol: str) -> dict:
        self.alerts.remove_rule(_clean_symbol(symbol))
        return self.alerts_view(self.alerts.latest_id())

    def check_alerts(self) -> dict:
        return {"new": self.alerts.check(self.signal), "latest_id": self.alerts.latest_id()}

    # ---- holdings (what you really own; tracking only) ----------------------
    def set_holding(self, symbol: str, shares, avg_cost=None) -> dict:
        symbol = _clean_symbol(symbol)
        try:
            shares = float(shares)
            avg_cost = None if avg_cost in (None, "") else float(avg_cost)
        except (TypeError, ValueError):
            raise ValueError("Shares and cost must be numbers") from None
        self.prices(symbol)  # fails early on unknown tickers
        self.holdings.set(symbol, shares, avg_cost)
        return self.holdings_summary()

    def remove_holding(self, symbol: str) -> dict:
        self.holdings.remove(_clean_symbol(symbol))
        return self.holdings_summary()

    def holdings_summary(self) -> dict:
        from concurrent.futures import ThreadPoolExecutor

        held = self.holdings.all()

        def row(item):
            sym, h = item
            base = {"symbol": sym, "shares": h["shares"], "avg_cost": h.get("avg_cost")}
            try:
                sig = self.signal(sym)
            except Exception as exc:  # one bad ticker shouldn't break the list
                return {**base, "error": str(exc)}
            price, chg = sig["price"], sig["change_1d"]
            value = price * h["shares"]
            out = {**base, "price": price, "value": value, "change_1d": chg,
                   "day_change": value - value / (1 + chg), "recommendation": sig["recommendation"],
                   "prob_up": sig["prob_up"], "date": sig["date"]}
            if h.get("avg_cost"):
                cost = h["avg_cost"] * h["shares"]
                out.update(cost=cost, gain=value - cost, gain_pct=value / cost - 1)
            return out

        with ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(row, sorted(held.items())))
        ok = [r for r in rows if "value" in r]
        total = sum(r["value"] for r in ok)
        day = sum(r["day_change"] for r in ok)
        with_cost = [r for r in ok if "cost" in r]
        cost = sum(r["cost"] for r in with_cost)
        for r in ok:
            r["weight"] = r["value"] / total if total else 0.0
        rows.sort(key=lambda r: -r.get("value", -1))
        return {
            "holdings": rows,
            "total_value": total,
            "day_change": day,
            "day_change_pct": day / (total - day) if total - day else 0.0,
            "total_cost": cost if with_cost else None,
            "total_gain": sum(r["gain"] for r in with_cost) if with_cost else None,
            "total_gain_pct": sum(r["value"] for r in with_cost) / cost - 1 if cost else None,
        }

    # ---- paper trading ------------------------------------------------------
    def portfolio_summary(self) -> dict:
        prices = {}
        for sym in self.portfolio.data["positions"]:
            try:
                prices[sym] = float(self.prices(sym)["Close"].iloc[-1])
            except Exception:
                pass
        return self.portfolio.summary(prices)

    def paper_buy(self, symbol: str, amount: float) -> dict:
        symbol = _clean_symbol(symbol)
        price = float(self.prices(symbol)["Close"].iloc[-1])
        return self.portfolio.buy(symbol, amount, price)

    def paper_sell(self, symbol: str) -> dict:
        symbol = _clean_symbol(symbol)
        price = float(self.prices(symbol)["Close"].iloc[-1])
        return self.portfolio.sell(symbol, price)

    def paper_auto(self) -> dict:
        symbols = set(self.watchlist()) | set(self.portfolio.data["positions"])
        signals = {}
        for s in symbols:
            try:
                signals[s] = self.signal(s)
            except Exception:
                pass
        actions = self.portfolio.auto_step(signals, self.cfg)
        return {"actions": actions, "portfolio": self.portfolio_summary()}


class NBAService:
    def __init__(self, data_dir: str | Path, games_loader: Callable[[], pd.DataFrame] | None = None,
                 schedule_loader: Callable[[], list[dict]] | None = None, seasons: int = 5):
        from sports import nba_data

        self.data_dir = Path(data_dir)
        self.games_loader = games_loader or (lambda: nba_data.load_games(
            nba_data.recent_seasons(seasons), self.data_dir / "nba"))
        self.schedule_loader = schedule_loader or nba_data.todays_games
        self.model_cache = TTLCache(6 * 3600)
        self.schedule_cache = TTLCache(5 * 60)

    def predictor(self) -> NBAPredictor:
        def train():
            nba = NBAPredictor()
            nba.fit(self.games_loader())
            return nba
        return self.model_cache.get_or_set("model", train)

    def _enrich(self, pred: dict) -> dict:
        return {**pred, "home_fair_odds": prob_to_american(pred["home_win_prob"]),
                "away_fair_odds": prob_to_american(pred["away_win_prob"])}

    def today(self) -> dict:
        nba = self.predictor()
        games = self.schedule_cache.get_or_set("today", self.schedule_loader)
        out = []
        for g in games:
            try:
                out.append({**g, **self._enrich(nba.predict(g["home"], g["away"]))})
            except Exception as exc:
                out.append({**g, "error": str(exc)})
        return {"games": out, "trained_through": nba.trained_through}

    def matchup(self, home: str, away: str) -> dict:
        nba = self.predictor()
        teams = {r["team"] for r in nba.ratings()}
        for t in (home, away):
            if t.upper() not in teams:
                raise ValueError(f"Unknown team {t!r}. Use 3-letter codes like LAL, BOS, GSW.")
        return self._enrich(nba.predict(home.upper(), away.upper()))

    def line(self, prob: float, odds: float) -> dict:
        if not 0 < prob < 1:
            raise ValueError("prob must be between 0 and 1")
        return evaluate_line(prob, odds)

    def info(self) -> dict:
        nba = self.predictor()
        return {"evaluation": nba.evaluation, "trained_through": nba.trained_through,
                "ratings": nba.ratings()}
