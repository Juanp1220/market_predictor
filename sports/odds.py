"""Betting-odds math. Converts between probabilities and American odds and
measures whether a sportsbook line offers value against the model."""

from __future__ import annotations


def prob_to_american(p: float) -> int:
    """Fair American odds for a win probability (no sportsbook margin)."""
    p = min(max(p, 1e-6), 1 - 1e-6)
    return round(-100 * p / (1 - p)) if p >= 0.5 else round(100 * (1 - p) / p)


def american_to_prob(odds: float) -> float:
    """Implied win probability from American odds, e.g. -150 -> 0.60, +130 -> 0.435."""
    if odds == 0 or -100 < odds < 100:
        raise ValueError("American odds must be <= -100 or >= +100")
    return -odds / (-odds + 100) if odds < 0 else 100 / (odds + 100)


def payout_per_dollar(odds: float) -> float:
    """Profit on a winning $1 bet."""
    return 100 / -odds if odds < 0 else odds / 100


def expected_value(p: float, odds: float, stake: float = 100.0) -> float:
    """Expected profit of a bet of `stake` if the true win probability is `p`."""
    return stake * (p * payout_per_dollar(odds) - (1 - p))


def evaluate_line(p_model: float, odds: float) -> dict:
    """Compare the model's probability with a sportsbook line."""
    implied = american_to_prob(odds)
    ev = expected_value(p_model, odds)
    return {
        "odds": odds,
        "implied_prob": implied,
        "model_prob": p_model,
        "edge": p_model - implied,
        "ev_per_100": ev,
        "value": ev > 0,
    }
