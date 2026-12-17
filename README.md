# A-shares Analysis Agent

A 股研究助手的 Python 原型。V0.1 提供中文终端多轮对话，通过 Chat Completions API 调用模型，在本地保存对话历史，并显示接口返回的 Token 用量。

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

```powershell
.\.venv\Scripts\python.exe main.py
```

- 输入问题开始对话，例如「我在研究一家消费电子公司，请列出做基本面分析时需要查证的问题」。
- 回答以流式逐段打印，状态行同时给出总耗时与首字延迟。
- 输入 `help` 查看所有命令；`history` 打印历史消息；`tokens` 统计输入/输出 Token 与平均耗时；`clear` 清空对话历史；`exit` 结束对话。
- 每次成功对话后历史自动写入 `history.json`（已加入 `.gitignore`），下次启动自动恢复；文件损坏或轮次不完整时以新会话启动。
- 每次请求只发送系统提示词与最近 5 轮对话，本地完整历史不受影响。
- 网络异常与 408/409/425/429/5xx 自动重试，最多 3 次，指数退避（1s/2s/4s，带抖动，429/503 优先遵循 `Retry-After`）；其余 4xx 直接报错。流式回答中途断流不重试，丢弃本轮且不写入历史。

## 项目文件

| 文件 | 用途 |
| --- | --- |
| `main.py` | 启动终端应用 |
| `config.py` | 加载环境变量并检查模型配置 |
| `llm.py` | HTTP 客户端，负责 SSE 流式解析、结束标记检查和可恢复错误的重试 |
| `stock_agent/cli.py` | 终端命令分发、流式输出和错误提示 |
| `stock_agent/chat.py` | 对话上下文、回合提交、Token 和耗时统计 |
| `stock_agent/history.py` | 会话历史的校验、读取与保存 |
| `requirements.txt` | Python 依赖及版本 |

## 项目文档

- [股票分析 Agent 设计报告](docs/股票分析Agent设计报告.md)
- [V0.1 教程：接入大模型 API 与多轮对话](docs/tutorials/V0.1_接入大模型API与多轮对话.html)（HTML 可在本地浏览器打开）
- [V0.1 实验总结](docs/reports/V0.1_实验总结.md)
