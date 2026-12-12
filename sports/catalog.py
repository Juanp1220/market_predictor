"""Every sport and league the app offers, and how to read each from ESPN.

kind:
    "team"  - two teams, home and away (NFL, NBA, soccer...)
    "duel"  - two players, no home side (tennis, UFC)
    "field" - many players in one event (golf, racing); no win probabilities
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class League:
    key: str            # used in URLs, e.g. "nfl"
    name: str           # shown in the app
    path: str           # ESPN path, e.g. "football/nfl"
    kind: str = "team"
    draws: bool = False          # soccer: a draw is a normal result
    home_adv: float = 50.0       # Elo points
    k: float = 20.0              # how fast ratings move
    use_margin: bool = True      # scale updates by margin of victory
    history_days: int = 540      # how much history trains the ratings
    ahead_days: int = 7          # how far ahead to list upcoming games
    params: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Sport:
    key: str
    name: str
    icon: str           # Ionicons name used by the app
    leagues: tuple


def _soccer(key, name, path):
    return League(key, name, f"soccer/{path}", draws=True, home_adv=60, k=20, ahead_days=10)


SPORTS: tuple[Sport, ...] = (
    Sport("football", "Football", "american-football", (
        League("nfl", "NFL", "football/nfl", home_adv=48, k=20, ahead_days=8),
        League("cfb", "College Football", "football/college-football", home_adv=55, k=25,
               ahead_days=8, params={"groups": "80"}),
    )),
    Sport("basketball", "Basketball", "basketball", (
        League("nba", "NBA", "basketball/nba", home_adv=100, k=20, ahead_days=3),
        League("wnba", "WNBA", "basketball/wnba", home_adv=80, k=20, ahead_days=3),
        League("mcbb", "Men's College Basketball", "basketball/mens-college-basketball",
               home_adv=100, k=22, ahead_days=2, history_days=400,
               params={"groups": "50"}),
        League("wcbb", "Women's College Basketball", "basketball/womens-college-basketball",
               home_adv=100, k=22, ahead_days=2, history_days=400,
               params={"groups": "50"}),
    )),
    Sport("baseball", "Baseball", "baseball", (
        League("mlb", "MLB", "baseball/mlb", home_adv=24, k=6, ahead_days=3),
    )),
    Sport("hockey", "Hockey", "disc", (
        League("nhl", "NHL", "hockey/nhl", home_adv=33, k=8, ahead_days=3),
    )),
    Sport("soccer", "Soccer", "football", (
        _soccer("epl", "Premier League", "eng.1"),
        _soccer("laliga", "La Liga", "esp.1"),
        _soccer("seriea", "Serie A", "ita.1"),
        _soccer("bundesliga", "Bundesliga", "ger.1"),
        _soccer("ligue1", "Ligue 1", "fra.1"),
        _soccer("mls", "MLS", "usa.1"),
        _soccer("ligamx", "Liga MX", "mex.1"),
        _soccer("ucl", "Champions League", "uefa.champions"),
    )),
    Sport("tennis", "Tennis", "tennisball", (
        League("atp", "ATP (Men)", "tennis/atp", kind="duel", home_adv=0, k=32, use_margin=False,
               ahead_days=3, history_days=400),
        League("wta", "WTA (Women)", "tennis/wta", kind="duel", home_adv=0, k=32, use_margin=False,
               ahead_days=3, history_days=400),
    )),
    Sport("mma", "MMA", "fitness", (
        League("ufc", "UFC", "mma/ufc", kind="duel", home_adv=0, k=40, use_margin=False,
               ahead_days=21, history_days=1100),
    )),
    Sport("golf", "Golf", "golf", (
        League("pga", "PGA Tour", "golf/pga", kind="field"),
        League("lpga", "LPGA", "golf/lpga", kind="field"),
    )),
    Sport("racing", "Racing", "car-sport", (
        League("f1", "Formula 1", "racing/f1", kind="field"),
        League("nascar", "NASCAR Cup", "racing/nascar-premier", kind="field"),
    )),
)

LEAGUES: dict[str, League] = {lg.key: lg for sp in SPORTS for lg in sp.leagues}


def get_league(key: str) -> League:
    try:
        return LEAGUES[key.lower()]
    except KeyError:
        raise ValueError(f"Unknown league {key!r}") from None


def catalog() -> list[dict]:
    return [{"key": sp.key, "name": sp.name, "icon": sp.icon,
             "leagues": [{"key": lg.key, "name": lg.name, "kind": lg.kind} for lg in sp.leagues]}
            for sp in SPORTS]
