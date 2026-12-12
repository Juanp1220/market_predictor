"""NBA game data from stats.nba.com (through the nba_api package), cached to CSV.

`load_games` returns one row per game:
    game_id, date, season, home, away, home_pts, away_pts, home_win
"""

from __future__ import annotations

import time
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

GAME_COLUMNS = ["game_id", "date", "season", "home", "away", "home_pts", "away_pts", "home_win"]


def current_season(today: date | None = None) -> str:
    """NBA seasons start in October: Dec 2026 -> '2026-27', Mar 2027 -> '2026-27'."""
    today = today or date.today()
    start = today.year if today.month >= 10 else today.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def recent_seasons(n: int, today: date | None = None) -> list[str]:
    start = int(current_season(today)[:4])
    return [f"{y}-{(y + 1) % 100:02d}" for y in range(start - n + 1, start + 1)]


def team_logs_to_games(logs: pd.DataFrame, season: str) -> pd.DataFrame:
    """Turn nba_api's two-rows-per-game team logs into one row per game."""
    logs = logs.dropna(subset=["PTS"]).copy()
    logs["is_home"] = logs["MATCHUP"].str.contains("vs.", regex=False)
    home = logs[logs["is_home"]].set_index("GAME_ID")
    away = logs[~logs["is_home"]].set_index("GAME_ID")
    both = home.join(away, lsuffix="_h", rsuffix="_a", how="inner")
    games = pd.DataFrame({
        "game_id": both.index.astype(str),
        "date": pd.to_datetime(both["GAME_DATE_h"]),
        "season": season,
        "home": both["TEAM_ABBREVIATION_h"].values,
        "away": both["TEAM_ABBREVIATION_a"].values,
        "home_pts": both["PTS_h"].astype(int).values,
        "away_pts": both["PTS_a"].astype(int).values,
    })
    games["home_win"] = (games["home_pts"] > games["away_pts"]).astype(int)
    return games.sort_values(["date", "game_id"]).reset_index(drop=True)


def _fetch_season(season: str) -> pd.DataFrame:  # pragma: no cover - network
    from nba_api.stats.endpoints import leaguegamefinder

    finder = leaguegamefinder.LeagueGameFinder(
        season_nullable=season, league_id_nullable="00",
        season_type_nullable="Regular Season", timeout=60,
    )
    return team_logs_to_games(finder.get_data_frames()[0], season)


def load_games(seasons: list[str], cache_dir: str | Path = "data/nba", max_age_hours: float = 6) -> pd.DataFrame:
    """Load several seasons, using cached CSVs. The current season is refreshed
    when its cache is older than `max_age_hours`; finished seasons never are."""
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    now_season = current_season()
    frames = []
    for s in seasons:
        path = cache_dir / f"games_{s}.csv"
        stale = (s == now_season and path.exists()
                 and time.time() - path.stat().st_mtime > max_age_hours * 3600)
        if path.exists() and not stale:
            df = pd.read_csv(path, parse_dates=["date"], dtype={"game_id": str})
        else:
            df = _fetch_season(s)
            df.to_csv(path, index=False)
            time.sleep(0.6)  # be polite to stats.nba.com
        frames.append(df)
    games = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=GAME_COLUMNS)
    return games.sort_values(["date", "game_id"]).reset_index(drop=True)


def todays_games() -> list[dict]:  # pragma: no cover - network
    """Today's schedule from the NBA live scoreboard."""
    from nba_api.live.nba.endpoints import scoreboard

    data = scoreboard.ScoreBoard().get_dict()["scoreboard"]
    out = []
    for g in data.get("games", []):
        out.append({
            "game_id": g["gameId"],
            "home": g["homeTeam"]["teamTricode"],
            "away": g["awayTeam"]["teamTricode"],
            "home_name": f'{g["homeTeam"].get("teamCity", "")} {g["homeTeam"].get("teamName", "")}'.strip(),
            "away_name": f'{g["awayTeam"].get("teamCity", "")} {g["awayTeam"].get("teamName", "")}'.strip(),
            "status": g.get("gameStatusText", ""),
            "start_utc": g.get("gameTimeUTC"),
            "home_score": g["homeTeam"].get("score"),
            "away_score": g["awayTeam"].get("score"),
        })
    return out


def synthetic_games(n_seasons: int = 4, games_per_team: int = 60, seed: int = 0) -> pd.DataFrame:
    """Fake league with hidden team strengths. Used for tests and offline demos."""
    rng = np.random.default_rng(seed)
    teams = [f"T{i:02d}" for i in range(16)]
    rows, gid = [], 0
    strength = {t: rng.normal(0, 5) for t in teams}
    for s in range(n_seasons):
        season = f"{2020 + s}-{(21 + s) % 100:02d}"
        day = pd.Timestamp(f"{2020 + s}-10-20")
        for t in teams:  # strengths drift between seasons
            strength[t] = 0.7 * strength[t] + rng.normal(0, 3)
        for _ in range(games_per_team * len(teams) // 2 // 8):
            order = rng.permutation(teams)
            for h, a in zip(order[:8], order[8:]):
                margin = strength[h] - strength[a] + 2.5 + rng.normal(0, 12)
                hp = int(110 + margin / 2 + rng.normal(0, 3))
                ap = int(110 - margin / 2 + rng.normal(0, 3))
                if hp == ap:
                    hp += 1
                rows.append([f"{gid:07d}", day, season, h, a, hp, ap, int(hp > ap)])
                gid += 1
            day += pd.Timedelta(days=int(rng.integers(1, 3)))
    return pd.DataFrame(rows, columns=GAME_COLUMNS)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
