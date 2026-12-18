"""从本地 CSV 导入练习日线。先解析数据，再交给 store 统一写入。"""

import csv
import math

from .store import (
    DATA_DIR, check_adjustment, check_date, check_symbol, init_db, upsert_prices,
)


def parse_row(row):
    """把一条 CSV 记录转换为与 UPSERT 占位符同序的九个值。"""
    prices = [float(row[key]) for key in ("open", "high", "low", "close")]
    if not all(math.isfinite(value) for value in prices):
        raise ValueError("价格必须为有限数值")
    return (
        check_symbol(row["symbol"]),
        check_date(row["trade_date"]),
        check_adjustment(row["adjustment"]),
        *prices,
        int(row["volume"]),
        row["source"].strip(),
    )


def import_csv(path):
    """解析失败时标明记录位置。整批通过解析后才打开数据库写入。"""
    rows = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        # 表头占第一行，普通单行记录从第二行开始计数。
        for number, row in enumerate(reader, start=2):
            try:
                rows.append(parse_row(row))
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                raise ValueError(f"第 {number} 行解析失败，{exc}") from exc
    if not rows:
        raise ValueError("CSV 缺少数据行")
    init_db()
    return upsert_prices(rows)


if __name__ == "__main__":
    count = import_csv(DATA_DIR / "demo.csv")
    print(f"数据库共 {count} 条日线")
