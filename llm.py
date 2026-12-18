"""封装 Chat Completions HTTP 请求、流式事件和工具调用消息。"""

import json
import random
import time

import requests

from config import API_KEY, API_URL, MODEL, STREAM

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
MAX_RETRIES = 3


class IncompleteStreamError(requests.RequestException):
    """流内容损坏或提前结束，调用方应放弃本轮历史。"""


class ModelConfigError(ValueError):
    """当前命令需要可用的模型配置。"""


def normalize_usage(usage):
    """只接受非负整数计数。缺项保留为 None，真实零值仍可参与统计。"""
    fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    if not isinstance(usage, dict):
        usage = {}
    counts = {}
    for field in fields:
        value = usage.get(field)
        counts[field] = value if type(value) is int and value >= 0 else None
    return counts


class LLMClient:
    """普通对话与工具实验共用的客户端，流式用量保存在实例上。

    last_usage 属于最近一次流式请求，同一实例适合串行消费。
    """

    def __init__(self, *, stream=STREAM):
        self.stream = stream
        self.api_key = API_KEY
        self.api_url = API_URL
        self.model = MODEL

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        self.last_usage = {}

    def _payload(self, messages, stream=False):
        """构造公共请求体。流式调用额外请求用量，供会话统计。"""
        payload = {
            "model": self.model,
            "messages": messages,
            "thinking": {"type": "disabled"},
            "max_tokens": 1024,
            "stream": stream,
        }
        if stream:
            payload["stream_options"] = {"include_usage": True}
        return payload

    def _wait_seconds(self, attempt, response=None):
        """优先采用服务端给出的整数秒数，否则按重试次数退避并加入抖动。"""
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after and retry_after.isdigit():
                return min(float(retry_after), 30.0)
        return min(2 ** attempt, 8) + random.uniform(0, 0.5)

    def _post(self, payload, stream=False):
        """发送初次请求并有限重试。返回的响应由调用方用 with 关闭。"""
        if not all(v and v.strip() for v in (self.api_key, self.api_url, self.model)):
            raise ModelConfigError("请在 .env 配置 LLM_API_KEY、LLM_API_URL 和 LLM_MODEL 后重启。")
        timeout = (10, 60) if stream else 60
        # 读取流的循环在本方法之外，避免重发已经显示了部分文字的请求。
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = requests.post(
                    url=self.api_url,
                    headers=self.headers,
                    json=payload,
                    timeout=timeout,
                    stream=stream,
                )
            except (requests.ConnectionError, requests.Timeout) as exc:
                if attempt == MAX_RETRIES:
                    raise
                wait = self._wait_seconds(attempt)
                print(f"[重试] {type(exc).__name__}，{wait:.1f}s 后重发（{attempt + 1}/{MAX_RETRIES}）")
                time.sleep(wait)
                continue

            if response.status_code in RETRYABLE_STATUS and attempt < MAX_RETRIES:
                wait = self._wait_seconds(attempt, response)
                response.close()
                print(f"[重试] HTTP {response.status_code}，{wait:.1f}s 后重发（{attempt + 1}/{MAX_RETRIES}）")
                time.sleep(wait)
                continue

            response.raise_for_status()
            return response

    def chat(self, messages):
        """一次取回普通回答文本和用量，工具调用方使用 complete 保留消息结构。"""
        message, usage = self.complete(messages)
        content = message.get("content")
        if message.get("tool_calls") or not isinstance(content, str) or not content.strip():
            raise ValueError("模型没有返回有效正文")
        return {"content": content, "usage": usage}

    def chat_stream(self, messages):
        """按顺序验证文本片段、自然结束原因、传输结束标记。"""
        self.last_usage = {}
        stopped = False
        usage = None
        with self._post(self._payload(messages, stream=True), stream=True) as response:
            response.encoding = "utf-8"
            for line in response.iter_lines(decode_unicode=True):
                if not line or line.startswith((":", "event:", "id:", "retry:")):
                    continue
                if not line.startswith("data:"):
                    raise IncompleteStreamError("无法识别的流式事件，本轮未保存。")
                data = line[5:].strip()
                if data == "[DONE]":
                    if not stopped:
                        raise IncompleteStreamError("缺少正常结束原因，本轮未保存。")
                    self.last_usage = normalize_usage(usage)
                    return
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError as exc:
                    raise IncompleteStreamError("流式数据损坏，本轮未保存。") from exc
                if not isinstance(chunk, dict) or "error" in chunk:
                    raise IncompleteStreamError("流式响应异常，本轮未保存。")
                # 末尾的用量事件可能只有 usage，需在跳过空 choices 前读取。
                if chunk.get("usage") is not None:
                    usage = chunk["usage"]
                choices = chunk.get("choices")
                if choices == [] and "usage" in chunk:
                    continue
                if stopped or not isinstance(choices, list) or len(choices) != 1:
                    raise IncompleteStreamError("流式事件顺序或格式异常，本轮未保存。")
                choice = choices[0]
                if not isinstance(choice, dict):
                    raise IncompleteStreamError("无效的流式选项，本轮未保存。")
                reason = choice.get("finish_reason")
                if reason not in (None, "stop"):
                    raise IncompleteStreamError(f"生成提前结束（{reason}），本轮未保存。")
                stopped = reason == "stop"
                delta = choice.get("delta", {} if stopped else None)
                if not isinstance(delta, dict) or delta.get("tool_calls"):
                    raise IncompleteStreamError("流式片段格式异常，本轮未保存。")
                piece = delta.get("content")
                if piece is not None and not isinstance(piece, str):
                    raise IncompleteStreamError("流式正文类型异常，本轮未保存。")
                if piece:
                    yield piece
        raise IncompleteStreamError("模型响应提前结束，未收到 [DONE]，本轮未保存。")

    def complete(self, messages, tools=None):
        """非流式返回 (完整 assistant 消息, 用量)，保留 tool_calls 及其编号。"""
        payload = self._payload(messages, stream=False)
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        with self._post(payload) as response:
            result = response.json()

        choice = result["choices"][0]
        reason = choice.get("finish_reason")
        if reason not in ("stop", "tool_calls"):
            raise ValueError("模型响应未正常完成")
        message = choice["message"]
        if (reason == "tool_calls") != bool(message.get("tool_calls")):
            raise ValueError("模型结束状态与工具请求不一致")
        return message, normalize_usage(result.get("usage"))
