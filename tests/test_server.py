"""Starts the real HTTP server on synthetic data and calls every endpoint."""

import socket
import threading
import time

import pytest
import requests
import uvicorn

from predictor.data import synthetic_prices
from server.app import create_app
from server.services import MarketService, NBAService
from sports.nba_data import synthetic_games


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("data")
    seeds = {}

    def loader(symbol):
        if symbol == "BADTICKER":
            raise ValueError("No data returned for 'BADTICKER'")
        seeds.setdefault(symbol, len(seeds) + 1)
        return synthetic_prices(n=900, seed=seeds[symbol])

    schedule = [{"game_id": "1", "home": "T01", "away": "T02", "status": "7:30 pm ET"},
                {"game_id": "2", "home": "T03", "away": "XXX", "status": "8:00 pm ET"}]
    market = MarketService(data_dir, price_loader=loader, model="logreg")
    nba = NBAService(data_dir, games_loader=lambda: synthetic_games(4, seed=2),
                     schedule_loader=lambda: schedule)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(create_app(market, nba), host="127.0.0.1", port=port,
                                           log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}/api"
    server.should_exit = True
    t.join(timeout=5)


def test_health(base):
    assert requests.get(f"{base}/health").json() == {"ok": True}


def test_signal(base):
    r = requests.get(f"{base}/signal/spy").json()
    assert r["symbol"] == "SPY"
    assert r["recommendation"] in {"BUY", "SELL", "HOLD"}
    assert 0 <= r["prob_up"] <= 1 and len(r["history"]) > 10


def test_bad_ticker_is_400(base):
    r = requests.get(f"{base}/signal/BADTICKER")
    assert r.status_code == 400 and "No data" in r.json()["error"]
    assert requests.get(f"{base}/signal/a$b").status_code == 400


def test_backtest(base):
    r = requests.get(f"{base}/backtest/SPY").json()
    assert {"strategy", "buy_and_hold", "equity", "benchmark", "classification"} <= set(r)
    assert r["equity"][0]["value"] == 1.0 and len(r["equity"]) <= 150


def test_watchlist_add_remove(base):
    items = requests.get(f"{base}/watchlist").json()["items"]
    assert [i["symbol"] for i in items][:2] == ["SPY", "AAPL"]
    syms = requests.post(f"{base}/watchlist", json={"symbol": "msft"}).json()["symbols"]
    assert "MSFT" in syms
    assert requests.post(f"{base}/watchlist", json={"symbol": "BADTICKER"}).status_code == 400
    syms = requests.delete(f"{base}/watchlist/MSFT").json()["symbols"]
    assert "MSFT" not in syms


def test_paper_trading(base):
    p = requests.post(f"{base}/portfolio/reset", json={"cash": 5000}).json()
    assert p["equity"] == 5000
    t = requests.post(f"{base}/portfolio/buy", json={"symbol": "AAPL", "amount": 1000}).json()
    assert t["side"] == "buy" and t["qty"] > 0
    p = requests.get(f"{base}/portfolio").json()
    assert p["cash"] == pytest.approx(4000) and p["positions"][0]["symbol"] == "AAPL"
    assert requests.post(f"{base}/portfolio/buy", json={"symbol": "AAPL", "amount": 0}).status_code == 400
    s = requests.post(f"{base}/portfolio/sell", json={"symbol": "AAPL"}).json()
    assert s["side"] == "sell" and "profit" in s
    assert requests.post(f"{base}/portfolio/sell", json={"symbol": "AAPL"}).status_code == 400
    auto = requests.post(f"{base}/portfolio/auto").json()
    assert len(auto["actions"]) == 5
    assert auto["portfolio"]["equity"] == pytest.approx(5000 - 1000 * 0.002, rel=0.05)


def test_nba(base):
    today = requests.get(f"{base}/nba/today").json()
    g = today["games"]
    assert 0 < g[0]["home_win_prob"] < 1 and "home_fair_odds" in g[0]
    assert "Unknown team" in g[1]["error"]  # unknown codes report an error, not a fake prediction
    m = requests.get(f"{base}/nba/predict", params={"home": "t05", "away": "t06"}).json()
    assert m["home"] == "T05"
    assert requests.get(f"{base}/nba/predict", params={"home": "ZZZ", "away": "T01"}).status_code == 400
    line = requests.get(f"{base}/nba/line", params={"prob": 0.6, "odds": 120}).json()
    assert line["value"] is True
    info = requests.get(f"{base}/nba/info").json()
    assert "evaluation" in info and len(info["ratings"]) == 16
