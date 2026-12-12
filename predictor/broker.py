"""Order execution for the live loop.

* LocalPaperBroker: simulated account saved to a JSON file. No account needed.
* AlpacaPaperBroker: Alpaca's *paper* trading API (fake money, real market
  prices). Needs free API keys in ALPACA_API_KEY / ALPACA_SECRET_KEY.

Both are paper-only on purpose. This project is a portfolio piece, not
financial advice, and a backtest that beats buy-and-hold is no guarantee of
future profit.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .data import is_crypto

ALPACA_PAPER_URL = "https://paper-api.alpaca.markets"


class LocalPaperBroker:
    def __init__(self, path: str | Path, starting_cash: float = 10_000.0, cost_bps: float = 10.0):
        self.path = Path(path)
        self.cost = cost_bps / 10_000
        if self.path.exists():
            self.account = json.loads(self.path.read_text())
        else:
            self.account = {"cash": starting_cash, "qty": 0.0, "starting_cash": starting_cash, "log": []}

    def save(self) -> None:
        self.path.write_text(json.dumps(self.account, indent=2))

    def position_qty(self, symbol: str) -> float:
        return float(self.account["qty"])

    def equity(self, price: float) -> float:
        return self.account["cash"] + self.account["qty"] * price

    def buy_all(self, symbol: str, price: float) -> str:
        cash = self.account["cash"]
        if cash <= 0:
            return "no cash"
        qty = cash * (1 - self.cost) / price
        self.account.update(cash=0.0, qty=self.account["qty"] + qty)
        self._log("buy", symbol, qty, price)
        return f"bought {qty:.6f} {symbol} @ {price:.2f}"

    def sell_all(self, symbol: str, price: float) -> str:
        qty = self.account["qty"]
        if qty <= 0:
            return "no position"
        self.account.update(cash=self.account["cash"] + qty * price * (1 - self.cost), qty=0.0)
        self._log("sell", symbol, qty, price)
        return f"sold {qty:.6f} {symbol} @ {price:.2f}"

    def _log(self, side, symbol, qty, price):
        self.account["log"].append({
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "side": side, "symbol": symbol, "qty": qty, "price": price,
        })


class AlpacaPaperBroker:
    """Minimal client for Alpaca's paper-trading REST API (no SDK needed)."""

    def __init__(self, key: str | None = None, secret: str | None = None):
        import requests

        self.key = key or os.environ.get("ALPACA_API_KEY")
        self.secret = secret or os.environ.get("ALPACA_SECRET_KEY")
        if not self.key or not self.secret:
            raise RuntimeError("Set ALPACA_API_KEY and ALPACA_SECRET_KEY (paper keys) first.")
        self.session = requests.Session()
        self.session.headers.update({"APCA-API-KEY-ID": self.key, "APCA-API-SECRET-KEY": self.secret})

    @staticmethod
    def to_alpaca(symbol: str, for_orders: bool = True) -> str:
        """BTC-USD -> BTC/USD for orders, BTCUSD for position lookups; stocks unchanged."""
        if is_crypto(symbol):
            base, quote = symbol.upper().split("-")
            return f"{base}/{quote}" if for_orders else f"{base}{quote}"
        return symbol.upper()

    def _req(self, method: str, path: str, **kw):
        r = self.session.request(method, ALPACA_PAPER_URL + path, timeout=20, **kw)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json() if r.content else {}

    def position_qty(self, symbol: str) -> float:
        pos = self._req("GET", f"/v2/positions/{self.to_alpaca(symbol, for_orders=False)}")
        return float(pos["qty"]) if pos else 0.0

    def equity(self, price: float | None = None) -> float:
        return float(self._req("GET", "/v2/account")["equity"])

    def buy_all(self, symbol: str, price: float, fraction: float = 0.95) -> str:
        cash = float(self._req("GET", "/v2/account")["cash"])
        notional = round(cash * fraction, 2)
        if notional < 1:
            return "no cash"
        order = self._req("POST", "/v2/orders", json={
            "symbol": self.to_alpaca(symbol), "notional": str(notional), "side": "buy",
            "type": "market", "time_in_force": "gtc" if is_crypto(symbol) else "day",
        })
        return f"submitted buy ${notional:,.2f} of {symbol} (order {order.get('id', '?')})"

    def sell_all(self, symbol: str, price: float) -> str:
        res = self._req("DELETE", f"/v2/positions/{self.to_alpaca(symbol, for_orders=False)}")
        return "no position" if res is None else f"submitted close of {symbol} position"
