"""Command-line interface.

  python -m predictor backtest AAPL BTC-USD --model gbm
  python -m predictor compare SPY QQQ BTC-USD ETH-USD
  python -m predictor live BTC-USD             # local paper account
  python -m predictor live AAPL --alpaca       # Alpaca paper account
  python -m predictor demo                     # offline, synthetic data
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from . import data
from .backtest import plot_result, run_backtest
from .features import make_dataset
from .model import MODELS, classification_report, walk_forward_predict
from .strategy import StrategyConfig


def _pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{x:+.1%}"


def _add_strategy_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("strategy")
    g.add_argument("--entry", type=float, default=0.55, help="buy when P(up) >= this (default 0.55)")
    g.add_argument("--exit", type=float, default=0.48, help="sell when P(up) < this (default 0.48)")
    g.add_argument("--stop-loss", type=float, default=0.05, help="e.g. 0.05 = 5%%; 0 disables")
    g.add_argument("--take-profit", type=float, default=0.0, help="e.g. 0.15 = 15%%; 0 disables")
    g.add_argument("--trailing-stop", type=float, default=0.08, help="e.g. 0.08 = 8%%; 0 disables")
    g.add_argument("--cooldown", type=int, default=3, help="bars to wait after a stop-out")
    g.add_argument("--no-trend-filter", action="store_true", help="allow entries below the 200-day average")
    p.add_argument("--model", choices=MODELS, default="gbm")
    p.add_argument("--max-train", type=int, default=None,
                   help="train on only the most recent N bars (default: all history)")


def _cfg(a) -> StrategyConfig:
    return StrategyConfig(
        entry_threshold=a.entry, exit_threshold=a.exit,
        stop_loss=a.stop_loss or None, take_profit=a.take_profit or None,
        trailing_stop=a.trailing_stop or None, cooldown=a.cooldown,
        trend_filter=not a.no_trend_filter,
    )


def _load(symbol: str, a) -> pd.DataFrame:
    if getattr(a, "csv", None):
        return data.load_csv(a.csv)
    return data.load_yahoo(symbol, start=a.start, end=a.end)


def backtest_symbol(symbol: str, prices: pd.DataFrame, a, out_dir: Path, verbose: bool = True) -> dict:
    X, y = make_dataset(prices)
    probs = walk_forward_predict(X, y, a.model, min_train=a.min_train,
                                 retrain_every=a.retrain_every, max_train=a.max_train)
    ppy = data.periods_per_year(symbol)
    res = run_backtest(prices, probs, _cfg(a), ppy, fee_bps=a.fee_bps, slippage_bps=a.slippage_bps)
    clf = classification_report(probs, y)

    out_dir.mkdir(parents=True, exist_ok=True)
    safe = symbol.replace("/", "_")
    chart = plot_result(res, symbol, str(out_dir / f"{safe}_backtest.png"))
    if len(res.trades):
        res.trades.to_csv(out_dir / f"{safe}_trades.csv", index=False)

    m, b = res.metrics, res.benchmark_metrics
    if verbose:
        start, end = probs.dropna().index[[0, -1]]
        print(f"\n=== {symbol} | {a.model} | out-of-sample {start.date()} to {end.date()} ===")
        print(f"Direction accuracy {clf['accuracy']:.1%} (always-up baseline {clf['base_rate']:.1%}), "
              f"AUC {clf['auc']:.3f}")
        print(f"{'':16}{'Strategy':>12}{'Buy & hold':>12}")
        for key, label in [("total_return", "Total return"), ("cagr", "CAGR"),
                           ("max_drawdown", "Max drawdown"), ("volatility", "Volatility")]:
            print(f"{label:16}{_pct(m[key]):>12}{_pct(b[key]):>12}")
        print(f"{'Sharpe':16}{m['sharpe']:>12.2f}{b['sharpe']:>12.2f}")
        print(f"Trades {m['trades']}, win rate {_pct(m['win_rate']).lstrip('+')}, "
              f"time in market {m['exposure']:.0%}, costs {m['fees_and_slippage_bps']:.0f} bps/side")
        if len(res.trades):
            reasons = res.trades["exit_reason"].value_counts().to_dict()
            print("Exit reasons:", ", ".join(f"{k} {v}" for k, v in reasons.items()))
        print(f"Chart: {chart}")

    return {
        "symbol": symbol, "model": a.model, "accuracy": clf["accuracy"], "auc": clf["auc"],
        "strat_cagr": m["cagr"], "bh_cagr": b["cagr"], "strat_sharpe": m["sharpe"],
        "bh_sharpe": b["sharpe"], "strat_maxdd": m["max_drawdown"], "bh_maxdd": b["max_drawdown"],
        "trades": m["trades"], "exposure": m["exposure"],
    }


def cmd_backtest(a) -> None:
    out = Path(a.out)
    for sym in a.symbols:
        backtest_symbol(sym, _load(sym, a), a, out)


def cmd_compare(a) -> None:
    rows = []
    for sym in a.symbols:
        prices = _load(sym, a)
        for model in a.models:
            a.model = model
            print(f"Running {sym} / {model} ...", file=sys.stderr)
            rows.append(backtest_symbol(sym, prices, a, Path(a.out), verbose=False))
    df = pd.DataFrame(rows)
    df.to_csv(Path(a.out) / "comparison.csv", index=False)
    show = df.copy()
    for c in ("accuracy", "strat_cagr", "bh_cagr", "strat_maxdd", "bh_maxdd", "exposure"):
        show[c] = show[c].map(lambda v: f"{v:.1%}")
    for c in ("auc", "strat_sharpe", "bh_sharpe"):
        show[c] = show[c].map(lambda v: f"{v:.2f}")
    print(show.to_string(index=False))
    print(f"\nSaved {Path(a.out) / 'comparison.csv'}")


def cmd_live(a) -> None:
    from .broker import AlpacaPaperBroker, LocalPaperBroker
    from .live import run_live_step

    state_dir = Path(a.state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    for sym in a.symbols:
        broker = (AlpacaPaperBroker() if a.alpaca else
                  LocalPaperBroker(state_dir / f"paper_{sym.replace('/', '_')}.json",
                                   a.cash, a.fee_bps + a.slippage_bps))
        prices = _load(sym, a)
        r = run_live_step(sym, prices, broker, _cfg(a), state_dir / "strategy_state.json",
                          a.model, a.max_train)
        print(json.dumps(r, indent=2))


def cmd_demo(a) -> None:
    print("Offline demo on synthetic prices (no internet needed).")
    prices = data.synthetic_prices(n=2000, seed=a.seed)
    backtest_symbol("SYNTHETIC", prices, a, Path(a.out))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="predictor", description="ML entry/exit signals for stocks and crypto")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, symbols=True):
        if symbols:
            sp.add_argument("symbols", nargs="+", help="tickers, e.g. AAPL SPY BTC-USD")
        sp.add_argument("--start", default="2015-01-01")
        sp.add_argument("--end", default=None)
        sp.add_argument("--csv", default=None, help="load prices from a CSV instead of Yahoo")
        sp.add_argument("--fee-bps", type=float, default=5.0)
        sp.add_argument("--slippage-bps", type=float, default=5.0)
        sp.add_argument("--min-train", type=int, default=504, help="bars before the first prediction")
        sp.add_argument("--retrain-every", type=int, default=21)
        sp.add_argument("--out", default="results")
        _add_strategy_args(sp)

    bt = sub.add_parser("backtest", help="walk-forward backtest with charts")
    common(bt)
    bt.set_defaults(func=cmd_backtest)

    cp = sub.add_parser("compare", help="compare models across tickers")
    common(cp)
    cp.add_argument("--models", nargs="+", choices=MODELS, default=list(MODELS))
    cp.set_defaults(func=cmd_compare)

    lv = sub.add_parser("live", help="one paper-trading step (run daily after the close)")
    common(lv)
    lv.add_argument("--alpaca", action="store_true", help="use Alpaca paper trading API")
    lv.add_argument("--cash", type=float, default=10_000.0, help="starting cash for the local paper account")
    lv.add_argument("--state-dir", default="state")
    lv.set_defaults(func=cmd_live)

    dm = sub.add_parser("demo", help="offline demo on synthetic data")
    common(dm, symbols=False)
    dm.add_argument("--seed", type=int, default=7)
    dm.set_defaults(func=cmd_demo)
    return p


def main(argv=None) -> None:
    a = build_parser().parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
