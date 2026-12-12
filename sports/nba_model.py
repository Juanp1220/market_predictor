"""NBA win-probability model.

Walks through games in date order, keeping each team's state: an Elo rating,
rest days, and the last 10 results. Features for a game are computed from that
state *before* the game is played. The ratings are updated only afterwards,
so no game ever "sees" its own result.

A logistic regression then combines the features into a home-win probability.
"""

from __future__ import annotations

import math
from collections import defaultdict, deque
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ELO_START = 1500.0
ELO_K = 20.0
HOME_ADV = 100.0          # Elo points
SEASON_CARRY = 0.75       # fraction of rating kept between seasons
FORM_WINDOW = 10

FEATURES = [
    "elo_diff", "elo_prob", "rest_home", "rest_away", "b2b_home", "b2b_away",
    "margin10_home", "margin10_away", "win10_home", "win10_away",
]


def elo_expect(diff: float) -> float:
    return 1 / (1 + 10 ** (-diff / 400))


@dataclass
class TeamState:
    elo: float = ELO_START
    last_date: pd.Timestamp | None = None
    margins: deque = field(default_factory=lambda: deque(maxlen=FORM_WINDOW))


class LeagueState:
    def __init__(self):
        self.teams: dict[str, TeamState] = defaultdict(TeamState)
        self.season: str | None = None

    def start_season(self, season: str) -> None:
        if self.season is not None and season != self.season:
            for t in self.teams.values():
                t.elo = SEASON_CARRY * t.elo + (1 - SEASON_CARRY) * ELO_START
                t.margins.clear()
                t.last_date = None
        self.season = season

    def features(self, home: str, away: str, when: pd.Timestamp) -> dict:
        h, a = self.teams[home], self.teams[away]

        def rest(t: TeamState) -> float:
            return 7.0 if t.last_date is None else float(min((when - t.last_date).days, 7))

        def form(t: TeamState) -> tuple[float, float]:
            if not t.margins:
                return 0.0, 0.5
            m = np.array(t.margins)
            return float(m.mean()), float((m > 0).mean())

        mh, wh = form(h)
        ma, wa = form(a)
        rh, ra = rest(h), rest(a)
        diff = h.elo - a.elo
        return {
            "elo_diff": diff,
            "elo_prob": elo_expect(diff + HOME_ADV),
            "rest_home": rh, "rest_away": ra,
            "b2b_home": float(rh <= 1), "b2b_away": float(ra <= 1),
            "margin10_home": mh, "margin10_away": ma,
            "win10_home": wh, "win10_away": wa,
        }

    def update(self, home: str, away: str, home_pts: int, away_pts: int, when: pd.Timestamp) -> None:
        h, a = self.teams[home], self.teams[away]
        margin = home_pts - away_pts
        expected = elo_expect(h.elo - a.elo + HOME_ADV)
        result = 1.0 if margin > 0 else 0.0
        winner_diff = (h.elo + HOME_ADV - a.elo) if margin > 0 else (a.elo - h.elo - HOME_ADV)
        mov_mult = math.log(abs(margin) + 1) * 2.2 / (winner_diff * 0.001 + 2.2)
        delta = ELO_K * mov_mult * (result - expected)
        h.elo += delta
        a.elo -= delta
        h.margins.append(margin)
        a.margins.append(-margin)
        h.last_date = a.last_date = when


def build_features(games: pd.DataFrame) -> tuple[pd.DataFrame, LeagueState]:
    """Pre-game features for every game, plus the league state after the last game."""
    state = LeagueState()
    rows = []
    for g in games.sort_values(["date", "game_id"]).itertuples(index=False):
        state.start_season(g.season)
        rows.append(state.features(g.home, g.away, g.date))
        state.update(g.home, g.away, g.home_pts, g.away_pts, g.date)
    X = pd.DataFrame(rows, index=games.sort_values(["date", "game_id"]).index)
    return X, state


def _model():
    return make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=1000))


def _scores(y, p) -> dict:
    return {
        "accuracy": float(accuracy_score(y, p > 0.5)),
        "log_loss": float(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6))),
        "brier": float(brier_score_loss(y, p)),
    }


class NBAPredictor:
    def __init__(self):
        self.model = None
        self.state: LeagueState | None = None
        self.evaluation: dict = {}
        self.trained_through: str | None = None

    def fit(self, games: pd.DataFrame, min_games: int = 10) -> dict:
        """Evaluate on the most recent complete season held out, then refit on everything."""
        games = games.sort_values(["date", "game_id"]).reset_index(drop=True)
        X, state = build_features(games)
        y = games["home_win"].to_numpy()

        # Skip each season's first games, when form features are mostly empty.
        nth = games.groupby("season").cumcount()
        usable = (nth >= min_games).to_numpy()

        seasons = sorted(games["season"].unique())
        if len(seasons) >= 3:
            # Hold out the latest season with a full sample (skip an in-progress one).
            counts = games["season"].value_counts()
            complete = [s for s in seasons if counts[s] >= 0.6 * counts.max()]
            test_season = complete[-1] if complete else seasons[-1]
            train = usable & (games["season"] < test_season).to_numpy() & (games["season"] != seasons[0]).to_numpy()
            test = usable & (games["season"] == test_season).to_numpy()
            m = _model().fit(X[train][FEATURES], y[train])
            p = m.predict_proba(X[test][FEATURES])[:, 1]
            self.evaluation = {
                "test_season": test_season,
                "test_games": int(test.sum()),
                "model": _scores(y[test], p),
                "elo_only": _scores(y[test], X[test]["elo_prob"].to_numpy()),
                "always_home": _scores(y[test], np.full(test.sum(), y[train].mean())),
                "home_win_rate": float(y[test].mean()),
            }

        fit_rows = usable & (games["season"] != seasons[0]).to_numpy() if len(seasons) > 1 else usable
        self.model = _model().fit(X[fit_rows][FEATURES], y[fit_rows])
        self.state = state
        self.trained_through = str(games["date"].max().date())
        return self.evaluation

    def predict(self, home: str, away: str, when: pd.Timestamp | None = None) -> dict:
        if self.model is None or self.state is None:
            raise RuntimeError("Call fit() first")
        for team in (home, away):
            if team not in self.state.teams:  # don't let the defaultdict invent a team
                raise ValueError(f"Unknown team {team!r}")
        when = pd.Timestamp(when or pd.Timestamp.today().normalize())
        feats = self.state.features(home, away, when)
        p = float(self.model.predict_proba(pd.DataFrame([feats])[FEATURES])[0, 1])
        return {
            "home": home, "away": away, "home_win_prob": p, "away_win_prob": 1 - p,
            "home_elo": round(self.state.teams[home].elo, 1),
            "away_elo": round(self.state.teams[away].elo, 1),
            "rest_home": feats["rest_home"], "rest_away": feats["rest_away"],
        }

    def ratings(self) -> list[dict]:
        if self.state is None:
            return []
        rows = [{"team": t, "elo": round(s.elo, 1),
                 "last10_margin": round(float(np.mean(s.margins)), 1) if s.margins else 0.0}
                for t, s in self.state.teams.items()]
        return sorted(rows, key=lambda r: -r["elo"])
