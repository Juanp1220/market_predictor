"""Technical-indicator features.

Every feature on row t uses only data available at the close of day t, so the
model never sees the future. The target on row t is whether the *next* day's
close is higher than today's.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def rsi(close: pd.Series, window: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / window, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / window, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Return a DataFrame of model features indexed like `df`."""
    close, high, low, vol = df["Close"], df["High"], df["Low"], df["Volume"]
    ret1 = np.log(close).diff()
    f = pd.DataFrame(index=df.index)

    # Momentum over several horizons
    for n in (1, 2, 5, 10, 21, 63):
        f[f"ret_{n}"] = np.log(close / close.shift(n))

    # Price relative to moving averages (trend)
    for n in (10, 20, 50, 200):
        f[f"dist_sma_{n}"] = close / close.rolling(n).mean() - 1
    f["sma_20_50"] = close.rolling(20).mean() / close.rolling(50).mean() - 1

    # Volatility and its regime
    f["vol_10"] = ret1.rolling(10).std()
    f["vol_21"] = ret1.rolling(21).std()
    f["vol_ratio"] = f["vol_10"] / ret1.rolling(63).std()

    # Oscillators
    f["rsi_14"] = rsi(close, 14) / 100
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    f["macd_hist"] = (macd - macd.ewm(span=9, adjust=False).mean()) / close

    # Bollinger %B
    mid = close.rolling(20).mean()
    sd = close.rolling(20).std()
    f["boll_pctb"] = (close - (mid - 2 * sd)) / (4 * sd)

    # Candle shape and range
    f["range"] = (high - low) / close
    f["close_loc"] = ((close - low) / (high - low)).replace([np.inf, -np.inf], np.nan)

    # Volume surprise
    f["vol_z"] = (vol - vol.rolling(20).mean()) / vol.rolling(20).std()

    # Drawdown from 63-day high
    f["drawdown_63"] = close / close.rolling(63).max() - 1

    return f.replace([np.inf, -np.inf], np.nan)


def build_target(df: pd.DataFrame) -> pd.Series:
    """1 if tomorrow's close > today's close, else 0. NaN on the last row."""
    fwd = df["Close"].shift(-1) / df["Close"] - 1
    target = (fwd > 0).astype(float)
    target[fwd.isna()] = np.nan
    return target


def make_dataset(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Features and target, dropping warm-up rows where indicators are undefined.

    The final row (today) is kept with a NaN target so it can be used for a live
    prediction; training code must drop NaN targets.
    """
    X = build_features(df)
    y = build_target(df)
    valid = X.notna().all(axis=1)
    return X[valid], y[valid]
