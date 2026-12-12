"""Scores and schedules from ESPN's free public scoreboard feed.

One format covers every sport, so the same code reads NFL, soccer, tennis and
UFC. Past results are cached to CSV in data/sports/<league>/, one file per
month, so each month of history is downloaded once.
"""

from __future__ import annotations

import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from .catalog import League

BASE = "https://site.api.espn.com/apis/site/v2/sports"
MATCH_COLUMNS = ["id", "date", "home", "away", "home_name", "away_name", "home_score", "away_score",
                 "result", "completed", "state", "status", "event"]


# ---------------------------------------------------------------- download
# ESPN accepts one day (20261211) or one month (202612) per request, not a range.

LIMIT = 1000  # ESPN's cap on games per request


def fetch(league: League, dates: str | None = None) -> dict:  # pragma: no cover
    """One scoreboard request. With no dates, ESPN returns the current slate."""
    import requests

    params = {**league.params, "limit": str(LIMIT)}
    if dates:
        params["dates"] = dates
    r = requests.get(f"{BASE}/{league.path}/scoreboard", params=params, timeout=30,
                     headers={"User-Agent": "Mozilla/5.0 market-predictor"})
    r.raise_for_status()
    return r.json()


def fetch_days(league: League, days: list[date], fetcher=None) -> list[dict]:  # pragma: no cover
    """One request per day, eight at a time."""
    from concurrent.futures import ThreadPoolExecutor

    fetcher = fetcher or fetch
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(lambda d: fetcher(league, f"{d:%Y%m%d}"), days))


def fetch_range(league: League, start: date, end: date) -> list[dict]:  # pragma: no cover
    """Every day from start to end (used for the upcoming schedule)."""
    return fetch_days(league, [start + timedelta(days=i) for i in range((end - start).days + 1)])


