"""The Sports tab: every league in sports/catalog.py, read from ESPN."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Callable

import pandas as pd

from sports import espn
from sports.catalog import League, catalog, get_league
from sports.elo import EloModel
from sports.odds import evaluate_line, prob_to_american

from .services import TTLCache


class SportsService:
    def __init__(self, data_dir: str | Path,
                 history_loader: Callable[[League], pd.DataFrame] | None = None,
                 slate_loader: Callable[[League, date, date], list[dict]] | None = None,
                 field_loader: Callable[[League], list[dict]] | None = None,
                 today: Callable[[], date] = date.today):
        self.cache_dir = Path(data_dir) / "sports"
        self.history_loader = history_loader or (lambda lg: espn.load_history(lg, self.cache_dir))
        self.slate_loader = slate_loader or espn.fetch_range
        self.field_loader = field_loader or (lambda lg: [espn.fetch(lg)])
        self.today = today
        self.models = TTLCache(3600)
        self.slates = TTLCache(5 * 60)

    def catalog(self) -> dict:
        return {"sports": catalog()}

    def model(self, lg: League) -> EloModel:
        def train():
            m = EloModel(lg)
            m.fit(self.history_loader(lg))
            return m
        return self.models.get_or_set(lg.key, train)

    def _slate(self, lg: League) -> list[dict]:
        def load():
            if lg.kind == "field":
                return self.field_loader(lg)
            t = self.today()
            start = t - timedelta(days=1)
            return self.slate_loader(lg, start, t + timedelta(days=lg.ahead_days))
        return self.slates.get_or_set(lg.key, load)

    @staticmethod
    def _enrich(m: EloModel, home: str, away: str, neutral: bool = False) -> dict:
        ph, pd_, pa = m.probs(home, away, neutral)
        out = {"home_win_prob": ph, "away_win_prob": pa,
               "home_fair_odds": prob_to_american(ph), "away_fair_odds": prob_to_american(pa),
               "home_elo": round(m.rating[home], 1), "away_elo": round(m.rating[away], 1)}
        if m.lg.draws:
            out.update(draw_prob=pd_, draw_fair_odds=prob_to_american(pd_))
        return out

    def overview(self, key: str) -> dict:
        lg = get_league(key)
        base = {"key": lg.key, "name": lg.name, "kind": lg.kind, "draws": lg.draws}
        if lg.kind == "field":
            events = [e for data in self._slate(lg) for e in espn.parse_field(data)]
            seen, uniq = set(), []
            for e in events:
                if e["id"] not in seen:
                    seen.add(e["id"])
                    uniq.append(e)
            return {**base, "events": uniq}

        m = self.model(lg)
        rows = list({g["id"]: g for data in self._slate(lg) for g in espn.parse_matches(data, lg)}.values())
        upcoming, recent = [], []
        for g in sorted(rows, key=lambda g: g["date"] or ""):
            if g["state"] == "post":
                if g["completed"]:
                    recent.append(g)
                continue
            if m.known(g["home"]) and m.known(g["away"]):
                g = {**g, **self._enrich(m, g["home"], g["away"])}
            else:
                g = {**g, "error": "Not enough history to rate one of these sides yet."}
            upcoming.append(g)
        return {**base, "upcoming": upcoming[:60], "recent": recent[-20:][::-1],
                "rankings": m.rankings(), "evaluation": m.evaluation,
                "trained_through": m.trained_through, "sides": m.sides()}

    def matchup(self, key: str, home: str, away: str, neutral: bool = False) -> dict:
        lg = get_league(key)
        if lg.kind == "field":
            raise ValueError(f"{lg.name} events have a whole field, not two sides.")
        m = self.model(lg)
        for side in (home, away):
            if not m.known(side):
                raise ValueError(f"Unknown team or player {side!r}. Pick one from the list.")
        if home == away:
            raise ValueError("Pick two different sides.")
        return {"home": home, "away": away, "home_name": m.names.get(home, home),
                "away_name": m.names.get(away, away), "neutral": neutral,
                **self._enrich(m, home, away, neutral or lg.home_adv == 0)}

    @staticmethod
    def line(prob: float, odds: float) -> dict:
        if not 0 < prob < 1:
            raise ValueError("prob must be between 0 and 1")
        return evaluate_line(prob, odds)
