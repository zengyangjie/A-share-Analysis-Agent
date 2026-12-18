from pathlib import Path

import requests

from llm import LLMClient

from .chat import MAX_ROUNDS, ChatSession
from .market.query import run_query


COMMANDS = {
    "help": "查看所有命令",
    "history": "打印历史消息",
    "tokens": "统计输入/输出 Token",
    "prices": "查行情，例如 prices 000001.SZ 2026-03-02 2026-03-05 raw",
    "clear": "清空对话历史",
    "exit": "退出",
}


def print_help():
    for name, desc in COMMANDS.items():
        print(f"  {name:<8} {desc}")


def print_history(messages):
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
    inputs, outputs = session.input_tokens, session.output_tokens
    line = f"输入 Token {inputs} | 输出 Token {outputs} | 合计 {inputs + outputs}"
    if session.request_count:
        average = session.total_elapsed / session.request_count
        line += f" | 请求 {session.request_count} 次 | 平均耗时 {average:.2f}s"
    print(line)


def main():
    history_path = Path(__file__).resolve().parents[1] / "history.json"
    session = ChatSession(LLMClient(), history_path)
    restored_rounds = (len(session.messages) - 1) // 2
    if restored_rounds:
        print(f"已恢复 {restored_rounds} 轮历史对话。")
    print(f"Stock Agent v0.2 | 输入 help 查看所有命令 | 上下文发送最近 {MAX_ROUNDS} 轮")

    while True:
        user_input = input("\nYou: ").strip()
        if not user_input:
            continue

        cmd = user_input.lower()
        parts = user_input.split()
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
            session.clear()
            print("对话历史已清空。")
        else:
            run_turn(session, user_input)


def run_turn(session, question):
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
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        print("\n模型返回的数据格式异常。")
        return

    print(
        f"\n本次 输入 {turn.input_tokens} / 输出 {turn.output_tokens} Token"
        f" | 总耗时 {turn.elapsed:.2f}s | 首字 {turn.first_token_latency:.2f}s"
    )
    print(f"累计 输入 {session.input_tokens} / 输出 {session.output_tokens} Token")


