"""
回测引擎

策略：当日收到 BUY 信号 → 次日开盘买入，持仓一日后次日开盘卖出。
手续费：双向各 0.1%（可配置）。
"""
from __future__ import annotations
import logging
import pandas as pd
from trading.signal_generator import compute_signal

logger = logging.getLogger(__name__)


def run_backtest(df: pd.DataFrame,
                 initial_capital: float = 100_000.0,
                 commission: float = 0.001,
                 signals: pd.Series | None = None,
                 hold_days: int = 1) -> dict:
    """
    执行回测，返回统计结果字典。

    Parameters
    ----------
    df              : OHLCV DataFrame
    initial_capital : 初始资金（元）
    commission      : 单边手续费率

    Returns
    -------
    dict 包含：
        trades        - 每笔交易明细 DataFrame
        equity_curve  - 每日权益曲线 Series
        total_return  - 总收益率
        annual_return - 年化收益率
        max_drawdown  - 最大回撤
        win_rate      - 胜率
        sharpe        - 夏普比率（无风险利率 3%）
    """
    signals = compute_signal(df) if signals is None else signals
    cash = initial_capital
    position = 0.0
    equity = []
    trades = []

    prices = df["Open"].values
    closes = df["Close"].values
    dates = df.index
    n = len(df)

    in_position = False
    buy_price = 0.0
    buy_date = None
    hold_counter = 0   # 已持仓天数

    for i in range(1, n):
        prev_signal = signals.iloc[i - 1]
        open_price = prices[i]
        date = dates[i]

        # 持仓满 hold_days 天后强制卖出
        if in_position:
            hold_counter += 1
            if hold_counter >= hold_days:
                sell_price = open_price * (1 - commission)
                pnl = (sell_price - buy_price) * position
                cash += sell_price * position
                trades.append({
                    "buy_date": buy_date,
                    "sell_date": date,
                    "buy_price": round(buy_price, 4),
                    "sell_price": round(sell_price, 4),
                    "shares": round(position, 4),
                    "pnl": round(pnl, 2),
                    "return_pct": round((sell_price / buy_price - 1) * 100, 3),
                    "hold_days": hold_counter,
                })
                in_position = False
                position = 0.0
                hold_counter = 0

        # 前一日 BUY 信号 → 今日开盘买入（不在持仓中）
        if prev_signal == "BUY" and not in_position and cash > 0:
            buy_price = open_price * (1 + commission)
            shares = (cash * 0.95) / buy_price
            position = shares
            cash -= buy_price * shares
            in_position = True
            buy_date = date
            hold_counter = 0

        total_equity = cash + position * closes[i]
        equity.append({"date": date, "equity": total_equity})

    equity_df = pd.DataFrame(equity).set_index("date")["equity"]
    trades_df = pd.DataFrame(trades)

    total_return = (equity_df.iloc[-1] / initial_capital - 1) if len(equity_df) else 0
    days = (df.index[-1] - df.index[0]).days or 1
    annual_return = (1 + total_return) ** (365 / days) - 1

    rolling_max = equity_df.cummax()
    drawdown = (equity_df - rolling_max) / rolling_max
    max_drawdown = drawdown.min()

    win_rate = 0.0
    if not trades_df.empty:
        win_rate = (trades_df["pnl"] > 0).mean()

    daily_ret = equity_df.pct_change().dropna()
    sharpe = 0.0
    if daily_ret.std() > 0:
        sharpe = (daily_ret.mean() - 0.03 / 252) / daily_ret.std() * (252 ** 0.5)

    result = {
        "trades": trades_df,
        "equity_curve": equity_df,
        "total_return": round(total_return * 100, 2),
        "annual_return": round(annual_return * 100, 2),
        "max_drawdown": round(max_drawdown * 100, 2),
        "win_rate": round(win_rate * 100, 2),
        "sharpe": round(sharpe, 3),
        "num_trades": len(trades_df),
    }
    logger.info(
        "Backtest done | annual=%.1f%% | maxDD=%.1f%% | winRate=%.1f%% | trades=%d",
        annual_return * 100, max_drawdown * 100, win_rate * 100, len(trades_df)
    )
    return result
