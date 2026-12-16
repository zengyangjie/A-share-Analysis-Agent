import requests
from llm import LLMClient

SYSTEM_PROMPT = """
你是一名 A 股研究助手。请用简洁的中文回答。
区分事实和判断。缺少资料时明确说明。
不要编造实时行情、财务数据或新闻。
"""


def main():
    llm = LLMClient()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    total_tokens = 0
    print("Stock Agent v0.1 | exit 退出 | clear 清空对话")

    while True:
        user_input = input("\nYou: ").strip()
        if not user_input:
            continue
        if user_input.lower() == "exit":
            print("对话结束。")
            break
        if user_input.lower() == "clear":
            messages = messages[:1]
            print("对话历史已清空。")
            continue

        user_message = {"role": "user", "content": user_input}
        try:
            result = llm.chat(messages + [user_message])
            answer = result["content"]
            usage = result["usage"]
            current = usage.get("total_tokens", 0)
            total_tokens += current
        except requests.exceptions.Timeout:
            print("请求超时，请稍后重试。")
            continue
        except requests.exceptions.RequestException as exc:
            print("API 请求失败", exc)
            continue
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            print("模型返回的数据格式异常。")
            continue

        messages.append(user_message)
        messages.append({"role": "assistant", "content": answer})
        print("\nAgent:", answer)
        print(f"本次 Token {current} | 累计 Token {total_tokens}")


if __name__ == "__main__":
    main()