# A-shares Analysis Agent

A 股研究助手的 Python 原型。V0.1 提供中文终端多轮对话，通过 Chat Completions API 调用模型，在当前进程中维护对话历史，并显示接口返回的 Token 用量。

当前版本由模型根据对话内容回答。行情与公告检索、SQLite 知识库和证据复核是设计报告中的后续功能。

## 安装与配置

在 PowerShell 中运行：

```powershell
git clone https://github.com/zengyangjie/A-shares-Analysis-Agent.git
Set-Location A-shares-Analysis-Agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

在项目根目录创建 `.env`，填入服务商提供的密钥、完整请求地址和模型名。下面是占位示例。

```dotenv
LLM_API_KEY=your_api_key
LLM_API_URL=https://your-provider.example/v1/chat/completions
LLM_MODEL=your_model_name
```

## 运行

`main.py` 使用 `llm.py` 中的客户端。若服务商在 `stream=True` 时返回 SSE，请先将 `llm.py` 中的 `"stream": True` 改为 `"stream": False`，使响应格式与现有 JSON 解析逻辑一致。

```powershell
.\.venv\Scripts\python.exe main.py
```

- 输入问题开始对话，例如「我在研究一家消费电子公司，请列出做基本面分析时需要查证的问题」。
- 输入 `clear` 清空对话历史。累计 Token 用量会保留到进程退出。
- 输入 `exit` 结束对话。

## 项目文件

| 文件 | 用途 |
| --- | --- |
| `main.py` | 终端入口、系统提示词、对话历史和 Token 统计 |
| `config.py` | 加载环境变量并检查模型配置 |
| `llm.py` | 入口使用的 HTTP 客户端 |
| `LLMClinet.py` | 独立的非流式客户端实现 |
| `requirements.txt` | Python 依赖及版本 |

## 项目文档

- [股票分析 Agent 设计报告](docs/股票分析Agent设计报告.md)
- [V0.1 教程：接入大模型 API 与多轮对话](docs/tutorials/V0.1_接入大模型API与多轮对话.html)（HTML 可在本地浏览器打开）
