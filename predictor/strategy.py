"""Entry/exit rules that turn model probabilities into positions.

The strategy is long-or-cash: it is either fully invested or fully out of the
market. "Pulling out" happens on whichever comes first:

* the model's confidence drops below `exit_threshold`
* stop-loss:   price falls `stop_loss` below the entry price
* take-profit: price rises `take_profit` above the entry price
* trailing stop: price falls `trailing_stop` below the highest close since entry

After a stop-loss the strategy waits `cooldown` bars before re-entering, so it
doesn't buy straight back into a falling market.

Decisions are made on daily closes. Real stop orders would trigger intraday, so
backtested stop exits are slightly pessimistic or optimistic depending on gaps.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class StrategyConfig:
    entry_threshold: float = 0.55
    exit_threshold: float = 0.48
    stop_loss: float | None = 0.05
    take_profit: float | None = None
    trailing_stop: float | None = 0.08
    cooldown: int = 3
    trend_filter: bool = True  # only enter when price is above its 200-day average

    def __post_init__(self):
        if not 0 < self.exit_threshold <= self.entry_threshold < 1:
            raise ValueError("Need 0 < exit_threshold <= entry_threshold < 1")
        for name in ("stop_loss", "take_profit", "trailing_stop"):
            v = getattr(self, name)
            if v is not None and not 0 < v < 1:
                raise ValueError(f"{name} must be between 0 and 1 (e.g. 0.05 for 5%) or None")


@dataclass
class PositionState:
    in_position: bool = False
    entry_price: float = 0.0
    peak_price: float = 0.0
    cooldown_left: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "PositionState":
        return cls(**{k: d[k] for k in ("in_position", "entry_price", "peak_price", "cooldown_left") if k in d})


@dataclass
class Decision:
    action: str  # "buy", "sell", or "hold"
    reason: str
    state: PositionState = field(repr=False)


def decide(
    state: PositionState,
    prob_up: float,
    price: float,
    cfg: StrategyConfig,
    above_trend: bool = True,
) -> Decision:
    """One step of the strategy at a bar's close. Returns the action and new state."""
    s = PositionState(**asdict(state))

    if s.in_position:
        s.peak_price = max(s.peak_price, price)
        exit_reason = None
        if cfg.stop_loss is not None and price <= s.entry_price * (1 - cfg.stop_loss):
            exit_reason = "stop_loss"
        elif cfg.take_profit is not None and price >= s.entry_price * (1 + cfg.take_profit):
            exit_reason = "take_profit"
        elif cfg.trailing_stop is not None and price <= s.peak_price * (1 - cfg.trailing_stop):
            exit_reason = "trailing_stop"
        elif prob_up < cfg.exit_threshold:
            exit_reason = "model_exit"

        if exit_reason:
            s.in_position = False
            s.cooldown_left = cfg.cooldown if exit_reason in ("stop_loss", "trailing_stop") else 0
            s.entry_price = s.peak_price = 0.0
            return Decision("sell", exit_reason, s)
        return Decision("hold", "in_position", s)

    if s.cooldown_left > 0:
        s.cooldown_left -= 1
        return Decision("hold", "cooldown", s)
    if cfg.trend_filter and not above_trend:
        return Decision("hold", "below_trend", s)
    if prob_up >= cfg.entry_threshold:
        s.in_position = True
        s.entry_price = s.peak_price = price
        return Decision("buy", "model_entry", s)
    return Decision("hold", "no_signal", s)
