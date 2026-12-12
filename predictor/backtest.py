"""Backtester: replays the strategy bar by bar and reports performance against
buy-and-hold, after trading costs."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .strategy import PositionState, StrategyConfig, decide


@dataclass
class BacktestResult:
    equity: pd.Series          # strategy equity curve, starts at 1.0
    benchmark: pd.Series       # buy-and-hold equity curve, starts at 1.0
    positions: pd.Series       # 1 = invested over the next bar, 0 = cash
    trades: pd.DataFrame
    metrics: dict
    benchmark_metrics: dict


def performance_metrics(equity: pd.Series, periods_per_year: int) -> dict:
    rets = equity.pct_change().dropna()
    n = len(rets)
    if n == 0:
        return {}
    total = equity.iloc[-1] / equity.iloc[0] - 1
    years = n / periods_per_year
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1 if years > 0 else np.nan
    vol = rets.std() * np.sqrt(periods_per_year)
    sharpe = rets.mean() / rets.std() * np.sqrt(periods_per_year) if rets.std() > 0 else 0.0
    downside = rets[rets < 0].std()
    sortino = rets.mean() / downside * np.sqrt(periods_per_year) if downside and downside > 0 else 0.0
    drawdown = equity / equity.cummax() - 1
    max_dd = drawdown.min()
    calmar = cagr / abs(max_dd) if max_dd < 0 else np.nan
    return {
        "total_return": float(total),
        "cagr": float(cagr),
        "volatility": float(vol),
        "sharpe": float(sharpe),
        "sortino": float(sortino),
        "max_drawdown": float(max_dd),
        "calmar": float(calmar),
    }


def run_backtest(
    prices: pd.DataFrame,
    probs: pd.Series,
    cfg: StrategyConfig,
    periods_per_year: int = 252,
    fee_bps: float = 5.0,
    slippage_bps: float = 5.0,
) -> BacktestResult:
    """Simulate the strategy on the bars where `probs` is available.

    A decision made at the close of bar t sets the position held from t to t+1.
    Each buy or sell costs (fee_bps + slippage_bps) basis points of equity.
    """
    probs = probs.dropna()
    close = prices["Close"].reindex(probs.index)
    sma200 = prices["Close"].rolling(200).mean().reindex(probs.index)
    cost = (fee_bps + slippage_bps) / 10_000

    state = PositionState()
    pos = np.zeros(len(probs))
    trades, open_trade = [], None
    dates = probs.index

    for i, (date, p) in enumerate(probs.items()):
        price = float(close.iloc[i])
        above = bool(price > sma200.iloc[i]) if not np.isnan(sma200.iloc[i]) else True
        d = decide(state, float(p), price, cfg, above_trend=above)
        state = d.state
        if d.action == "buy":
            open_trade = {"entry_date": date, "entry_price": price}
        elif d.action == "sell" and open_trade is not None:
            trades.append({
                **open_trade, "exit_date": date, "exit_price": price, "exit_reason": d.reason,
                "bars_held": int(dates.get_loc(date) - dates.get_loc(open_trade["entry_date"])),
                "return": price / open_trade["entry_price"] * (1 - cost) ** 2 - 1,
            })
            open_trade = None
        pos[i] = 1.0 if state.in_position else 0.0

    if open_trade is not None:  # mark the open trade at the last price
        last = float(close.iloc[-1])
        trades.append({
            **open_trade, "exit_date": dates[-1], "exit_price": last, "exit_reason": "open",
            "bars_held": int(len(dates) - 1 - dates.get_loc(open_trade["entry_date"])),
            "return": last / open_trade["entry_price"] * (1 - cost) - 1,
        })

    positions = pd.Series(pos, index=dates, name="position")
    bar_ret = close.pct_change().shift(-1).fillna(0.0)        # return from t to t+1
    turnover = positions.diff().abs().fillna(positions.iloc[0])
    strat_ret = positions * bar_ret - turnover * cost
    # Returns realised over (t, t+1] belong to date t+1 on the equity curve.
    equity = (1 + strat_ret.shift(1).fillna(0.0)).cumprod().rename("strategy")
    benchmark = (close / close.iloc[0]).rename("buy_and_hold")

    trades_df = pd.DataFrame(trades)
    metrics = performance_metrics(equity, periods_per_year)
    metrics.update({
        "trades": int(len(trades_df)),
        "win_rate": float((trades_df["return"] > 0).mean()) if len(trades_df) else float("nan"),
        "avg_trade": float(trades_df["return"].mean()) if len(trades_df) else float("nan"),
        "exposure": float(positions.mean()),
        "fees_and_slippage_bps": fee_bps + slippage_bps,
    })
    return BacktestResult(equity, benchmark, positions, trades_df, metrics,
                          performance_metrics(benchmark, periods_per_year))


def plot_result(result: BacktestResult, symbol: str, path: str) -> str:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 1]})
    ax1.plot(result.benchmark.index, result.benchmark, label="Buy and hold", color="#9aa0a6", lw=1.5)
    ax1.plot(result.equity.index, result.equity, label="Strategy", color="#1a73e8", lw=1.8)
    ax1.set_yscale("log")
    ax1.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"${v:,.2f}"))
    ax1.yaxis.set_minor_formatter(plt.FuncFormatter(lambda v, _: f"${v:,.2f}"))
    ax1.set_ylabel("Growth of $1 (log scale)")
    ax1.set_title(f"{symbol}: walk-forward backtest (out-of-sample, after costs)")
    ax1.legend(frameon=False)
    ax1.grid(alpha=0.25)

    dd = result.equity / result.equity.cummax() - 1
    bdd = result.benchmark / result.benchmark.cummax() - 1
    ax2.fill_between(bdd.index, bdd, 0, color="#9aa0a6", alpha=0.35, label="Buy and hold")
    ax2.fill_between(dd.index, dd, 0, color="#1a73e8", alpha=0.45, label="Strategy")
    ax2.set_ylabel("Drawdown")
    ax2.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:.0%}"))
    ax2.grid(alpha=0.25)
    for side in ("top", "right"):
        ax1.spines[side].set_visible(False)
        ax2.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
