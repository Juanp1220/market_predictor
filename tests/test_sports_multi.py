"""The Sports tab: ESPN parsing, the Elo model, and the service, all offline."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from server.sports_service import SportsService
from sports import espn
from sports.catalog import LEAGUES, SPORTS, catalog, get_league
from sports.elo import EloModel


def team_event(gid, when, home, away, hs, as_, state="post", draws_ok=True):
    done = state == "post"
    return {"id": gid, "date": when, "shortName": f"{away} @ {home}", "competitions": [{
        "id": gid, "date": when,
        "status": {"type": {"completed": done, "state": state, "shortDetail": "Final" if done else "7:30 PM"}},
        "competitors": [
            {"homeAway": "home", "score": str(hs), "winner": done and hs > as_,
             "team": {"abbreviation": home, "displayName": f"{home} City"}},
            {"homeAway": "away", "score": str(as_), "winner": done and as_ > hs,
             "team": {"abbreviation": away, "displayName": f"{away} Town"}},
        ]}]}


def player(name, order, winner=False):
    return {"order": order, "winner": winner, "athlete": {"displayName": name}}


def test_catalog_has_every_sport():
    keys = {s["key"] for s in catalog()}
    assert {"football", "basketball", "baseball", "hockey", "soccer", "tennis", "mma", "golf", "racing"} <= keys
    assert get_league("EPL").draws and not get_league("nba").draws
    with pytest.raises(ValueError):
        get_league("curling")
    assert len(LEAGUES) == sum(len(s.leagues) for s in SPORTS)


def test_parse_team_games_and_draws():
    data = {"events": [team_event("1", "2026-11-01T19:00Z", "ARS", "CHE", 2, 2),
                       team_event("2", "2026-11-02T19:00Z", "LIV", "MCI", 0, 1),
                       team_event("3", "2026-12-12T15:00Z", "FUL", "BOU", 0, 0, state="pre")]}
    rows = espn.parse_matches(data, get_league("epl"))
    assert [r["result"] for r in rows] == ["D", "A", ""]
    assert rows[0]["home_name"] == "ARS City"
    # the same tie in a no-draw league is dropped from training
    assert espn.parse_matches({"events": [data["events"][0]]}, get_league("nfl"))[0]["result"] == ""


def test_parse_tennis_skips_doubles():
    comp = {"id": "9", "date": "2026-12-09T13:10Z", "round": {"displayName": "Final"},
            "status": {"type": {"completed": True, "state": "post"}},
            "competitors": [player("A. Player", 1), player("B. Player", 2, winner=True)]}
    dbl = {"id": "10", "competitors": [{"order": 1, "roster": {}}, {"order": 2, "roster": {}}]}
    data = {"events": [{"name": "Finals", "groupings": [
        {"grouping": {"displayName": "Men's Singles"}, "competitions": [comp]},
        {"grouping": {"displayName": "Men's Doubles"}, "competitions": [dbl]}]}]}
    rows = espn.parse_matches(data, get_league("atp"))
    assert len(rows) == 1 and rows[0]["result"] == "A" and rows[0]["event"] == "Finals · Final"


def test_parse_ufc_bouts():
    bout = {"id": "5", "date": "2026-12-12T22:00Z", "type": {"abbreviation": "Flyweight"},
            "status": {"type": {"completed": False, "state": "pre", "shortDetail": "Sat 5:00 PM"}},
            "competitors": [player("Fighter Two", 2), player("Fighter One", 1)]}
    rows = espn.parse_matches({"events": [{"name": "UFC 335", "competitions": [bout]}]}, get_league("ufc"))
    assert rows[0]["home"] == "Fighter One" and rows[0]["event"] == "UFC 335 · Flyweight"


def test_parse_golf_leaderboard():
    data = {"events": [{"id": "g", "name": "Q-School", "date": "2026-12-10T05:00Z", "competitions": [{
        "status": {"type": {"state": "in", "shortDetail": "Round 3"}},
        "competitors": [{"order": 2, "score": "-3", "athlete": {"displayName": "Second"}},
                        {"order": 1, "score": "-5", "athlete": {"displayName": "First"}}]}]}]}
    ev = espn.parse_field(data)[0]
    assert [r["name"] for r in ev["leaderboard"]] == ["First", "Second"] and ev["status"] == "Round 3"


def synthetic_history(league_key, n_days=300, seed=0):
    """A league with hidden strengths, in ESPN-parsed form."""
    lg = get_league(league_key)
    rng = np.random.default_rng(seed)
    teams = [f"T{i:02d}" for i in range(12)]
    power = {t: rng.normal(0, 150) for t in teams}
    rows, gid, day = [], 0, pd.Timestamp("2026-01-01", tz="UTC")
    for _ in range(n_days // 3):
        order = rng.permutation(teams)
        for h, a in zip(order[:6], order[6:]):
            e = 1 / (1 + 10 ** (-(power[h] - power[a] + lg.home_adv) / 400))
            u = rng.random()
            draw = lg.draws and abs(u - e) < 0.12
            res = "D" if draw else ("H" if u < e else "A")
            hs, as_ = (1, 1) if res == "D" else ((2, 0) if res == "H" else (0, 2))
            rows.append({"id": str(gid), "date": day, "home": h, "away": a, "home_name": h, "away_name": a,
                         "home_score": hs, "away_score": as_, "result": res, "completed": True,
                         "state": "post", "status": "Final", "event": ""})
            gid += 1
        day += pd.Timedelta(days=3)
    return pd.DataFrame(rows)


@pytest.mark.parametrize("key", ["nfl", "epl", "atp"])
def test_elo_learns_strength(key):
    m = EloModel(get_league(key))
    ev = m.fit(synthetic_history(key))
    base = ev["draw_rate"] if "draw_rate" in ev else 0
    assert ev["accuracy"] > 0.55 - base / 2
    ph, pdraw, pa = m.probs("T00", "T01")
    assert abs(ph + pdraw + pa - 1) < 1e-9
    assert (pdraw > 0) == get_league(key).draws
    assert m.rankings()[0]["elo"] >= m.rankings()[-1]["elo"]


def test_history_cache(tmp_path):
    lg = get_league("nfl")
    calls = []

    def fetcher(league, y, m):
        calls.append((y, m))
        return [{"events": [team_event(f"{y}{m}-{d}", f"{y}-{m:02d}-{d:02d}T18:00Z", "AAA", "BBB", 20, 10)
                            for d in (3, 10, 17)]}]

    today = date(2026, 12, 11)
    g1 = espn.load_history(lg, tmp_path, today=today, fetcher=fetcher)
    n = len(calls)
    assert n == 19                    # Jun 2025 .. Dec 2026, one request per month
    g2 = espn.load_history(lg, tmp_path, today=today, fetcher=fetcher)
    assert len(calls) == n            # the current month is only re-fetched after an hour
    assert len(g1) == len(g2) > 10 and set(g1["result"]) == {"H"}


def test_service_overview_and_matchup(tmp_path):
    def slate(lg, s, e):
        return [{"events": [team_event("u1", "2026-12-12T20:00Z", "T00", "T01", 0, 0, state="pre"),
                            team_event("u2", "2026-12-12T20:00Z", "T00", "ZZZ", 0, 0, state="pre"),
                            team_event("r1", "2026-12-10T20:00Z", "T02", "T03", 3, 1)]}]
    svc = SportsService(tmp_path, history_loader=lambda lg: synthetic_history(lg.key), slate_loader=slate,
                        today=lambda: date(2026, 12, 11))
    ov = svc.overview("epl")
    assert ov["upcoming"][0]["draw_prob"] > 0 and "error" in ov["upcoming"][1]
    assert ov["recent"][0]["home"] == "T02" and len(ov["rankings"]) > 5 and ov["evaluation"]["accuracy"] > 0
    mu = svc.matchup("epl", "T00", "T01")
    assert abs(mu["home_win_prob"] + mu["draw_prob"] + mu["away_win_prob"] - 1) < 1e-9
    with pytest.raises(ValueError):
        svc.matchup("epl", "T00", "NOPE")


def test_service_field_league(tmp_path):
    data = {"events": [{"id": "g", "name": "Open", "competitions": [{"competitors": [
        {"order": 1, "score": "-9", "athlete": {"displayName": "Leader"}}]}]}]}
    svc = SportsService(tmp_path, history_loader=lambda lg: pd.DataFrame(), field_loader=lambda lg: [data])
    ov = svc.overview("pga")
    assert ov["kind"] == "field" and ov["events"][0]["leaderboard"][0]["name"] == "Leader"
