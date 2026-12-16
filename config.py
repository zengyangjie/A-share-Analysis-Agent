import os
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

# 读取环境变量
API_KEY = os.getenv("LLM_API_KEY")
API_URL = os.getenv("LLM_API_URL")
MODEL = os.getenv("LLM_MODEL")

# 检查配置
if not all([API_KEY, API_URL, MODEL]):
    raise ValueError("请检查 .env 中的模型配置")

if __name__ == "__main__":
    print("API Key 加载成功：", bool(API_KEY))
    print("API URL：", API_URL)
    print("Model：", MODEL)