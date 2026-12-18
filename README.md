# A-shares Analysis Agent

A 股研究助手的 Python 原型。V0.1 提供中文终端多轮对话，通过 Chat Completions API 调用模型，在本地保存对话历史，并显示接口返回的 Token 用量。V0.2 增加本地 SQLite 行情库，可按代码、日期区间与复权口径查询日线，并计算区间涨跌幅。

当前版本的自然语言回答仍只由模型根据对话内容生成。模型调用行情检索、公告检索、知识库与证据复核是后续版本的功能。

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
- 输入 `help` 查看所有命令；`history` 打印历史消息；`tokens` 统计输入/输出 Token 与平均耗时；`prices` 查询本地行情；`clear` 清空对话历史；`exit` 结束对话。
- 每次成功对话后历史自动写入 `history.json`（已加入 `.gitignore`），下次启动自动恢复；文件损坏或轮次不完整时以新会话启动。
- 每次请求只发送系统提示词与最近 5 轮对话，本地完整历史不受影响。
- 网络异常与 408/409/425/429/5xx 自动重试，最多 3 次，指数退避（1s/2s/4s，带抖动，429/503 优先遵循 `Retry-After`）；其余 4xx 直接报错。流式回答中途断流不重试，丢弃本轮且不写入历史。

## 本地行情库（V0.2）

行情模块只使用 Python 标准库，首次使用先在 AAA 根目录导入样例数据。`data/` 已加入 `.gitignore`，`data/demo.csv` 需按教程第 3 节本地创建。

```powershell
.\.venv\Scripts\python.exe -m stock_agent.market.load
.\.venv\Scripts\python.exe -m stock_agent.market.query 000001.SZ 2026-03-02 2026-03-05 raw
```

- 导入命令首次与重复执行均输出「数据库共 6 条日线」，数据保存在 `data/tutorial.sqlite3`。
- 终端内输入 `prices 000001.SZ 2026-03-02 2026-03-05 raw`，按代码、起止日期（含两端）、复权口径 `raw`/`qfq` 查询，输出匹配条数、实际首末交易日、首末收盘价、价差与区间涨跌幅。
- 复权口径与代码、日期共同组成复合主键；同一主键重复导入执行更新（UPSERT），来源随记录替换。

## 项目文件

| 文件 | 用途 |
| --- | --- |
| `main.py` | 启动终端应用 |
| `config.py` | 加载环境变量并检查模型配置 |
| `llm.py` | HTTP 客户端，负责 SSE 流式解析、结束标记检查和可恢复错误的重试 |
| `stock_agent/cli.py` | 终端命令分发、流式输出和错误提示，含本地 `prices` 命令 |
| `stock_agent/chat.py` | 对话上下文、回合提交、Token 和耗时统计 |
| `stock_agent/history.py` | 会话历史的校验、读取与保存 |
| `stock_agent/market/store.py` | SQLite 表结构、字段校验、UPSERT 写入与 `get_prices` 只读查询 |
| `stock_agent/market/load.py` | CSV 解析与批量导入 |
| `stock_agent/market/query.py` | 区间涨跌幅摘要与 `prices` 参数处理 |
| `requirements.txt` | Python 依赖及版本 |

## 项目文档

- [股票分析 Agent 设计报告](docs/股票分析Agent设计报告.md)
- [V0.1 教程：接入大模型 API 与多轮对话](docs/tutorials/V0.1_接入大模型API与多轮对话.html)（HTML 可在本地浏览器打开）
- [V0.1 实验总结](docs/reports/V0.1_实验总结.md)
- [V0.2 教程：用 SQLite 搭建股票行情数据库](docs/tutorials/V0.2_SQLite股票行情数据库.html)
- [V0.2 实验总结](docs/reports/V0.2_实验总结.md)
