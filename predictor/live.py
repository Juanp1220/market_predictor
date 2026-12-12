"""One step of live (paper) trading: fetch data, retrain, predict, act.

Run it once a day after the close, e.g. with cron or Windows Task Scheduler.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .features import make_dataset
from .model import fit_latest
from .strategy import PositionState, StrategyConfig, decide


def latest_signal(prices: pd.DataFrame, model_name: str = "gbm", max_train: int | None = None) -> dict:
    """Train on all history and return today's probability of an up day."""
    X, y = make_dataset(prices)
    model = fit_latest(X, y, model_name, max_train)
    prob = float(model.predict_proba(X.iloc[[-1]].to_numpy())[0, 1])
    close = float(prices["Close"].iloc[-1])
    sma200 = prices["Close"].rolling(200).mean().iloc[-1]
    return {
        "date": str(X.index[-1].date()),
        "price": close,
        "prob_up": prob,
        "above_trend": bool(np.isnan(sma200) or close > sma200),
    }


def run_live_step(
    symbol: str,
    prices: pd.DataFrame,
    broker,
    cfg: StrategyConfig,
    state_path: str | Path,
    model_name: str = "gbm",
    max_train: int | None = None,
) -> dict:
    state_path = Path(state_path)
    saved = json.loads(state_path.read_text()) if state_path.exists() else {}
    state = PositionState.from_dict(saved.get(symbol, {}))

    sig = latest_signal(prices, model_name, max_train)

    # Keep local state in sync with what the broker actually holds.
    held = broker.position_qty(symbol) > 0
    if held and not state.in_position:
        state = PositionState(True, sig["price"], sig["price"], 0)
    elif not held and state.in_position:
        state = PositionState()

    d = decide(state, sig["prob_up"], sig["price"], cfg, sig["above_trend"])
    if d.action == "buy":
        result = broker.buy_all(symbol, sig["price"])
    elif d.action == "sell":
        result = broker.sell_all(symbol, sig["price"])
    else:
        result = "no order"

    saved[symbol] = d.state.to_dict()
    state_path.write_text(json.dumps(saved, indent=2))
    if hasattr(broker, "save"):
        broker.save()

    return {**sig, "symbol": symbol, "action": d.action, "reason": d.reason, "result": result,
            "equity": broker.equity(sig["price"])}
