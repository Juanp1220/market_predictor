"""Multi-asset paper-trading account (fake money), saved to a JSON file."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from predictor.strategy import PositionState, StrategyConfig, decide


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Portfolio:
    def __init__(self, path: str | Path, starting_cash: float = 10_000.0, cost_bps: float = 10.0):
        self.path = Path(path)
        self.cost = cost_bps / 10_000
        self.lock = threading.Lock()
        if self.path.exists():
            self.data = json.loads(self.path.read_text())
        else:
            self.data = self._fresh(starting_cash)
            self._save()

    @staticmethod
    def _fresh(cash: float) -> dict:
        return {"starting_cash": cash, "cash": cash, "positions": {}, "history": [], "created": _now()}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2))

    def reset(self, cash: float = 10_000.0) -> None:
        with self.lock:
            self.data = self._fresh(cash)
            self._save()

    def _record(self, side: str, symbol: str, qty: float, price: float, reason: str) -> dict:
        trade = {"time": _now(), "side": side, "symbol": symbol, "qty": qty, "price": price,
                 "value": qty * price, "reason": reason}
        self.data["history"].insert(0, trade)
        del self.data["history"][200:]
        return trade

    def buy(self, symbol: str, dollars: float, price: float, reason: str = "manual") -> dict:
        with self.lock:
            dollars = min(float(dollars), self.data["cash"])
            if dollars < 1:
                raise ValueError("Not enough cash")
            if price <= 0:
                raise ValueError("Invalid price")
            qty = dollars * (1 - self.cost) / price
            pos = self.data["positions"].get(symbol, {"qty": 0.0, "entry_price": price, "peak_price": price})
            total = pos["qty"] + qty
            pos["entry_price"] = (pos["qty"] * pos["entry_price"] + qty * price) / total
            pos["peak_price"] = max(pos.get("peak_price", price), price)
            pos["qty"] = total
            self.data["positions"][symbol] = pos
            self.data["cash"] -= dollars
            trade = self._record("buy", symbol, qty, price, reason)
            self._save()
            return trade

    def sell(self, symbol: str, price: float, reason: str = "manual") -> dict:
        with self.lock:
            pos = self.data["positions"].pop(symbol, None)
            if not pos:
                raise ValueError(f"No position in {symbol}")
            self.data["cash"] += pos["qty"] * price * (1 - self.cost)
            trade = self._record("sell", symbol, pos["qty"], price, reason)
            trade["profit"] = pos["qty"] * (price * (1 - self.cost) - pos["entry_price"])
            self._save()
            return trade

    def summary(self, prices: dict[str, float]) -> dict:
        positions, invested = [], 0.0
        for sym, p in self.data["positions"].items():
            price = prices.get(sym, p["entry_price"])
            value = p["qty"] * price
            invested += value
            positions.append({
                "symbol": sym, "qty": p["qty"], "entry_price": p["entry_price"], "price": price,
                "value": value, "pnl": value - p["qty"] * p["entry_price"],
                "pnl_pct": price / p["entry_price"] - 1,
            })
        equity = self.data["cash"] + invested
        return {
            "cash": self.data["cash"], "invested": invested, "equity": equity,
            "starting_cash": self.data["starting_cash"],
            "total_return": equity / self.data["starting_cash"] - 1,
            "positions": sorted(positions, key=lambda r: -r["value"]),
            "history": self.data["history"][:50],
        }

    def auto_step(self, signals: dict[str, dict], cfg: StrategyConfig) -> list[dict]:
        """Run the strategy once for every symbol in `signals` (from the watchlist).

        Exits are checked first so their cash can fund new entries. New entries
        get an equal share of the account: equity / number of symbols.
        """
        actions = []
        cooldowns = self.data.setdefault("cooldowns", {})
        prices = {s: sig["price"] for s, sig in signals.items()}
        equity = self.summary(prices)["equity"]
        slot = equity / max(len(signals), 1)

        def state_for(sym: str) -> PositionState:
            p = self.data["positions"].get(sym)
            if p:
                return PositionState(True, p["entry_price"], p.get("peak_price", p["entry_price"]), 0)
            return PositionState(cooldown_left=cooldowns.get(sym, 0))

        ordered = sorted(signals, key=lambda s: s not in self.data["positions"])  # holdings first
        for sym in ordered:
            sig = signals[sym]
            d = decide(state_for(sym), sig["prob_up"], sig["price"], cfg, sig["above_trend"])
            entry = {"symbol": sym, "action": d.action, "reason": d.reason, "prob_up": sig["prob_up"]}
            try:
                if d.action == "sell":
                    self.sell(sym, sig["price"], reason=d.reason)
                elif d.action == "buy":
                    self.buy(sym, min(slot, self.data["cash"]), sig["price"], reason=d.reason)
                elif sym in self.data["positions"]:
                    with self.lock:
                        self.data["positions"][sym]["peak_price"] = d.state.peak_price
                        self._save()
            except ValueError as exc:
                entry.update(action="hold", reason=str(exc))
            cooldowns[sym] = d.state.cooldown_left
            actions.append(entry)
        with self.lock:
            self._save()
        return actions
