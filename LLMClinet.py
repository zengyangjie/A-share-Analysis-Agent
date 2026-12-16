import requests
from config import API_KEY, API_URL, MODEL


class LLMClient:
    def __init__(self):
        self.api_url = API_URL
        self.model = MODEL
        self.headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        }

    def chat(self, messages):
        payload = {
            "model": self.model,
            "messages": messages,
            "thinking": {"type": "disabled"},
            "max_tokens": 1024,
            "stream": False,
        }
        response = requests.post(
            self.api_url, headers=self.headers, json=payload, timeout=60
        )
        response.raise_for_status()
        result = response.json()
        content = result["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("模型没有返回有效文本")
        return {"content": content, "usage": result.get("usage") or {}}