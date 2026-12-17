import json
import random
import time

import requests

from config import API_KEY, API_URL, MODEL

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
MAX_RETRIES = 3


class IncompleteStreamError(requests.RequestException):
    """The model connection closed before the SSE completion marker."""


class LLMClient:

    def __init__(self):
        self.api_key = API_KEY
        self.api_url = API_URL
        self.model = MODEL

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        self.last_usage = {}

    def _payload(self, messages, stream):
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
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after and retry_after.isdigit():
                return min(float(retry_after), 30.0)
        return min(2 ** attempt, 8) + random.uniform(0, 0.5)

    def _post(self, payload, stream=False):
        timeout = (10, 60) if stream else 60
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
        with self._post(self._payload(messages, stream=False)) as response:
            result = response.json()
        content = result["choices"][0]["message"]["content"]
        usage = result.get("usage") or {}
        return {"content": content, "usage": usage}

    def chat_stream(self, messages):
        self.last_usage = {}
        with self._post(self._payload(messages, stream=True), stream=True) as response:
            response.encoding = "utf-8"
            for line in response.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if chunk.get("usage"):
                    self.last_usage = chunk["usage"]
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                piece = (choices[0].get("delta") or {}).get("content")
                if piece:
                    yield piece
        self.last_usage = {}
        raise IncompleteStreamError("模型响应提前结束，未收到 [DONE]，本轮未保存。")
