#!/usr/bin/env python3
"""
主程序入口

用法：
  python main.py backtest --symbol QQQ --days 730
  python main.py signal  --symbol QQQ
  python main.py scan    --watchlist QQQ SPY AAPL TSLA NVDA BTC-USD ETH-USD
"""
from __future__ import annotations
import argparse
import sys
import pandas as pd

from trading.logger import setup_logging
from trading.data_fetcher import fetch_history
from trading.data_store import save_ohlcv, load_ohlcv
from trading.signal_generator import get_today_signal, compute_signal
from trading.backtest import run_backtest


def cmd_backtest(args: argparse.Namespace) -> None:
    print(f"\n=== 回测 {args.symbol}  过去 {args.days} 天 ===")
    df = fetch_history(args.symbol, days=args.days)
    save_ohlcv(args.symbol, df)
    result = run_backtest(df, initial_capital=args.capital, hold_days=args.hold_days)

    print(f"  交易次数   : {result['num_trades']}")
    print(f"  总收益率   : {result['total_return']}%")
    print(f"  年化收益率 : {result['annual_return']}%")
    print(f"  最大回撤   : {result['max_drawdown']}%")
    print(f"  胜率       : {result['win_rate']}%")
    print(f"  夏普比率   : {result['sharpe']}")

    if not result["trades"].empty:
        print("\n  最近 10 笔交易：")
        pd.set_option("display.float_format", "{:.4f}".format)
        print(result["trades"].tail(10).to_string(index=False))


def cmd_signal(args: argparse.Namespace) -> None:
    df = fetch_history(args.symbol, days=120)
    sig = get_today_signal(df)
    last_close = df["Close"].iloc[-1]
    last_date = df.index[-1].strftime("%Y-%m-%d")
    print(f"\n[{last_date}] {args.symbol}  收盘={last_close:.2f}  信号={sig}")
    if sig == "BUY":
        print("  ✓ 建议：今日收盘后准备，明日开盘买入")
    elif sig == "SELL":
        print("  ✗ 建议：今日收盘后或明日开盘卖出")
    else:
        print("  - 建议：持观望")


def cmd_scan(args: argparse.Namespace) -> None:
    print(f"\n{'标的':<12} {'最新价':>10} {'信号':>8} {'年化(2y)':>12}")
    print("-" * 46)
    for sym in args.watchlist:
        try:
            df = fetch_history(sym, days=730)
            sig = get_today_signal(df)
            price = df["Close"].iloc[-1]
            res = run_backtest(df)
            ann = res["annual_return"]
            flag = "★" if ann >= 100 else ""
            print(f"{sym:<12} {price:>10.2f} {sig:>8} {ann:>10.1f}% {flag}")
        except Exception as exc:
            print(f"{sym:<12} {'ERROR':>10} -- {exc}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="DoubleYourMoney 自动交易策略")
    sub = parser.add_subparsers(dest="cmd")

    bt = sub.add_parser("backtest", help="对指定标的进行回测")
    bt.add_argument("--symbol", default="QQQ")
    bt.add_argument("--days", type=int, default=730)
    bt.add_argument("--capital", type=float, default=100_000)
    bt.add_argument("--hold-days", type=int, default=3, dest="hold_days",
                    help="持仓天数，默认3日（T+N出场）")

    sg = sub.add_parser("signal", help="查看今日交易信号")
    sg.add_argument("--symbol", default="QQQ")

    sc = sub.add_parser("scan", help="批量扫描自选标的")
    sc.add_argument("--watchlist", nargs="+",
                    default=["QQQ", "SPY", "AAPL", "TSLA", "NVDA", "BTC-USD", "ETH-USD"])
    return parser


def main() -> None:
    setup_logging()
    parser = build_parser()
    args = parser.parse_args()
    if args.cmd == "backtest":
        cmd_backtest(args)
    elif args.cmd == "signal":
        cmd_signal(args)
    elif args.cmd == "scan":
        cmd_scan(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
