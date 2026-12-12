"""What you actually own, saved to a JSON file. Tracking only: no trading."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path


class Holdings:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.data: dict[str, dict] = json.loads(self.path.read_text()) if self.path.exists() else {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2))

    def all(self) -> dict[str, dict]:
        return dict(self.data)

    def set(self, symbol: str, shares: float, avg_cost: float | None = None) -> dict:
        """Add a holding, or replace the shares and cost of one you already have."""
        if not shares or shares <= 0:
            raise ValueError("Shares must be more than 0")
        if avg_cost is not None and avg_cost < 0:
            raise ValueError("Average cost can't be negative")
        with self.lock:
            prev = self.data.get(symbol, {})
            self.data[symbol] = {
                "shares": float(shares),
                "avg_cost": None if avg_cost is None else float(avg_cost),
                "added": prev.get("added") or datetime.now(timezone.utc).date().isoformat(),
            }
            self._save()
            return self.data[symbol]

    def remove(self, symbol: str) -> None:
        with self.lock:
            self.data.pop(symbol, None)
            self._save()
