import json

import numpy as np
import pandas as pd
import pytest

from predictor.backtest import run_backtest
from predictor.broker import AlpacaPaperBroker, LocalPaperBroker
from predictor.data import periods_per_year, synthetic_prices
from predictor.features import build_features, make_dataset
from predictor.live import run_live_step
from predictor.model import walk_forward_predict
from predictor.strategy import PositionState, StrategyConfig, decide


@pytest.fixture(scope="module")
def prices():
    return synthetic_prices(n=900, seed=1)


def test_features_do_not_use_future_data(prices):
    """Changing prices after day T must not change any feature on or before T."""
    T = 600
    altered = prices.copy()
    altered.iloc[T + 1:] *= 3.0
    a, b = build_features(prices), build_features(altered)
    pd.testing.assert_frame_equal(a.iloc[: T + 1], b.iloc[: T + 1])


def test_walk_forward_has_no_lookahead(prices):
    """Predictions made before T must be identical no matter what happens after T."""
    X, y = make_dataset(prices)
    altered = prices.copy()
    T = 700
    altered.iloc[T:, :4] *= np.linspace(1, 2, len(altered) - T)[:, None]
    X2, y2 = make_dataset(altered)
    p1 = walk_forward_predict(X, y, "logreg", min_train=300, retrain_every=50)
    p2 = walk_forward_predict(X2, y2, "logreg", min_train=300, retrain_every=50)
    cutoff = prices.index[T - 2]  # last row whose features AND training labels predate T
    pd.testing.assert_series_equal(p1[:cutoff], p2[:cutoff])


def test_target_is_next_day_direction(prices):
    X, y = make_dataset(prices)
    i = 100
    date = y.index[i]
    loc = prices.index.get_loc(date)
    expected = float(prices["Close"].iloc[loc + 1] > prices["Close"].iloc[loc])
    assert y.iloc[i] == expected
    assert np.isnan(y.iloc[-1])  # today's outcome is unknown


cfg = StrategyConfig(entry_threshold=0.55, exit_threshold=0.48, stop_loss=0.05,
                     take_profit=0.10, trailing_stop=0.08, cooldown=2)


def test_entry_and_model_exit():
    d = decide(PositionState(), 0.6, 100, cfg)
    assert d.action == "buy" and d.state.entry_price == 100
    d = decide(d.state, 0.45, 101, cfg)
    assert (d.action, d.reason) == ("sell", "model_exit")


def test_stop_loss_then_cooldown():
    s = decide(PositionState(), 0.9, 100, cfg).state
    d = decide(s, 0.9, 94.9, cfg)
    assert (d.action, d.reason) == ("sell", "stop_loss")
    d = decide(d.state, 0.9, 95, cfg)
    assert d.reason == "cooldown"
    d = decide(d.state, 0.9, 95, cfg)
    assert d.reason == "cooldown"
    assert decide(d.state, 0.9, 95, cfg).action == "buy"


def test_take_profit_and_trailing_stop():
    s = decide(PositionState(), 0.9, 100, cfg).state
    assert decide(s, 0.9, 110.5, cfg).reason == "take_profit"
    loose = StrategyConfig(stop_loss=None, take_profit=None, trailing_stop=0.08)
    s = decide(PositionState(), 0.9, 100, loose).state
    s = decide(s, 0.9, 120, loose).state       # new peak 120
    d = decide(s, 0.9, 110, loose)             # 8.3% below peak
    assert (d.action, d.reason) == ("sell", "trailing_stop")


def test_trend_filter_blocks_entry():
    assert decide(PositionState(), 0.9, 100, cfg, above_trend=False).reason == "below_trend"


def test_invalid_config():
    with pytest.raises(ValueError):
        StrategyConfig(entry_threshold=0.4, exit_threshold=0.5)
    with pytest.raises(ValueError):
        StrategyConfig(stop_loss=5)


def test_backtest_always_in_matches_buy_and_hold(prices):
    """Probability 1 forever with no stops and no costs = buy and hold."""
    probs = pd.Series(1.0, index=prices.index[250:])
    always = StrategyConfig(stop_loss=None, trailing_stop=None, trend_filter=False)
    res = run_backtest(prices, probs, always, fee_bps=0, slippage_bps=0)
    assert res.equity.iloc[-1] == pytest.approx(res.benchmark.iloc[-1], rel=1e-9)
    assert res.metrics["exposure"] == 1.0


def test_backtest_never_in_stays_flat(prices):
    probs = pd.Series(0.0, index=prices.index[250:])
    res = run_backtest(prices, probs, StrategyConfig())
    assert (res.equity == 1.0).all()
    assert res.metrics["trades"] == 0


def test_costs_reduce_returns(prices):
    rng = np.random.default_rng(0)
    probs = pd.Series(rng.random(len(prices) - 250), index=prices.index[250:])
    c = StrategyConfig(trend_filter=False)
    free = run_backtest(prices, probs, c, fee_bps=0, slippage_bps=0)
    paid = run_backtest(prices, probs, c, fee_bps=10, slippage_bps=10)
    assert paid.equity.iloc[-1] < free.equity.iloc[-1]


def test_local_paper_broker_round_trip(tmp_path):
    b = LocalPaperBroker(tmp_path / "acct.json", starting_cash=1000, cost_bps=0)
    b.buy_all("X", 10)
    assert b.position_qty("X") == pytest.approx(100)
    b.sell_all("X", 12)
    assert b.account["cash"] == pytest.approx(1200)
    b.save()
    assert json.loads((tmp_path / "acct.json").read_text())["cash"] == pytest.approx(1200)


def test_live_step_writes_state(tmp_path, prices):
    broker = LocalPaperBroker(tmp_path / "acct.json")
    out = run_live_step("SYN", prices, broker, StrategyConfig(trend_filter=False),
                        tmp_path / "state.json", model_name="logreg")
    assert out["action"] in {"buy", "sell", "hold"}
    assert 0 <= out["prob_up"] <= 1
    assert "SYN" in json.loads((tmp_path / "state.json").read_text())


def test_symbol_helpers():
    assert periods_per_year("BTC-USD") == 365
    assert periods_per_year("AAPL") == 252
    assert AlpacaPaperBroker.to_alpaca("BTC-USD") == "BTC/USD"
    assert AlpacaPaperBroker.to_alpaca("BTC-USD", for_orders=False) == "BTCUSD"
    assert AlpacaPaperBroker.to_alpaca("aapl") == "AAPL"
