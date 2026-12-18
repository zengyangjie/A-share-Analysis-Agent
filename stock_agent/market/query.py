"""把结构化行情转为区间摘要，供终端和工具适配函数共用。"""

import sqlite3
import sys

from .store import get_prices


def price_stats(rows):
    """先对完整区间计算。rate 是小数比例，样本不足时为 None。"""
    stats = {
        "count": len(rows),
        "sources": sorted({row["source"] for row in rows}),
        "change": None,
        "rate": None,
    }
    if rows:
        first, last = rows[0], rows[-1]
        stats.update(
            symbol=first["symbol"], adjustment=first["adjustment"],
            start=first["trade_date"], end=last["trade_date"],
            first_close=first["close"], last_close=last["close"],
        )
        if len(rows) >= 2:
            stats["change"] = last["close"] - first["close"]
            stats["rate"] = stats["change"] / first["close"]
    return stats


def format_stats(stats):
    """本地查询与工具问答共用同一套数值展示规则。"""
    count = stats["count"]
    if not count:
        return "区间内没有匹配的行情"
    sources = ", ".join(stats["sources"])
    title = f"{stats['symbol']} | {stats['adjustment']} | {count} 条 | {sources}"
    if count == 1:
        return (
            f"{title}\n{stats['start']} 收盘 {stats['first_close']:.2f} 元"
            "\n计算区间涨跌幅需要至少两个交易日"
        )
    return (
        f"{title}\n"
        f"{stats['start']} → {stats['end']}\n"
        f"收盘 {stats['first_close']:.2f} → {stats['last_close']:.2f} 元\n"
        f"价差 {stats['change']:+.2f} 元 | 区间涨跌幅 {stats['rate']:+.2%}"
    )


def summarize(rows):
    return format_stats(price_stats(rows))


def run_query(args):
    """把四个命令行参数交给行情库，将预期错误转成可显示的提示。"""
    if len(args) != 4:
        return "用法示例  prices 000001.SZ 2026-03-02 2026-03-05 raw"
    try:
        return summarize(get_prices(*args))
    except (ValueError, OSError, sqlite3.Error) as exc:
        return f"查询失败，{exc}"


if __name__ == "__main__":
    print(run_query(sys.argv[1:]))
