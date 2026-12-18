"""管理普通对话的短期上下文、完整历史及进程内用量。"""

import time
from dataclasses import dataclass

from llm import normalize_usage

from .history import load_history, save_history

SYSTEM_PROMPT = """
你是一名 A 股研究助手。请用简洁的中文回答。
区分事实和判断。缺少资料时明确说明。
不要编造实时行情、财务数据或新闻。
"""
MAX_ROUNDS = 5


@dataclass(frozen=True)
class TurnStats:
    """单轮用量与延迟。耗时单位为秒，首字延迟按首个文本片段计。"""

    input_tokens: int | None
    output_tokens: int | None
    elapsed: float
    first_token_latency: float | None


class ChatSession:
    """一个普通会话持有模型客户端、历史文件路径与当前进程的计数器。"""

    def __init__(self, llm, history_path):
        self.llm = llm
        self.history_path = history_path
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.messages.extend(load_history(history_path) or [])
        self.input_tokens = 0
        self.output_tokens = 0
        self.usage_incomplete = False
        self.request_count = 0
        self.total_elapsed = 0.0

    def clear(self):
        """先保存清空后的历史，磁盘替换成功才切换内存状态。"""
        cleared = self.messages[:1]
        save_history(self.history_path, cleared)
        self.messages = cleared

    def ask(self, question, on_piece):
        """默认一次展示完整回答。两种模式都在响应完成后提交问答。"""
        user_message = {"role": "user", "content": question}
        # 历史加载器验证了 user/assistant 交替排列，截取两条消息即一轮。
        recent_turns = self.messages[1:][-MAX_ROUNDS * 2:]
        context = self.messages[:1] + recent_turns + [user_message]
        start = time.perf_counter()
        first_token_latency = None
        if self.llm.stream:
            pieces = []
            for piece in self.llm.chat_stream(context):
                if first_token_latency is None:
                    first_token_latency = time.perf_counter() - start
                pieces.append(piece)
                on_piece(piece)
            answer = "".join(pieces)
            usage = self.llm.last_usage
        else:
            result = self.llm.chat(context)
            answer = result["content"]
            usage = result.get("usage")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("模型没有返回有效文本")
        if not self.llm.stream:
            on_piece(answer)
        counts = normalize_usage(usage)
        input_tokens = counts["prompt_tokens"]
        output_tokens = counts["completion_tokens"]
        elapsed = time.perf_counter() - start

        updated = self.messages + [user_message, {"role": "assistant", "content": answer}]
        save_history(self.history_path, updated)
        self.messages = updated
        self.usage_incomplete |= input_tokens is None or output_tokens is None
        self.input_tokens += input_tokens or 0
        self.output_tokens += output_tokens or 0
        self.total_elapsed += elapsed
        self.request_count += 1
        return TurnStats(input_tokens, output_tokens, elapsed, first_token_latency)
