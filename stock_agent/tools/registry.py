"""登记可调用的工具，校验模型给出的参数，把本地结果转换为 JSON 兼容数据。"""

import json
import sqlite3

from ..market.query import format_stats, price_stats
from ..market.store import get_prices, normalize_query

MAX_CLOSES = 60

PRICE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_prices",
        "description": (
            "读取本地模拟日线，返回实际日期、收盘价（元）与区间摘要。"
            "需要股票代码、起止日和复权口径，缺少时先询问用户。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "含交易所后缀，例如 000001.SZ"},
                "start": {"type": "string", "description": "起始日 YYYY-MM-DD，含当天"},
                "end": {"type": "string", "description": "结束日 YYYY-MM-DD，含当天"},
                "adjustment": {
                    "type": "string",
                    "enum": ["raw", "qfq"],
                    "description": "raw 不复权，qfq 前复权",
                },
            },
            "required": ["symbol", "start", "end", "adjustment"],
            "additionalProperties": False,
        },
    },
}


def price_result(**kwargs):
    """先计算完整区间统计，再限制回传的收盘明细条数。"""
    rows = get_prices(**kwargs)
    stats = price_stats(rows)
    summary = format_stats(stats)
    omitted = max(0, len(rows) - MAX_CLOSES)
    if omitted:
        summary += f"\n按全区间计算，明细仅列最近 {MAX_CLOSES} 条，省略 {omitted} 条。"
    return {
        **stats,
        "summary": summary,
        "closes": [[row["trade_date"], row["close"]] for row in rows[-MAX_CLOSES:]],
        "omitted": omitted,
    }


# 注册表在本地保留函数引用，模型请求只携带 TOOLS 中的描述。
REGISTRY = {
    PRICE_SCHEMA["function"]["name"]: (PRICE_SCHEMA, price_result),
}
TOOLS = [schema for schema, handler in REGISTRY.values()]


def prepare(name, arguments):
    """只校验和规范化参数，供单次调用和批量预检共用。"""
    if not isinstance(name, str) or name not in REGISTRY:
        raise ValueError("未知工具")
    schema, _ = REGISTRY[name]
    if not isinstance(arguments, str):
        raise ValueError("参数应为 JSON 字符串")
    try:
        params = json.loads(arguments)
    except json.JSONDecodeError as exc:
        raise ValueError("参数应为 JSON 字符串") from exc

    # 当前工具的所有字段都是必填字符串，代码、日期和复权口径由 store 再校验。
    required = schema["function"]["parameters"]["required"]
    if not isinstance(params, dict) or set(params) != set(required):
        raise ValueError("需要且仅接受 " + ", ".join(required))
    if not all(isinstance(v, str) and v.strip() for v in params.values()):
        raise ValueError("各参数应为非空字符串")
    return normalize_query(**params)


def invoke(name, arguments):
    """执行已登记工具，区分正常空结果与参数或执行错误。"""
    try:
        params = prepare(name, arguments)
        _, handler = REGISTRY[name]
        data = handler(**params)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    except (OSError, sqlite3.Error):
        return {"ok": False, "error": "行情库读取失败，请检查导入状态"}
    return {"ok": True, "data": data}
