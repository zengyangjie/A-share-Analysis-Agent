import sqlite3
import sys

from .store import get_prices


def summarize(rows):
    if not rows:
        return "区间内没有匹配的行情"
    first, last = rows[0], rows[-1]
    sources = ", ".join(sorted({row["source"] for row in rows}))
    title = f"{first['symbol']} | {first['adjustment']} | {len(rows)} 条 | {sources}"
    if len(rows) == 1:
        return (
            f"{title}\n{first['trade_date']} 收盘 {first['close']:.2f} 元"
            "\n计算区间涨跌幅需要至少两个交易日"
        )
    change = last["close"] - first["close"]
    rate = change / first["close"]
    return (
        f"{title}\n"
        f"{first['trade_date']} → {last['trade_date']}\n"
        f"收盘 {first['close']:.2f} → {last['close']:.2f} 元\n"
        f"价差 {change:+.2f} 元 | 区间涨跌幅 {rate:+.2%}"
    )


def run_query(args):
    if len(args) != 4:
        return "用法示例  prices 000001.SZ 2026-03-02 2026-03-05 raw"
    try:
        return summarize(get_prices(*args))
    except (ValueError, OSError, sqlite3.Error) as exc:
        return f"查询失败，{exc}"


if __name__ == "__main__":
    print(run_query(sys.argv[1:]))
