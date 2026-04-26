"""单元测试"""
import sys
import os
import pandas as pd
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from trading.indicators import sma, rsi, macd, bollinger_bands, add_indicators
from trading.signal_generator import compute_signal
from trading.backtest import run_backtest


def _make_df(n: int = 200) -> pd.DataFrame:
    np.random.seed(42)
    dates = pd.date_range("2022-01-01", periods=n, freq="B")
    close = 100 + np.cumsum(np.random.randn(n) * 0.5)
    close = np.maximum(close, 1)
    df = pd.DataFrame({
        "Open":   close * (1 - 0.002),
        "High":   close * 1.005,
        "Low":    close * 0.995,
        "Close":  close,
        "Volume": np.random.randint(1_000_000, 10_000_000, n),
    }, index=dates)
    return df


class TestIndicators:
    def test_sma_length(self):
        s = pd.Series(range(100), dtype=float)
        result = sma(s, 20)
        assert len(result) == 100
        assert pd.isna(result.iloc[0])
        assert not pd.isna(result.iloc[19])

    def test_rsi_range(self):
        df = _make_df()
        r = rsi(df["Close"])
        valid = r.dropna()
        assert (valid >= 0).all() and (valid <= 100).all()

    def test_macd_returns_three_series(self):
        df = _make_df()
        m, sig, hist = macd(df["Close"])
        assert len(m) == len(df)
        assert (hist == m - sig).all()

    def test_bollinger_upper_gt_lower(self):
        df = _make_df()
        upper, mid, lower = bollinger_bands(df["Close"])
        valid = upper.dropna().index
        assert (upper[valid] >= mid[valid]).all()
        assert (mid[valid] >= lower[valid]).all()

    def test_add_indicators_columns(self):
        df = _make_df()
        out = add_indicators(df)
        for col in ["sma20", "sma60", "rsi14", "macd", "macd_signal",
                    "bb_upper", "bb_mid", "bb_lower"]:
            assert col in out.columns


class TestSignal:
    def test_signal_values(self):
        df = _make_df()
        sig = compute_signal(df)
        assert set(sig.unique()).issubset({"BUY", "SELL", "HOLD"})

    def test_signal_length(self):
        df = _make_df()
        sig = compute_signal(df)
        assert len(sig) == len(df)


class TestBacktest:
    def test_backtest_returns_dict(self):
        df = _make_df()
        result = run_backtest(df, initial_capital=10_000)
        assert "total_return" in result
        assert "annual_return" in result
        assert "max_drawdown" in result
        assert "win_rate" in result
        assert "sharpe" in result

    def test_equity_curve_positive(self):
        df = _make_df()
        result = run_backtest(df, initial_capital=10_000)
        assert result["equity_curve"].iloc[0] > 0

    def test_num_trades_nonneg(self):
        df = _make_df()
        result = run_backtest(df)
        assert result["num_trades"] >= 0
