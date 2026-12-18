# A-shares Analysis Agent

A 股研究助手的 Python 原型。V0.1 提供中文终端多轮对话，通过 Chat Completions API 调用模型，在本地保存对话历史，并显示接口返回的 Token 用量。V0.2 增加本地 SQLite 行情库，可按代码、日期区间与复权口径查询日线，并计算区间涨跌幅。V0.3 接入 Function Calling 与工具注册表，模型可按自然语言问题选择参数调用本地行情工具。

当前版本的 `ask` 每次最多处理一批工具请求。模型选择查询参数和展示方式，Python 计算并展示行情数字。多轮自主研究与公告检索、知识库、证据复核是后续版本的功能。

## 安装与配置

在 PowerShell 中运行：

```powershell
git clone https://github.com/zengyangjie/A-shares-Analysis-Agent.git
Set-Location A-shares-Analysis-Agent
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

本地查询、帮助和离线测试可以直接运行。使用普通对话或 `ask` 前，请在项目根目录创建 `.env`，填入服务商提供的密钥、完整请求地址和模型名。下面是占位示例。

```dotenv
LLM_API_KEY=your_api_key
LLM_API_URL=https://your-provider.example/v1/chat/completions
LLM_MODEL=your_model_name
LLM_STREAM=false
```

## 运行

```powershell
.\.venv\Scripts\python.exe main.py
```

- 输入问题开始对话，例如「我在研究一家消费电子公司，请列出做基本面分析时需要查证的问题」。
- 默认一次显示完整回答与总耗时。设置 `LLM_STREAM=true` 并重启后，普通对话会逐段打印并显示首字延迟。`ask` 始终使用非流式请求。
- 输入 `help` 查看所有命令；`history` 打印历史消息；`tokens` 统计输入/输出 Token 与平均耗时；`prices` 查询本地行情；`ask` 单轮工具调用实验；`clear` 清空对话历史；`exit` 结束对话。
- 每次成功对话后历史自动写入 `history.json`（已加入 `.gitignore`），下次启动自动恢复；文件损坏或轮次不完整时以新会话启动。
- 普通对话发送系统提示词、最近 5 轮问答和当前问题。本地保存完整的普通对话历史。
- 连接错误、请求超时以及 HTTP 408、409、425、429、500、502、503、504 最多重试 3 次。优先采用整数秒的 `Retry-After`，否则按 1、2、4 秒加随机延迟退避。流式读取期间不重试。普通回答须正常结束，流式还要收到 `[DONE]`。响应截断时不保存本轮。

## 本地行情库（V0.2）

行情模块只使用 Python 标准库，首次使用先在 AAA 根目录导入样例数据。`data/` 已加入 `.gitignore`，`data/demo.csv` 需按教程第 3 节本地创建。

```powershell
.\.venv\Scripts\python.exe -m stock_agent.market.load
.\.venv\Scripts\python.exe -m stock_agent.market.query 000001.SZ 2026-03-02 2026-03-05 raw
```

- 导入命令首次与重复执行均输出「数据库共 6 条日线」，数据保存在 `data/tutorial.sqlite3`。
- 终端内输入 `prices 000001.SZ 2026-03-02 2026-03-05 raw`，按代码、起止日期（含两端）、复权口径 `raw`/`qfq` 查询，输出匹配条数、实际首末交易日、首末收盘价、价差与区间涨跌幅。
- 复权口径与代码、日期共同组成复合主键；同一主键重复导入执行更新（UPSERT），来源随记录替换。

## 单轮工具调用（V0.3）

`ask` 把自然语言问题交给模型，模型通过 `tools` 自行决定是否调用 `get_prices`；程序在本地校验参数并执行 SQLite 查询，再把结构化结果发回模型选择摘要或明细。明确要求逐日明细时优先展示明细。

```powershell
ask 查 000001.SZ 2026-03-02 至 2026-03-05 不复权涨跌幅，列出实际首末收盘价
ask 什么是复权？
ask 查 000001.SZ 的涨幅
```

- 终端打印调用编号、函数名、参数、回答和用量。用量字段缺失时标注统计不完整。
- 一次 `ask` 最多两轮模型回复：第一轮决定调用，第二轮选择显示方式。第二轮再请求调用时停止。`ask` 会消耗 API 额度，但不写入 `history.json`，也不计入 `tokens` 账本。
- 每批最多 4 个请求。整批预检通过后，按规范化参数合并重复查询，逐个编号回传结果。完整区间参与计算，收盘明细最多返回最近 60 条。
- 缺少参数时提示模型先追问。调用编号、代码、日期或口径非法时，整批停止。读库失败与空区间分别提示。

## 离线回归测试

在项目根目录运行。测试使用临时数据库、独立历史与模拟模型。

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

## 项目文件

| 文件 | 用途 |
| --- | --- |
| `main.py` | 启动终端应用 |
| `config.py` | 加载环境变量和默认输出模式 |
| `llm.py` | 请求前检查配置，处理非流式请求、可选 SSE、结束校验、请求重试与用量 |
| `stock_agent/cli.py` | 终端命令分发、回答展示和错误提示，含本地 `prices` 与 `ask` 命令 |
| `stock_agent/chat.py` | 对话上下文、回合提交、Token 和耗时统计 |
| `stock_agent/history.py` | 会话历史的校验、读取与保存 |
| `stock_agent/market/store.py` | SQLite 表结构、字段校验、UPSERT 写入与 `get_prices` 只读查询 |
| `stock_agent/market/load.py` | CSV 解析与批量导入 |
| `stock_agent/market/query.py` | 区间涨跌幅摘要与 `prices` 参数处理 |
| `stock_agent/tools/registry.py` | 工具 JSON Schema、注册表与 `invoke` 参数校验 |
| `stock_agent/tools/runner.py` | 工具预检、去重、编号回传和本地行情展示 |
| `requirements.txt` | Python 依赖及版本 |

## 项目文档

- [项目架构与风险核验](docs/项目架构与风险核验.html)（模块与方法调用图、源码索引、消息流和数据边界）
- [股票分析 Agent 设计报告](docs/股票分析Agent设计报告.md)
- [V0.1 教程：接入大模型 API 与多轮对话](docs/tutorials/V0.1_接入大模型API与多轮对话.html)（HTML 可在本地浏览器打开）
- [V0.1 实验总结](docs/reports/V0.1_实验总结.md)
- [V0.2 教程：用 SQLite 搭建股票行情数据库](docs/tutorials/V0.2_SQLite股票行情数据库.html)
- [V0.2 实验总结](docs/reports/V0.2_实验总结.md)
- [V0.3 教程：Function Calling 与工具注册](docs/tutorials/V0.3_FunctionCalling与工具注册.html)
- [V0.3 实验总结](docs/reports/V0.3_实验总结.md)
