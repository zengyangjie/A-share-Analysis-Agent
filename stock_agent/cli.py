"""终端交互层。普通问题、prices 和 ask 分别进入会话、行情和工具流程。"""

from pathlib import Path

import requests

from llm import LLMClient, ModelConfigError, normalize_usage

from .chat import MAX_ROUNDS, ChatSession
from .market.query import run_query
from .tools.runner import ask_once


COMMANDS = {
    "help": "查看所有命令",
    "history": "打印历史消息",
    "tokens": "统计输入/输出 Token",
    "prices": "查行情，例如 prices 000001.SZ 2026-03-02 2026-03-05 raw",
    "ask": "单轮工具实验，例如 ask 查询 000001.SZ 2026-03-02 到 2026-03-05 不复权涨幅",
    "clear": "清空对话历史",
    "exit": "退出",
}


def print_help():
    for name, desc in COMMANDS.items():
        print(f"  {name:<8} {desc}")


def print_history(messages):
    """按轮次显示问答预览。第一个元素是当前系统提示词。"""
    if len(messages) <= 1:
        print("暂无对话历史。")
        return
    for i, msg in enumerate(messages[1:], 1):
        role = "You" if msg["role"] == "user" else "Agent"
        text = msg["content"].replace("\n", " ")
        if len(text) > 80:
            text = text[:80] + "…"
        print(f"[{i}] {role}: {text}")


def print_tokens(session):
    """汇总本次进程中成功的普通对话，ask 的用量按次单列。"""
    inputs, outputs = session.input_tokens, session.output_tokens
    line = f"输入 Token {inputs} | 输出 Token {outputs} | 合计 {inputs + outputs}"
    if session.usage_incomplete:
        line += "（统计不完整，仅含已知用量）"
    if session.request_count:
        average = session.total_elapsed / session.request_count
        line += f" | 请求 {session.request_count} 次 | 平均耗时 {average:.2f}s"
    print(line)


def run_ask(client, question):
    """执行一次独立的工具问答，依次展示调用参数、结果、回答和用量。"""
    if not question:
        print("请在 ask 后写完整问题")
        return
    try:
        answer, trace, usages = ask_once(client, question)
    except (requests.RequestException, ValueError, KeyError, TypeError,
            IndexError, AttributeError) as exc:
        print("工具实验失败", exc)
        return

    for call_id, fn, _ in trace:
        print("工具", call_id, fn["name"], fn["arguments"])
    print("回答", answer)
    totals = [normalize_usage(item)["total_tokens"] for item in usages]
    known = [value for value in totals if value is not None]
    label = str(sum(known)) if known else "未知"
    if len(known) != len(totals):
        label += "（统计不完整）"
    print(f"模型回复 {len(usages)} 次，工具请求 {len(trace)} 次，已报告 Token {label}")


def main():
    """恢复普通会话，按首个单词分发带参数命令，按整行匹配管理命令。"""
    history_path = Path(__file__).resolve().parents[1] / "history.json"
    session = ChatSession(LLMClient(), history_path)
    restored_rounds = (len(session.messages) - 1) // 2
    if restored_rounds:
        print(f"已恢复 {restored_rounds} 轮历史对话。")
    print(f"Stock Agent v0.3 | 输入 help 查看所有命令 | 上下文发送最近 {MAX_ROUNDS} 轮")

    while True:
        user_input = input("\nYou: ").strip()
        if not user_input:
            continue

        cmd = user_input.lower()
        parts = user_input.split()
        # 两个独立入口提前结束本轮，避免查询内容被再次当成普通对话发送。
        if parts[0].lower() == "ask":
            question = user_input[len(parts[0]):].strip()
            run_ask(session.llm, question)
            continue
        if parts[0].lower() == "prices":
            print(run_query(parts[1:]))
            continue
        if cmd == "exit":
            print("对话结束。")
            break
        if cmd == "help":
            print_help()
        elif cmd == "history":
            print_history(session.messages)
        elif cmd == "tokens":
            print_tokens(session)
        elif cmd == "clear":
            try:
                session.clear()
            except OSError as exc:
                print(f"清空失败，保留原对话：{exc}")
            else:
                print("对话历史已清空。")
        else:
            run_turn(session, user_input)


def run_turn(session, question):
    """按客户端模式显示正文，只有流式请求才显示首字耗时。"""
    started = False

    def print_piece(piece):
        nonlocal started
        if not started:
            print("\nAgent: ", end="", flush=True)
            started = True
        print(piece, end="", flush=True)

    try:
        turn = session.ask(question, print_piece)
    except requests.exceptions.Timeout:
        print("\n请求超时，请稍后重试。")
        return
    except requests.exceptions.RequestException as exc:
        print("\nAPI 请求失败", exc)
        return
    except ModelConfigError as exc:
        print(exc)
        return
    except OSError as exc:
        print("\n保存历史失败，本轮未加入会话。", exc)
        return
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        print("\n模型返回的数据格式异常。")
        return

    inputs = turn.input_tokens if turn.input_tokens is not None else "未知"
    outputs = turn.output_tokens if turn.output_tokens is not None else "未知"
    line = f"\n本次 输入 {inputs} / 输出 {outputs} Token | 总耗时 {turn.elapsed:.2f}s"
    if turn.first_token_latency is not None:
        line += f" | 首字 {turn.first_token_latency:.2f}s"
    print(line)
    print_tokens(session)


