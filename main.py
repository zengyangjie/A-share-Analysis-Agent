import time

import requests

from llm import LLMClient

SYSTEM_PROMPT = """
你是一名 A 股研究助手。请用简洁的中文回答。
区分事实和判断。缺少资料时明确说明。
不要编造实时行情、财务数据或新闻。
"""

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


def main():
    llm = LLMClient()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    token_stats = {"input": 0, "output": 0}
    latencies = []
    print("Stock Agent v0.1 | 输入 help 查看所有命令")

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
            print("对话历史已清空。")
            continue

        user_message = {"role": "user", "content": user_input}
        start = time.perf_counter()
        try:
            result = llm.chat(messages + [user_message])
            answer = result["content"]
            usage = result["usage"]
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("模型没有返回有效文本")
            input_tokens = usage.get("prompt_tokens", 0) or 0
            output_tokens = usage.get("completion_tokens", 0) or 0
        except requests.exceptions.Timeout:
            print("请求超时，请稍后重试。")
            continue
        except requests.exceptions.RequestException as exc:
            print("API 请求失败", exc)
            continue
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            print("模型返回的数据格式异常。")
            continue
        elapsed = time.perf_counter() - start

        token_stats["input"] += input_tokens
        token_stats["output"] += output_tokens
        latencies.append(elapsed)

        messages.append(user_message)
        messages.append({"role": "assistant", "content": answer})
        print("\nAgent:", answer)
        print(f"本次 输入 {input_tokens} / 输出 {output_tokens} Token | 耗时 {elapsed:.2f}s")
        print(f"累计 输入 {token_stats['input']} / 输出 {token_stats['output']} Token")


if __name__ == "__main__":
    main()
