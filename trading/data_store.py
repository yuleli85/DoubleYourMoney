"""数据存储模块：将行情数据持久化到 SQLite"""
import sqlite3
import logging
import pandas as pd
from pathlib import Path

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "market.db"


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(str(DB_PATH))


def save_ohlcv(symbol: str, df: pd.DataFrame) -> None:
    """将 OHLCV DataFrame 写入 SQLite，重复日期自动覆盖"""
    if df.empty:
        return
    conn = _get_conn()
    try:
        records = df.reset_index().rename(columns={"index": "date", "Date": "date"})
        records["symbol"] = symbol
        records["date"] = records["date"].astype(str)
        # 用 INSERT OR REPLACE 实现去重覆盖
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ohlcv (
                symbol TEXT, date TEXT, Open REAL, High REAL,
                Low REAL, Close REAL, Volume INTEGER,
                PRIMARY KEY (symbol, date)
            )
        """)
        for _, row in records.iterrows():
            conn.execute(
                "INSERT OR REPLACE INTO ohlcv VALUES (?,?,?,?,?,?,?)",
                (row["symbol"], row["date"],
                 row.get("Open"), row.get("High"), row.get("Low"),
                 row.get("Close"), row.get("Volume"))
            )
        conn.commit()
        logger.info("Saved %d rows for %s", len(records), symbol)
    finally:
        conn.close()


def load_ohlcv(symbol: str) -> pd.DataFrame:
    """从 SQLite 读取指定标的的全量数据"""
    conn = _get_conn()
    try:
        if not _table_exists(conn):
            return pd.DataFrame()
        df = pd.read_sql(
            "SELECT * FROM ohlcv WHERE symbol=? ORDER BY date",
            conn, params=(symbol,)
        )
        if df.empty:
            return df
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date").drop(columns=["symbol"])
        return df
    finally:
        conn.close()


def _table_exists(conn: sqlite3.Connection) -> bool:
    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='ohlcv'"
    )
    return cur.fetchone() is not None
