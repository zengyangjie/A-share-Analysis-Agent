import json
import time
from pathlib import Path

import requests

from llm import LLMClient

SYSTEM_PROMPT = """
你是一名 A 股研究助手。请用简洁的中文回答。
区分事实和判断。缺少资料时明确说明。
不要编造实时行情、财务数据或新闻。
"""

HISTORY_FILE = Path(__file__).with_name("history.json")
MAX_ROUNDS = 5

COMMANDS = {
    "help": "查看所有命令",
    "history": "打印历史消息",
    "tokens": "统计输入/输出 Token",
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


def save_history(messages):
    tmp = HISTORY_FILE.with_suffix(".json.tmp")
    try:
        tmp.write_text(
            json.dumps(messages, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(HISTORY_FILE)
    except OSError as exc:
        print(f"历史保存失败：{exc}")


def load_history():
    if not HISTORY_FILE.exists():
        return None
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"历史文件无法读取（{exc}），本次以新会话启动。")
        return None

    if not isinstance(data, list):
        print("历史文件结构异常，本次以新会话启动。")
        return None

    dialogue = []
    for msg in data:
        if not isinstance(msg, dict):
            print("历史文件结构异常，本次以新会话启动。")
            return None
        role, content = msg.get("role"), msg.get("content")
        if role == "system":
            continue
        if role not in ("user", "assistant") or not isinstance(content, str):
            print("历史文件结构异常，本次以新会话启动。")
            return None
        dialogue.append({"role": role, "content": content})

    if len(dialogue) % 2 != 0 or any(
        m["role"] != ("user" if i % 2 == 0 else "assistant")
        for i, m in enumerate(dialogue)
    ):
        print("历史文件轮次不完整，本次以新会话启动。")
        return None
    return dialogue


def build_context(messages):
    system = messages[:1]
    dialogue = messages[1:]
    if dialogue and dialogue[0]["role"] == "assistant":
        dialogue = dialogue[1:]
    return system + dialogue[-MAX_ROUNDS * 2:]


def main():
    llm = LLMClient()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    restored = load_history()
    if restored:
        messages += restored
        print(f"已恢复 {len(restored) // 2} 轮历史对话。")
    token_stats = {"input": 0, "output": 0}
    latencies = []
    print(f"Stock Agent v0.1 | 输入 help 查看所有命令 | 上下文发送最近 {MAX_ROUNDS} 轮")

    while True:
        user_input = input("\nYou: ").strip()
        if not user_input:
            continue

        cmd = user_input.lower()

        if cmd == "exit":
            print("对话结束。")
            break
        if cmd == "help":
            print_help()
            continue
        if cmd == "history":
            print_history(messages)
            continue
        if cmd == "tokens":
            i, o = token_stats["input"], token_stats["output"]
            line = f"输入 Token {i} | 输出 Token {o} | 合计 {i + o}"
            if latencies:
                avg = sum(latencies) / len(latencies)
                line += f" | 请求 {len(latencies)} 次 | 平均耗时 {avg:.2f}s"
            print(line)
            continue
        if cmd == "clear":
            messages = messages[:1]
            save_history(messages)
            print("对话历史已清空。")
            continue

        user_message = {"role": "user", "content": user_input}
        start = time.perf_counter()
        pieces = []
        first_piece_at = None
        try:
            for piece in llm.chat_stream(build_context(messages) + [user_message]):
                if first_piece_at is None:
                    first_piece_at = time.perf_counter()
                    print("\nAgent: ", end="", flush=True)
                pieces.append(piece)
                print(piece, end="", flush=True)
            answer = "".join(pieces)
            if not answer.strip():
                raise ValueError("模型没有返回有效文本")
            usage = llm.last_usage or {}
            input_tokens = usage.get("prompt_tokens", 0) or 0
            output_tokens = usage.get("completion_tokens", 0) or 0
        except requests.exceptions.Timeout:
            print("\n请求超时，请稍后重试。")
            continue
        except requests.exceptions.RequestException as exc:
            print("\nAPI 请求失败", exc)
            continue
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            print("\n模型返回的数据格式异常。")
            continue
        elapsed = time.perf_counter() - start
        if first_piece_at is not None:
            print()

        token_stats["input"] += input_tokens
        token_stats["output"] += output_tokens
        latencies.append(elapsed)

        messages.append(user_message)
        messages.append({"role": "assistant", "content": answer})
        save_history(messages)
        ttft = first_piece_at - start if first_piece_at is not None else 0.0
        print(f"本次 输入 {input_tokens} / 输出 {output_tokens} Token | 总耗时 {elapsed:.2f}s | 首字 {ttft:.2f}s")
        print(f"累计 输入 {token_stats['input']} / 输出 {token_stats['output']} Token")


if __name__ == "__main__":
    main()
