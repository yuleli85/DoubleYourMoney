"""
纯动量续接策略 (Pure Momentum Continuation)

核心洞察：
  高波动资产在强趋势日之后往往延续动量（隔夜效应+开盘续涨）

信号：
  昨日收益 > threshold% AND 量能放大 AND 短期趋势向上
  → 次日开盘买入，次日收盘/次次日开盘卖出

此策略专为「当日买，次日卖」的 T+1 框架设计。
"""
from __future__ import annotations
import pandas as pd
import numpy as np
from trading.indicators import add_indicators


def compute_signal(df: pd.DataFrame,
                   return_thresh: float = 0.008,
                   vol_mult: float = 1.2,
                   rsi_min: float = 40,
                   rsi_max: float = 70) -> pd.Series:
    """
    参数
    ----
    return_thresh : 昨日涨幅阈值（默认 0.8%）
    vol_mult      : 量能放大倍数（相对20日均量）
    rsi_min/max   : RSI 有效区间
    """
    df = add_indicators(df)
    signal = pd.Series("HOLD", index=df.index)

    close  = df["Close"]
    open_  = df["Open"]
    vol    = df["Volume"]
    rsi    = df["rsi14"]
    sma20  = df["sma20"]
    sma60  = df["sma60"]

    daily_ret = close.pct_change()
    avg_vol = vol.rolling(20).mean()

    # 强势上涨日
    strong_up = daily_ret > return_thresh

    # 量能确认
    vol_confirm = vol > avg_vol * vol_mult

    # 趋势支撑
    trend_up = (close > sma20) & (sma20 > sma60)

    # RSI 在合理区间（非超买）
    rsi_ok = (rsi >= rsi_min) & (rsi <= rsi_max)

    # 连续2日未出现大阴线（防止连续下跌中接刀）
    no_crash = daily_ret.rolling(2).min() > -0.02

    buy_cond = strong_up & vol_confirm & trend_up & rsi_ok & no_crash
    signal[buy_cond] = "BUY"

    return signal


def get_today_signal(df: pd.DataFrame) -> str:
    sig = compute_signal(df)
    return sig.iloc[-1]
