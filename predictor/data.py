"""Price data loading: Yahoo Finance, CSV files, or synthetic data for tests."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OHLCV = ["Open", "High", "Low", "Close", "Volume"]


def is_crypto(symbol: str) -> bool:
    """Yahoo crypto tickers look like BTC-USD, ETH-USD."""
    return symbol.upper().endswith(("-USD", "-USDT", "-EUR"))


def periods_per_year(symbol: str) -> int:
    """Crypto trades every day; stocks trade ~252 days a year."""
    return 365 if is_crypto(symbol) else 252


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):  # newer yfinance returns (field, ticker)
        df.columns = df.columns.get_level_values(0)
    missing = [c for c in OHLCV if c not in df.columns]
    if missing:
        raise ValueError(f"Price data is missing columns: {missing}")
    df = df[OHLCV].copy()
    df.index = pd.to_datetime(df.index)
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    df = df.sort_index()
    df = df[~df.index.duplicated(keep="last")]
    df = df.dropna(subset=["Close"])
    df = df[df["Close"] > 0]
    return df.astype(float)


def load_yahoo(symbol: str, start: str = "2015-01-01", end: str | None = None) -> pd.DataFrame:
    """Download daily OHLCV bars (split/dividend adjusted) from Yahoo Finance."""
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ImportError("yfinance is not installed. Run: pip install -r requirements.txt") from exc

    df = yf.download(symbol, start=start, end=end, auto_adjust=True, progress=False)
    if df is None or df.empty:
        raise ValueError(f"No data returned for {symbol!r}. Check the ticker and your connection.")
    return _clean(df)


def load_csv(path: str | Path) -> pd.DataFrame:
    """Load a CSV with a Date column plus Open, High, Low, Close, Volume."""
    df = pd.read_csv(path)
    date_col = next((c for c in df.columns if c.lower() in ("date", "datetime", "timestamp")), None)
    if date_col is None:
        raise ValueError("CSV needs a Date column.")
    df = df.set_index(date_col)
    df.columns = [c.capitalize() for c in df.columns]
    return _clean(df)


def synthetic_prices(n: int = 1500, seed: int = 0, start: str = "2018-01-01") -> pd.DataFrame:
    """Random-walk prices with slowly switching bull/bear regimes.

    Used only for tests and the offline demo. It has a little trend persistence so
    a model has *something* to find, unlike a pure random walk.
    """
    rng = np.random.default_rng(seed)
    regime = np.zeros(n)
    state = 1.0
    for i in range(n):
        if rng.random() < 0.01:
            state = -state
        regime[i] = state
    drift = 0.0006 * regime
    vol = np.where(regime > 0, 0.012, 0.02)
    rets = drift + vol * rng.standard_normal(n)
    close = 100 * np.exp(np.cumsum(rets))
    open_ = close * np.exp(0.002 * rng.standard_normal(n))
    high = np.maximum(open_, close) * (1 + np.abs(0.005 * rng.standard_normal(n)))
    low = np.minimum(open_, close) * (1 - np.abs(0.005 * rng.standard_normal(n)))
    volume = rng.integers(1_000_000, 5_000_000, n).astype(float)
    idx = pd.bdate_range(start=start, periods=n)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume}, index=idx
    )


SEARCH_TYPES = {"EQUITY": "Stock", "ETF": "ETF", "CRYPTOCURRENCY": "Crypto", "INDEX": "Index",
                "MUTUALFUND": "Fund"}


def clean_search_results(quotes: list[dict], limit: int = 8) -> list[dict]:
    """Keep the kinds of things the app can analyze, in a simple shape."""
    out, seen = [], set()
    for q in quotes:
        sym, kind = q.get("symbol"), SEARCH_TYPES.get(str(q.get("quoteType", "")).upper())
        if not sym or not kind or sym in seen:
            continue
        seen.add(sym)
        out.append({"symbol": sym, "name": q.get("longname") or q.get("shortname") or sym,
                    "type": kind, "exchange": q.get("exchDisp") or q.get("exchange") or ""})
        if len(out) >= limit:
            break
    return out


def search_symbols(query: str, limit: int = 8) -> list[dict]:
    """Find tickers by company name or ticker, e.g. 'apple' -> AAPL, 'bitcoin' -> BTC-USD."""
    try:
        import yfinance as yf
    except ImportError as exc:  # pragma: no cover - depends on environment
        raise ImportError("yfinance is not installed. Run: pip install -r requirements.txt") from exc
    quotes = yf.Search(query, max_results=limit * 2, news_count=0).quotes
    return clean_search_results(quotes, limit)
