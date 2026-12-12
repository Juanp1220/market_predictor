from server.alerts import AlertStore
from predictor.news import clean_news, sentiment, summarize


def sig(chg, rec, date="2026-12-11", price=100.0):
    return {"change_1d": chg, "recommendation": rec, "date": date, "price": price, "explanation": "why"}


def test_alert_rules(tmp_path):
    store = AlertStore(tmp_path / "alerts.json")
    store.set_rule("AAPL", move_pct=3)
    feed = {"AAPL": sig(0.01, "HOLD")}
    assert store.check(feed.get) == []                     # small move, first signal just remembered
    feed["AAPL"] = sig(0.035, "HOLD")
    [e] = store.check(feed.get)
    assert e["kind"] == "move" and "up 3.5%" in e["title"]
    assert store.check(feed.get) == []                     # same day: no repeat
    feed["AAPL"] = sig(-0.04, "BUY", date="2026-12-12")
    kinds = sorted(e["kind"] for e in store.check(feed.get))
    assert kinds == ["move", "signal"]
    assert "HOLD → BUY" in store.events()[-1]["title"]
    # saved to disk and reloaded
    again = AlertStore(tmp_path / "alerts.json")
    assert len(again.events()) == 3 and again.events(since=2)[0]["id"] == 3
    again.remove_rule("AAPL")
    assert again.check(feed.get) == []


def test_sentiment_and_summary():
    assert sentiment("Nvidia beats estimates, shares surge")[0] == "positive"
    assert sentiment("Apple shares fall after downgrade")[0] == "negative"
    assert sentiment("Tesla did not miss deliveries")[0] == "positive"
    assert sentiment("Microsoft to hold annual meeting")[0] == "neutral"
    items = clean_news([{"title": "A beats"}, {"title": "A beats"}, {"title": "B plunges"}, {"title": ""}])
    assert len(items) == 2 and summarize(items)["mood"] == "mixed"
    assert summarize([])["mood"] == "none"