def fetch_month(league: League, year: int, month: int) -> list[dict]:  # pragma: no cover
    """A whole month in one request; busy leagues that hit the cap go day by day."""
    try:
        data = fetch(league, f"{year}{month:02d}")
    except Exception as exc:
        raise RuntimeError(f"Couldn't download {league.name} games from ESPN ({exc}).") from exc
    if len(data.get("events") or []) < LIMIT:
        return [data]
    first = date(year, month, 1)
    nxt = date(year + month // 12, month % 12 + 1, 1)
    days = [first + timedelta(days=i) for i in range((nxt - first).days) if first + timedelta(days=i) <= date.today()]
    return fetch_days(league, days)


# ---------------------------------------------------------------- parsing

def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _status(comp: dict, event: dict) -> tuple[bool, str, str]:
    st = (comp.get("status") or event.get("status") or {}).get("type", {})
    return bool(st.get("completed")), st.get("state", ""), st.get("shortDetail") or st.get("detail", "")


def _team_match(event: dict, comp: dict, league: League) -> dict | None:
    cs = comp.get("competitors") or []
    home = next((c for c in cs if c.get("homeAway") == "home"), None)
    away = next((c for c in cs if c.get("homeAway") == "away"), None)
    if not home or not away:
        return None
    th, ta = home.get("team") or {}, away.get("team") or {}
    completed, state, status = _status(comp, event)
    hs, as_ = _num(home.get("score")), _num(away.get("score"))
    result = ""
    if completed:
        if home.get("winner") and not away.get("winner"):
            result = "H"
        elif away.get("winner") and not home.get("winner"):
            result = "A"
        elif hs is not None and as_ is not None:
            result = "H" if hs > as_ else "A" if as_ > hs else "D"
        if result == "D" and not league.draws:
            result = ""  # a tie in a sport without draws: leave it out of the ratings
    return {
        "id": str(comp.get("id") or event.get("id")),
        "date": comp.get("date") or event.get("date"),
        "home": th.get("abbreviation") or th.get("shortDisplayName") or th.get("displayName"),
        "away": ta.get("abbreviation") or ta.get("shortDisplayName") or ta.get("displayName"),
        "home_name": th.get("displayName") or th.get("abbreviation"),
        "away_name": ta.get("displayName") or ta.get("abbreviation"),
        "home_score": hs, "away_score": as_,
        "result": result, "completed": completed, "state": state, "status": status,
        "event": event.get("shortName") or event.get("name", ""),
    }


def _duel_match(event: dict, comp: dict, title: str) -> dict | None:
    cs = sorted(comp.get("competitors") or [], key=lambda c: c.get("order", 0))
    if len(cs) != 2:
        return None
    names = []
    for c in cs:
        a = c.get("athlete") or {}
        if not a and c.get("roster"):  # doubles teams; skipped below
            return None
        names.append(a.get("displayName") or a.get("fullName"))
    if not all(names):
        return None
    completed, state, status = _status(comp, event)
    result = ""
    if completed:
        result = "H" if cs[0].get("winner") else "A" if cs[1].get("winner") else ""
    rnd = (comp.get("round") or {}).get("displayName") or (comp.get("type") or {}).get("abbreviation") or ""
    return {
        "id": str(comp.get("id")), "date": comp.get("date") or comp.get("startDate") or event.get("date"),
        "home": names[0], "away": names[1], "home_name": names[0], "away_name": names[1],
        "home_score": None, "away_score": None,
        "result": result, "completed": completed, "state": state, "status": status,
        "event": " · ".join(x for x in (title, rnd) if x),
    }


def parse_matches(data: dict, league: League) -> list[dict]:
    """Every head-to-head game or match in one scoreboard response."""
    out = []
    for ev in data.get("events") or []:
        title = ev.get("shortName") or ev.get("name", "")
        if league.kind == "team":
            for comp in ev.get("competitions") or []:
                m = _team_match(ev, comp, league)
                if m:
                    out.append(m)
            continue
        comps = list(ev.get("competitions") or [])
        for g in ev.get("groupings") or []:  # tennis: one grouping per draw
            label = ((g.get("grouping") or {}).get("displayName") or "")
            if "double" in label.lower() or "mixed" in label.lower():
                continue
            comps += g.get("competitions") or []
        for comp in comps:
            m = _duel_match(ev, comp, ev.get("name") or title)
            if m:
                out.append(m)
    return out


def parse_field(data: dict, top: int = 20) -> list[dict]:
    """Golf tournaments and races: the event plus its leaderboard."""
    events = []
    for ev in data.get("events") or []:
        comps = ev.get("competitions") or []
        if not comps:
            continue
        # Racing weekends list practice and qualifying too; prefer the race itself.
        comp = next((c for c in comps if "race" in str((c.get("type") or {}).get("abbreviation", "")).lower()),
                    None) or next((c for c in reversed(comps) if c.get("competitors")), comps[0])
        completed, state, status = _status(comp, ev)
        board = []
        for c in sorted(comp.get("competitors") or [], key=lambda c: c.get("order") or 999)[:top]:
            a = c.get("athlete") or {}
            board.append({"pos": c.get("order"), "name": a.get("displayName") or a.get("fullName", "?"),
                          "score": c.get("score") if isinstance(c.get("score"), (str, int, float)) else None,
                          "winner": bool(c.get("winner"))})
        events.append({
            "id": str(ev.get("id")), "name": ev.get("name", ""), "date": ev.get("date"),
            "end_date": ev.get("endDate"), "session": (comp.get("type") or {}).get("abbreviation", ""),
            "completed": completed, "state": state, "status": status, "leaderboard": board,
        })
    return events


def to_frame(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=MATCH_COLUMNS)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")
    df = df.dropna(subset=["date", "home", "away"]).drop_duplicates("id", keep="last")
    return df.sort_values(["date", "id"]).reset_index(drop=True)


# ---------------------------------------------------------------- history

def _months(start: date, end: date) -> list[tuple[int, int]]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def load_history(league: League, cache_dir: str | Path, today: date | None = None,
                 fetcher=fetch_month, max_age_hours: float = 1.0) -> pd.DataFrame:
    """Finished games over the last `history_days`, cached one CSV per month.
    Months that are over are never downloaded again."""
    today = today or date.today()
    folder = Path(cache_dir) / league.key
    folder.mkdir(parents=True, exist_ok=True)
    frames = []
    for y, m in _months(today - timedelta(days=league.history_days), today):
        path = folder / f"{y}{m:02d}.csv"
        month_end = date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)
        final = month_end < today - timedelta(days=2)
        fresh = path.exists() and (final or time.time() - path.stat().st_mtime < max_age_hours * 3600)
        if fresh:
            df = pd.read_csv(path, dtype={"id": str, "home": str, "away": str})
        else:
            rows = [g for data in fetcher(league, y, m) for g in parse_matches(data, league)]
            df = pd.DataFrame(rows, columns=MATCH_COLUMNS)
            df.to_csv(path, index=False)
        frames.append(df)
    games = to_frame(pd.concat(frames, ignore_index=True).to_dict("records")) if frames else to_frame([])
    if games.empty:
        return games
    games["completed"] = games["completed"].astype(str).str.lower().isin(["true", "1"])
    games["result"] = games["result"].fillna("").astype(str)
    return games[games["completed"] & games["result"].isin(["H", "A", "D"])].reset_index(drop=True)
