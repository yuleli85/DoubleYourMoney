"""策略参数优化器：在历史数据上暴力搜索最优参数组合"""
from __future__ import annotations
import itertools
import logging
import pandas as pd
import numpy as np
from trading.indicators import add_indicators
from trading.backtest import run_backtest

logger = logging.getLogger(__name__)


def _build_signal(df: pd.DataFrame,
                  rsi_low: float, rsi_high: float,
                  use_macd: bool, use_bb: bool) -> pd.Series:
    df = add_indicators(df)
    signal = pd.Series("HOLD", index=df.index)
    close = df["Close"]
    rsi = df["rsi14"]
    macd = df["macd"]
    macd_sig = df["macd_signal"]
    macd_hist = df["macd_hist"]
    sma60 = df["sma60"]
    bb_mid = df["bb_mid"]

    uptrend = close > sma60
    rsi_dip = (rsi >= rsi_low) & (rsi <= rsi_high)
    macd_cross = (macd > macd_sig) & (macd.shift(1) <= macd_sig.shift(1))
    hist_turn  = (macd_hist > 0) & (macd_hist.shift(1) <= 0)
    near_lower = close <= bb_mid
    momentum_ok = close > close.rolling(3).mean()

    cond = uptrend & rsi_dip & momentum_ok
    if use_macd:
        cond = cond & (macd_cross | hist_turn)
    if use_bb:
        cond = cond & near_lower

    signal[cond] = "BUY"
    return signal


def optimize(df: pd.DataFrame) -> dict:
    """
    搜索最优参数，目标：最大化年化收益率（约束：最大回撤 > -40%）
    返回最优参数 dict 和回测结果。
    """
    rsi_lows  = [25, 30, 35, 40]
    rsi_highs = [45, 50, 55, 60]
    use_macds = [True, False]
    use_bbs   = [True, False]

    best = {"annual_return": -999}
    total = len(rsi_lows) * len(rsi_highs) * len(use_macds) * len(use_bbs)
    tested = 0

    for rsi_low, rsi_high, use_macd, use_bb in itertools.product(
            rsi_lows, rsi_highs, use_macds, use_bbs):
        if rsi_low >= rsi_high:
            continue
        tested += 1
        sig = _build_signal(df, rsi_low, rsi_high, use_macd, use_bb)
        try:
            res = run_backtest(df, initial_capital=100_000, signals=sig)
        except Exception as e:
            logger.debug("Skipping combo due to error: %s", e)
            continue

        if (res["max_drawdown"] > -40 and
                res["annual_return"] > best["annual_return"] and
                res["num_trades"] >= 5):
            best = res
            best["params"] = {
                "rsi_low": rsi_low, "rsi_high": rsi_high,
                "use_macd": use_macd, "use_bb": use_bb,
            }

    logger.info("Optimized over %d combos. Best annual=%.1f%%", tested,
                best.get("annual_return", 0))
    return best
