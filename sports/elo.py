"""Elo ratings that work for any head-to-head sport.

Games are replayed in date order. Each prediction uses only the ratings from
before that game, so the accuracy numbers are honest: the model never sees a
result before predicting it.

Soccer gets a third outcome, the draw. Its probability is largest when two
sides are even, and it's scaled so the average matches the league's real draw rate.
"""

from __future__ import annotations

import math
from collections import defaultdict

import numpy as np
import pandas as pd

from .catalog import League

START = 1500.0
GAP_DAYS = 100       # a break this long counts as a new season
CARRY = 0.75         # rating kept across a new season
MIN_GAMES = 5        # rankings only list sides with at least this many games


def expect(diff: float) -> float:
    return 1 / (1 + 10 ** (-diff / 400))


class EloModel:
    def __init__(self, league: League):
        self.lg = league
        self.rating: dict[str, float] = defaultdict(lambda: START)
        self.games: dict[str, int] = defaultdict(int)
        self.record: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # W, L, D
        self.last: dict[str, pd.Timestamp] = {}
        self.names: dict[str, str] = {}
        self.draw_scale = 0.0
        self.evaluation: dict = {}
        self.trained_through: str | None = None

    # -- probabilities
    def probs(self, home: str, away: str, neutral: bool = False) -> tuple[float, float, float]:
        """(home win, draw, away win)."""
        adv = 0.0 if neutral else self.lg.home_adv
        e = expect(self.rating[home] - self.rating[away] + adv)
        if not self.lg.draws:
            return e, 0.0, 1 - e
        d = self.draw_scale * _closeness(e)
        ph, pa = max(e - d / 2, 0.01), max(1 - e - d / 2, 0.01)
        tot = ph + d + pa
        return ph / tot, d / tot, pa / tot

    # -- training
    def _new_season_check(self, team: str, when: pd.Timestamp) -> None:
        prev = self.last.get(team)
        if prev is not None and (when - prev).days > GAP_DAYS:
            self.rating[team] = CARRY * self.rating[team] + (1 - CARRY) * START
            self.record[team] = [0, 0, 0]

    def update(self, g) -> None:
        h, a = g.home, g.away
        for t in (h, a):
            self._new_season_check(t, g.date)
        e = expect(self.rating[h] - self.rating[a] + self.lg.home_adv)
        score = {"H": 1.0, "A": 0.0, "D": 0.5}[g.result]
        mult = 1.0
        if self.lg.use_margin and pd.notna(g.home_score) and pd.notna(g.away_score):
            margin = abs(float(g.home_score) - float(g.away_score))
            if margin > 0:
                fav_diff = (self.rating[h] + self.lg.home_adv - self.rating[a]) * (1 if score == 1 else -1)
                mult = math.log(margin + 1) * 2.2 / (max(fav_diff, -400) * 0.001 + 2.2)
        delta = self.lg.k * mult * (score - e)
        self.rating[h] += delta
        self.rating[a] -= delta
        for t, res in ((h, g.result), (a, {"H": "A", "A": "H", "D": "D"}[g.result])):
            self.games[t] += 1
            self.record[t][{"H": 0, "A": 1, "D": 2}[res]] += 1
            self.last[t] = g.date
        self.names[h] = getattr(g, "home_name", h) or h
        self.names[a] = getattr(g, "away_name", a) or a

    def fit(self, games: pd.DataFrame, test_frac: float = 0.3) -> dict:
        games = games.sort_values(["date", "id"]).reset_index(drop=True)
        if games.empty:
            raise ValueError("No finished games found for this league in the last year or so.")
        if self.lg.draws:
            rate = float((games["result"] == "D").mean())
            # first pass: average closeness under even-ish ratings, to scale draws
            self.draw_scale = rate / 0.75 if rate > 0 else 0.0
        n_test_from = int(len(games) * (1 - test_frac))
        preds, actual = [], []
        for i, g in enumerate(games.itertuples(index=False)):
            if i >= n_test_from and self.games[g.home] >= MIN_GAMES and self.games[g.away] >= MIN_GAMES:
                preds.append(self.probs(g.home, g.away))
                actual.append(g.result)
            self.update(g)
        self.trained_through = str(games["date"].max().date())
        self.evaluation = _evaluate(preds, actual, self.lg.draws)
        return self.evaluation

    # -- output
    def known(self, side: str) -> bool:
        return side in self.games

    def rankings(self, n: int = 30) -> list[dict]:
        rows = [{"team": t, "name": self.names.get(t, t), "elo": round(r, 1),
                 "record": "-".join(str(x) for x in (self.record[t] if self.lg.draws else self.record[t][:2])),
                 "games": self.games[t]}
                for t, r in self.rating.items() if self.games[t] >= MIN_GAMES]
        return sorted(rows, key=lambda r: -r["elo"])[:n]

    def sides(self) -> list[dict]:
        return sorted(({"key": t, "name": self.names.get(t, t)} for t in self.games),
                      key=lambda r: r["name"])


def _closeness(e: float) -> float:
    """1 when sides are even, falling toward 0 as one side dominates."""
    return math.exp(-((e - 0.5) / 0.3) ** 2)


def _evaluate(preds: list, actual: list, draws: bool) -> dict:
    if not preds:
        return {}
    p = np.array(preds)
    picks = np.array(["H", "D", "A"])[p.argmax(axis=1)]
    act = np.array(actual)
    out = {"test_games": len(act), "accuracy": float((picks == act).mean()),
           "home_win_rate": float((act == "H").mean())}
    if draws:
        out["draw_rate"] = float((act == "D").mean())
    idx = {"H": 0, "D": 1, "A": 2}
    probs_of_actual = np.clip([p[i, idx[a]] for i, a in enumerate(act)], 1e-6, 1)
    out["log_loss"] = float(-np.log(probs_of_actual).mean())
    return out
