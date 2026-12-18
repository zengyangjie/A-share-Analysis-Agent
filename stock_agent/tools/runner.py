"""编排单轮工具问答。模型决定查询和展示方式，行情数值由本地计算。"""

import json
import re

from .registry import TOOLS, invoke, prepare

MAX_CALLS = 4
PROMPT = (
    "你是股票研究教学助手。查询具体行情必须使用 get_prices。"
    "若代码、起止日期或复权方式不完整，先追问，禁止猜测。"
    "一般概念用文字直接解释，不给出具体行情数字。工具数据来自虚构练习库。"
    "只有收到 role=tool 的消息后才选择输出格式。用户要求逐日明细则仅回复 daily，"
    "否则仅回复 summary。程序负责填写全部行情数值。"
)


def answer_text(message):
    """取出非空正文。仅在模型没有请求工具时使用。"""
    text = message.get("content")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("模型缺少最终回答")
    return text.strip()


def direct_answer(question, message):
    """没有查询记录时保留概念解释，对具体行情请求或疑似报价要求补查。"""
    text = answer_text(message)
    looks_like_quote = re.search(
        r"\d{6}|股价|收盘|开盘|涨了|跌了|多少钱|行情|报价|(?:查|今天|昨日|最近).*涨跌?幅",
        question,
    )
    has_numbers = re.search(r"\d|[%％]|百分之|[零〇一二三四五六七八九十百千万亿两点]+(?:元|块|成|个点)", text)
    if looks_like_quote or has_numbers:
        return "行情待查询。请提供完整股票代码、起止日期和复权口径，或使用 prices 核对。"
    return text


def prepare_batch(calls):
    """先检查整批调用，再允许执行。规范化参数用于同批去重。"""
    if not isinstance(calls, list) or len(calls) > MAX_CALLS:
        raise ValueError(f"每批最多允许 {MAX_CALLS} 次工具请求")
    batch = []
    seen = set()
    for call in calls:
        if not isinstance(call, dict) or call.get("type", "function") != "function":
            raise ValueError("工具请求结构异常")
        call_id = call.get("id")
        if not isinstance(call_id, str) or not call_id.strip() or call_id in seen:
            raise ValueError("调用编号为空或重复")
        seen.add(call_id)
        fn = call.get("function")
        if not isinstance(fn, dict):
            raise ValueError("缺少工具描述")
        params = prepare(fn.get("name"), fn.get("arguments"))
        key = (fn["name"], tuple(sorted(params.items())))
        batch.append((call_id, fn, key))
    return batch


def render_result(result, daily):
    """只渲染已执行工具的输出。模型的自由文本不能充当行情数据。"""
    if not result["ok"]:
        return "行情查询失败，" + result["error"]
    data = result["data"]
    lines = ["模拟行情", data["summary"]]
    if daily:
        lines.extend(f"{day} 收盘 {close:.2f} 元" for day, close in data["closes"])
    return "\n".join(lines)


def ask_once(client, question):
    """返回回答、逐项调用记录和模型用量。缓存与消息均限定在本轮内。"""
    messages = [
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": question},
    ]
    first, usage = client.complete(messages, tools=TOOLS)
    calls = first.get("tool_calls")
    usages = [usage]
    trace = []
    if calls is None or calls == []:
        return direct_answer(question, first), trace, usages

    batch = prepare_batch(calls)
    messages.append(first)
    cache = {}
    for call_id, fn, key in batch:
        if key not in cache:
            cache[key] = invoke(fn["name"], fn["arguments"])
        result = cache[key]
        # 相同查询只读一次，仍按协议为每个调用编号分别回传结果。
        trace.append((call_id, fn, result))
        messages.append({
            "role": "tool",
            "tool_call_id": call_id,
            "content": json.dumps(result, ensure_ascii=False),
        })

    final, usage = client.complete(messages)
    usages.append(usage)
    if final.get("tool_calls"):
        raise ValueError("已达到本课的一批工具调用上限")
    # 用户明确指定的逐日展示优先，模型只可选择显示格式。
    view = answer_text(final).lower()
    daily = view == "daily" or any(word in question for word in ("逐日", "每日", "每天", "明细"))
    answer = "\n\n".join(render_result(result, daily) for result in cache.values())
    return answer, trace, usages
