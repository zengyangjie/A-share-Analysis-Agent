import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DB_PATH = DATA_DIR / "tutorial.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_prices (
    symbol TEXT NOT NULL,
    trade_date TEXT NOT NULL,
    adjustment TEXT NOT NULL CHECK (adjustment IN ('raw', 'qfq')),
    open REAL NOT NULL CHECK (open > 0),
    high REAL NOT NULL CHECK (high > 0),
    low REAL NOT NULL CHECK (low > 0),
    close REAL NOT NULL CHECK (close > 0),
    volume INTEGER NOT NULL CHECK (volume >= 0),
    source TEXT NOT NULL CHECK (length(trim(source)) > 0),
    PRIMARY KEY (symbol, adjustment, trade_date),
    CHECK (low <= open AND open <= high),
    CHECK (low <= close AND close <= high)
)
"""


def init_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB_PATH)) as conn:
        with conn:
            conn.execute(SCHEMA)


UPSERT = """
INSERT INTO daily_prices
    (symbol, trade_date, adjustment, open, high, low, close, volume, source)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(symbol, adjustment, trade_date) DO UPDATE SET
    open = excluded.open,
    high = excluded.high,
    low = excluded.low,
    close = excluded.close,
    volume = excluded.volume,
    source = excluded.source
"""


def check_symbol(value):
    symbol = value.strip().upper()
    if not re.fullmatch(r"[0-9]{6}\.(SZ|SH|BJ)", symbol):
        raise ValueError("代码示例为 000001.SZ")
    return symbol


def check_date(value):
    value = value.strip()
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("日期请用 YYYY-MM-DD")
    return value


def check_adjustment(value):
    value = value.strip().lower()
    if value not in {"raw", "qfq"}:
        raise ValueError("复权口径请用 raw 或 qfq")
    return value


def upsert_prices(rows):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        with conn:
            conn.executemany(UPSERT, rows)
            count = conn.execute("SELECT COUNT(*) FROM daily_prices").fetchone()[0]
    return count


def get_prices(symbol, start, end, adjustment):
    symbol = check_symbol(symbol)
    start = check_date(start)
    end = check_date(end)
    adjustment = check_adjustment(adjustment)
    if start > end:
        raise ValueError("起始日应早于或等于结束日")
    if not DB_PATH.is_file():
        raise FileNotFoundError("请先运行行情导入命令")

    sql = """
        SELECT symbol, trade_date, adjustment, open, high, low, close, volume, source
        FROM daily_prices
        WHERE symbol = ? AND adjustment = ?
          AND trade_date BETWEEN ? AND ?
        ORDER BY trade_date ASC
    """
    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, (symbol, adjustment, start, end))
        return [dict(row) for row in rows]
