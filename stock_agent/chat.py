import time
from dataclasses import dataclass

from .history import load_history, save_history

SYSTEM_PROMPT = """
你是一名 A 股研究助手。请用简洁的中文回答。
区分事实和判断。缺少资料时明确说明。
不要编造实时行情、财务数据或新闻。
"""
MAX_ROUNDS = 5


@dataclass(frozen=True)
class TurnStats:
    input_tokens: int
    output_tokens: int
    elapsed: float
    first_token_latency: float


class ChatSession:
    def __init__(self, llm, history_path):
        self.llm = llm
        self.history_path = history_path
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.messages.extend(load_history(history_path) or [])
        self.input_tokens = 0
        self.output_tokens = 0
        self.request_count = 0
        self.total_elapsed = 0.0

    def clear(self):
        self.messages = self.messages[:1]
        save_history(self.history_path, self.messages)

    def ask(self, question, on_piece):
        user_message = {"role": "user", "content": question}
        recent_turns = self.messages[1:][-MAX_ROUNDS * 2:]
        context = self.messages[:1] + recent_turns + [user_message]
        pieces = []
        start = time.perf_counter()
        first_token_latency = None

        for piece in self.llm.chat_stream(context):
            if first_token_latency is None:
                first_token_latency = time.perf_counter() - start
            pieces.append(piece)
            on_piece(piece)

        answer = "".join(pieces)
        if not answer.strip():
            raise ValueError("模型没有返回有效文本")

        usage = self.llm.last_usage or {}
        input_tokens = usage.get("prompt_tokens", 0) or 0
        output_tokens = usage.get("completion_tokens", 0) or 0
        if not isinstance(input_tokens, int) or not isinstance(output_tokens, int):
            raise ValueError("模型返回的 Token 用量格式异常")
        elapsed = time.perf_counter() - start

        self.messages.extend([user_message, {"role": "assistant", "content": answer}])
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.total_elapsed += elapsed
        self.request_count += 1
        save_history(self.history_path, self.messages)
        return TurnStats(input_tokens, output_tokens, elapsed, first_token_latency or 0.0)
