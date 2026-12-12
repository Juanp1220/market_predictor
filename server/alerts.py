"""Price and signal alerts.

You turn on alerts per ticker. The server checks those tickers every few
minutes (while it's running) and records an alert when:
  - the price has moved at least `move_pct` today, or
  - the model's signal changes (for example HOLD -> BUY).
The phone app picks up new alerts and shows them as notifications.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

DEFAULT_MOVE_PCT = 3.0
MAX_EVENTS = 100


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AlertStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.lock = threading.Lock()
        if self.path.exists():
            self.data = json.loads(self.path.read_text())
        else:
            self.data = {"rules": {}, "state": {}, "events": [], "next_id": 1}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2))

    # ---- rules
    def rules(self) -> dict:
        return dict(self.data["rules"])

    def set_rule(self, symbol: str, move_pct: float = DEFAULT_MOVE_PCT, signal: bool = True) -> dict:
        if not 0.5 <= move_pct <= 50:
            raise ValueError("Move size must be between 0.5% and 50%")
        with self.lock:
            self.data["rules"][symbol] = {"move_pct": float(move_pct), "signal": bool(signal)}
            self._save()
            return self.data["rules"][symbol]

    def remove_rule(self, symbol: str) -> None:
        with self.lock:
            self.data["rules"].pop(symbol, None)
            self.data["state"].pop(symbol, None)
            self._save()

    # ---- events
    def events(self, since: int = 0) -> list[dict]:
        return [e for e in self.data["events"] if e["id"] > since]

    def latest_id(self) -> int:
        return self.data["next_id"] - 1

    def clear_events(self) -> None:
        with self.lock:
            self.data["events"] = []
            self._save()

    def _add(self, symbol: str, kind: str, title: str, body: str) -> dict:
        e = {"id": self.data["next_id"], "symbol": symbol, "kind": kind, "title": title, "body": body,
             "time": _now()}
        self.data["next_id"] += 1
        self.data["events"] = (self.data["events"] + [e])[-MAX_EVENTS:]
        return e

    # ---- checking
    def check(self, get_signal: Callable[[str], dict], only: str | None = None) -> list[dict]:
        """Look at every ticker with alerts on (or just `only`); record and return any new alerts."""
        new = []
        for sym, rule in self.rules().items():
            if only and sym != only:
                continue
            try:
                sig = get_signal(sym)
            except Exception:
                continue  # data hiccup: try again next round
            with self.lock:
                st = self.data["state"].setdefault(sym, {})
                chg = float(sig["change_1d"])
                day = str(sig.get("date"))
                if abs(chg) * 100 >= rule["move_pct"] and st.get("moved_on") != day:
                    st["moved_on"] = day
                    word = "up" if chg > 0 else "down"
                    new.append(self._add(sym, "move", f"{sym} is {word} {abs(chg) * 100:.1f}% today",
                                         f"Now ${sig['price']:,.2f}. Your alert is set at {rule['move_pct']:g}%."))
                rec = sig.get("recommendation")
                prev = st.get("last_rec")
                if rule.get("signal") and prev and rec and rec != prev:
                    new.append(self._add(sym, "signal", f"{sym} signal changed: {prev} → {rec}",
                                         sig.get("explanation", "")))
                if rec:
                    st["last_rec"] = rec
                self._save()
        return new


class AlertChecker:
    """Runs AlertStore.check every `interval` seconds in a background thread."""

    def __init__(self, store: AlertStore, get_signal: Callable[[str], dict], interval: float = 600):
        self.store, self.get_signal, self.interval = store, get_signal, interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True, name="alert-checker")
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:  # pragma: no cover - timing
        while not self._stop.is_set():
            if self.store.rules():
                try:
                    self.store.check(self.get_signal)
                except Exception:
                    pass
            if self._stop.wait(self.interval):
                break
