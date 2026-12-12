"""Recent headlines for a ticker, each tagged positive, negative, or neutral.

The sentiment is a simple word count against a finance word list: words like
"beats", "upgrade", "surge" push it positive; "miss", "downgrade", "lawsuit"
push it negative. It's transparent and fast, and right most of the time on
headlines, but it can't read sarcasm or context.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

POSITIVE = {
    "beat", "beats", "beating", "surge", "surges", "surged", "soar", "soars", "soared", "jump", "jumps",
    "jumped", "rally", "rallies", "rallied", "gain", "gains", "gained", "rise", "rises", "rose", "climb",
    "climbs", "climbed", "record", "high", "highs", "upgrade", "upgrades", "upgraded", "outperform",
    "bullish", "strong", "stronger", "growth", "grow", "grows", "profit", "profits", "profitable",
    "boost", "boosts", "boosted", "raise", "raises", "raised", "tops", "topped", "exceed", "exceeds",
    "exceeded", "wins", "win", "won", "approval", "approved", "launch", "launches", "partnership",
    "deal", "breakthrough", "rebound", "rebounds", "recover", "recovers", "optimism", "optimistic",
    "upbeat", "dividend", "buyback", "expands", "expansion", "momentum", "best", "positive",
}
NEGATIVE = {
    "miss", "misses", "missed", "fall", "falls", "fell", "drop", "drops", "dropped", "plunge", "plunges",
    "plunged", "sink", "sinks", "sank", "slide", "slides", "slid", "tumble", "tumbles", "tumbled",
    "crash", "crashes", "crashed", "low", "lows", "downgrade", "downgrades", "downgraded", "underperform",
    "bearish", "weak", "weaker", "loss", "losses", "lose", "loses", "cut", "cuts", "lower",
    "lowers", "lowered", "warn", "warns", "warning", "lawsuit", "sue", "sues", "sued", "probe",
    "investigation", "recall", "recalls", "layoffs", "layoff", "fraud", "fined", "decline",
    "declines", "declined", "slump", "slumps", "concern", "concerns", "fears", "fear",
    "delay", "delays", "delayed", "bankruptcy", "default", "halt", "halts", "worst", "negative", "selloff",
    "sell-off", "volatile", "uncertainty", "tariff", "tariffs",
}
NEGATORS = {"not", "no", "never", "fails", "fail", "failed", "without"}

_WORD = re.compile(r"[a-z][a-z\-']*")


def sentiment(text: str) -> tuple[str, float]:
    """('positive' | 'negative' | 'neutral', score from -1 to 1)."""
    words = _WORD.findall((text or "").lower())
    score = 0
    for i, w in enumerate(words):
        s = 1 if w in POSITIVE else -1 if w in NEGATIVE else 0
        if s and i and words[i - 1] in NEGATORS:
            s = -s
        score += s
    hits = sum(1 for w in words if w in POSITIVE or w in NEGATIVE)
    norm = score / hits if hits else 0.0
    label = "positive" if score > 0 else "negative" if score < 0 else "neutral"
    return label, round(norm, 2)


def _publisher(p) -> str:
    if isinstance(p, dict):
        return p.get("displayName") or p.get("name") or ""
    return p or ""


def _url(u) -> str | None:
    if isinstance(u, dict):
        return u.get("url")
    return u or None


def clean_news(items: list[dict], limit: int = 8) -> list[dict]:
    """Yahoo news items (old flat format or the newer {"content": {...}}) in one simple shape."""
    out, seen = [], set()
    for raw in items or []:
        c = raw.get("content") if isinstance(raw.get("content"), dict) else raw
        title = (c.get("title") or "").strip()
        if not title or title in seen:
            continue
        seen.add(title)
        url = _url(c.get("clickThroughUrl")) or _url(c.get("canonicalUrl")) or c.get("link")
        when = c.get("pubDate") or c.get("displayTime")
        if not when and c.get("providerPublishTime"):
            when = datetime.fromtimestamp(int(c["providerPublishTime"]), timezone.utc).isoformat()
        summary = (c.get("summary") or c.get("description") or "").strip()
        label, score = sentiment(f"{title}. {summary[:300]}")
        out.append({"title": title, "summary": summary[:280], "url": url,
                    "publisher": _publisher(c.get("provider") or c.get("publisher")),
                    "published": when, "sentiment": label, "score": score})
        if len(out) >= limit:
            break
    return out


def summarize(news: list[dict]) -> dict:
    counts = {k: sum(1 for n in news if n["sentiment"] == k) for k in ("positive", "negative", "neutral")}
    if not news:
        mood = "none"
    elif counts["positive"] > counts["negative"]:
        mood = "positive"
    elif counts["negative"] > counts["positive"]:
        mood = "negative"
    else:
        mood = "mixed"
    return {"counts": counts, "mood": mood}


def fetch_news(symbol: str, limit: int = 8) -> list[dict]:  # pragma: no cover - network
    try:
        import yfinance as yf
    except ImportError as exc:
        raise ImportError("yfinance is not installed. Run: pip install -r requirements.txt") from exc
    t = yf.Ticker(symbol)
    items = t.get_news(count=limit * 2) if hasattr(t, "get_news") else t.news
    return clean_news(items, limit)
