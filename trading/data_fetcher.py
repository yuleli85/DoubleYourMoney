"""数据检索模块：支持 A股(akshare) 和 美股(yfinance)，含重试"""
import logging
import time
import pandas as pd
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)
_MAX_RETRIES = 3
_RETRY_DELAY = 8


def _is_a_share(symbol: str) -> bool:
    """判断是否是 A 股代码（6位数字，沪深北）"""
    return symbol.isdigit() and len(symbol) == 6


def fetch_history(symbol: str, days: int = 365) -> pd.DataFrame:
    """
    拉取日线数据，自动识别 A 股 / 美股。
    返回含 Open/High/Low/Close/Volume 的 DataFrame，索引为日期。
    """
    if _is_a_share(symbol):
        return _fetch_a_share(symbol, days)
    else:
        return _fetch_us_share(symbol, days)


def _symbol_to_ak(symbol: str) -> str:
    """000001 → sz000001，600036 → sh600036，688xxx → sh688xxx，300xxx → sz300xxx"""
    if symbol.startswith("6"):
        return "sh" + symbol
    return "sz" + symbol


def _fetch_a_share(symbol: str, days: int) -> pd.DataFrame:
    import akshare as ak
    from datetime import datetime, timedelta
    end   = datetime.today()
    start = end - timedelta(days=days)
    last_exc = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            ak_sym = _symbol_to_ak(symbol)
            df = ak.stock_zh_a_daily(symbol=ak_sym, adjust="qfq")
            if df.empty:
                logger.warning("No data for A-share %s", symbol)
                return pd.DataFrame()
            df["date"] = pd.to_datetime(df["date"])
            df = df[df["date"] >= pd.Timestamp(start)]
            df = df.rename(columns={
                "open": "Open", "high": "High", "low": "Low",
                "close": "Close", "volume": "Volume",
            })
            df = df.set_index("date")[["Open", "High", "Low", "Close", "Volume"]]
            df.index.name = None
            df = df.sort_index()
            logger.info("A-share %s: %d rows fetched", symbol, len(df))
            return df
        except Exception as exc:
            last_exc = exc
            logger.warning("Attempt %d/%d failed for %s: %s", attempt, _MAX_RETRIES, symbol, exc)
            if attempt < _MAX_RETRIES:
                time.sleep(_RETRY_DELAY)
    raise last_exc


def _fetch_us_share(symbol: str, days: int) -> pd.DataFrame:
    import yfinance as yf
    end   = datetime.today()
    start = end - timedelta(days=days)
    last_exc = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            ticker = yf.Ticker(symbol)
            df = ticker.history(
                start=start.strftime("%Y-%m-%d"),
                end=end.strftime("%Y-%m-%d"),
                interval="1d", auto_adjust=True,
            )
            if df.empty:
                return pd.DataFrame()
            df.index = pd.to_datetime(df.index).tz_localize(None)
            df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
            logger.info("US %s: %d rows fetched", symbol, len(df))
            return df
        except Exception as exc:
            last_exc = exc
            logger.warning("Attempt %d/%d failed for %s: %s", attempt, _MAX_RETRIES, symbol, exc)
            if attempt < _MAX_RETRIES:
                time.sleep(_RETRY_DELAY)
    raise last_exc


def fetch_latest_price(symbol: str) -> float:
    df = fetch_history(symbol, days=5)
    if df.empty:
        raise ValueError(f"Cannot get latest price for {symbol}")
    return float(df["Close"].iloc[-1])


def get_stock_name(symbol: str) -> str:
    """获取 A 股股票名称"""
    if not _is_a_share(symbol):
        return symbol
    try:
        import akshare as ak
        # stock_zh_a_spot_em 是实时行情，包含名称，较稳定
        df = ak.stock_zh_a_spot_em()
        row = df[df["代码"] == symbol]
        if not row.empty:
            return row.iloc[0]["名称"]
    except Exception:
        pass
    return symbol
