"""练习行情库的读写边界。导入走批量更新，查询使用独立的只读连接。"""

import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DB_PATH = DATA_DIR / "tutorial.sqlite3"

# 同一交易日可同时保存 raw 和 qfq。source 是可更新字段，同键只保留一版。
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
    """为首次导入创建目录和表。已有表的结构变更需要单独迁移。"""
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
    """保留代码前导零并统一交易所后缀，只检查格式。"""
    symbol = value.strip().upper()
    if not re.fullmatch(r"[0-9]{6}\.(SZ|SH|BJ)", symbol):
        raise ValueError("代码示例为 000001.SZ")
    return symbol


def check_date(value):
    """校验真实日历日期，统一为能按文本顺序比较的 YYYY-MM-DD。"""
    value = value.strip()
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("日期请用 YYYY-MM-DD")
    return value


def check_adjustment(value):
    """规范化复权口径。raw 表示不复权，qfq 表示前复权。"""
    value = value.strip().lower()
    if value not in {"raw", "qfq"}:
        raise ValueError("复权口径请用 raw 或 qfq")
    return value


def upsert_prices(rows):
    """在同一事务中写入整批记录，返回完成后全表的总行数。"""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        # 内层上下文负责提交或回滚，外层 closing 负责释放连接。
        with conn:
            conn.executemany(UPSERT, rows)
            count = conn.execute("SELECT COUNT(*) FROM daily_prices").fetchone()[0]
    return count


def normalize_query(symbol, start, end, adjustment):
    """在读库前统一参数，为批量预检和相同查询去重提供一致的键。"""
    symbol = check_symbol(symbol)
    start = check_date(start)
    end = check_date(end)
    adjustment = check_adjustment(adjustment)
    if start > end:
        raise ValueError("起始日应早于或等于结束日")
    return dict(symbol=symbol, start=start, end=end, adjustment=adjustment)


def get_prices(symbol, start, end, adjustment):
    """按单一股票与复权口径读取闭区间日线，按日期升序返回字典列表。"""
    params = normalize_query(symbol, start, end, adjustment)
    if not DB_PATH.is_file():
        raise FileNotFoundError("请先运行行情导入命令")

    sql = """
        SELECT symbol, trade_date, adjustment, open, high, low, close, volume, source
        FROM daily_prices
        WHERE symbol = :symbol AND adjustment = :adjustment
          AND trade_date BETWEEN :start AND :end
        ORDER BY trade_date ASC
    """
    # 使用 URI 只读模式，避免查询路径意外创建空库。
    with closing(sqlite3.connect(DB_PATH.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params)
        return [dict(row) for row in rows]
