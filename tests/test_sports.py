import pandas as pd
import pytest

from sports.nba_data import current_season, recent_seasons, synthetic_games, team_logs_to_games
from sports.nba_model import NBAPredictor, build_features
from sports.odds import american_to_prob, evaluate_line, expected_value, prob_to_american


def test_season_strings():
    from datetime import date
    assert current_season(date(2026, 12, 10)) == "2026-27"
    assert current_season(date(2027, 3, 1)) == "2026-27"
    assert recent_seasons(3, date(2026, 12, 10)) == ["2024-25", "2025-26", "2026-27"]


def test_team_logs_to_games():
    logs = pd.DataFrame({
        "GAME_ID": ["1", "1"], "GAME_DATE": ["2025-01-02"] * 2,
        "TEAM_ABBREVIATION": ["LAL", "BOS"], "MATCHUP": ["LAL vs. BOS", "BOS @ LAL"],
        "PTS": [110, 102],
    })
    g = team_logs_to_games(logs, "2024-25")
    assert g.iloc[0][["home", "away", "home_pts", "away_pts", "home_win"]].tolist() == ["LAL", "BOS", 110, 102, 1]


def test_features_are_pre_game():
    """A game's own score must not change its features."""
    games = synthetic_games(n_seasons=2, seed=3)
    X1, _ = build_features(games)
    altered = games.copy()
    i = 500
    altered.loc[i, ["home_pts", "away_pts"]] = [200, 50]
    X2, _ = build_features(altered)
    pd.testing.assert_series_equal(X1.loc[i], X2.loc[i])
    assert not X1.loc[i + 50:].equals(X2.loc[i + 50:])  # later games do change


def test_model_beats_coin_flip_on_synthetic_league():
    games = synthetic_games(n_seasons=4, seed=1)
    nba = NBAPredictor()
    ev = nba.fit(games)
    assert ev["model"]["accuracy"] > 0.6
    assert ev["model"]["log_loss"] < ev["always_home"]["log_loss"]
    p = nba.predict("T01", "T02")
    assert 0 < p["home_win_prob"] < 1
    assert p["home_win_prob"] + p["away_win_prob"] == pytest.approx(1)
    assert len(nba.ratings()) == 16


def test_odds_math():
    assert american_to_prob(-150) == pytest.approx(0.6)
    assert american_to_prob(150) == pytest.approx(0.4)
    assert prob_to_american(0.6) == -150
    assert prob_to_american(0.4) == 150
    assert expected_value(0.5, 100) == pytest.approx(0)
    assert evaluate_line(0.6, 120)["value"] is True
    assert evaluate_line(0.4, -150)["value"] is False
    with pytest.raises(ValueError):
        american_to_prob(50)
