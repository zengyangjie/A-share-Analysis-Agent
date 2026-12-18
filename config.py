"""读取本地配置。模型凭据在发起请求时检查。"""

import os

from dotenv import load_dotenv

# 已有环境变量优先，.env 补齐本地开发配置。
load_dotenv()

API_KEY = os.getenv("LLM_API_KEY")
API_URL = os.getenv("LLM_API_URL")
MODEL = os.getenv("LLM_MODEL")

STREAM = os.getenv("LLM_STREAM", "false").strip().lower() == "true"

if __name__ == "__main__":
    print("API Key 加载成功：", bool(API_KEY))
    print("API URL：", API_URL)
    print("Model：", MODEL)
