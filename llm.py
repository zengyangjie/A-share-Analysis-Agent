import requests

from config import API_KEY, API_URL, MODEL


class LLMClient:

    def __init__(self):
        self.api_key = API_KEY
        self.api_url = API_URL
        self.model = MODEL

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    def chat(self, messages):

        payload = {
            "model": self.model,
            "messages": messages,
            "thinking": {
                "type": "disabled"
            },
            "max_tokens": 1024,
            # 练习 08 会改为 True 并配合 SSE 解析；当前仍是同步 JSON 响应
            "stream": False
        }

        response = requests.post(
            url=self.api_url,
            headers=self.headers,
            json=payload,
            timeout=60
        )

        # 检查 HTTP 请求是否成功
        response.raise_for_status()

        # 解析 JSON
        result = response.json()

        # 提取回答
        content = result["choices"][0]["message"]["content"]

        # 提取 Token 使用信息
        usage = result.get("usage", {})

        return {
            "content": content,
            "usage": usage
        }