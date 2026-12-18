"""V0.3 离线回归。临时库、独立历史和模拟模型，不依赖账号。"""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from llm import IncompleteStreamError, LLMClient
from stock_agent import cli
from stock_agent.chat import ChatSession
from stock_agent.history import load_history
from stock_agent.market import store
from stock_agent.tools import registry, runner


def tool_call(call_id="a", **overrides):
    params = dict(symbol="000001.SZ", start="2026-03-02", end="2026-03-05", adjustment="raw")
    params.update(overrides)
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": "get_prices", "arguments": json.dumps(params)},
    }


def model(calls, final="summary"):
    client = Mock()
    client.complete.side_effect = [
        ({"role": "assistant", "tool_calls": calls}, {"total_tokens": 10}),
        ({"role": "assistant", "content": final}, {"total_tokens": 5}),
    ]
    return client


def response(*lines, reason="stop", usage=None):
    mock = MagicMock()
    mock.__enter__.return_value = mock
    mock.iter_lines.return_value = lines
    mock.json.return_value = {
        "choices": [{"finish_reason": reason, "message": {"content": "已收到"}}],
        "usage": usage,
    }
    return mock


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.history = self.root / "history.json"
        data = self.root / "data"
        self.enterContext(patch.multiple(store, DATA_DIR=data, DB_PATH=data / "tutorial.sqlite3"))
        self.enterContext(patch("requests.post", side_effect=AssertionError("离线测试禁止联网")))
        store.init_db()
        self.rows = [
            ("000001.SZ", f"2026-03-0{i}", "raw", 10, 11, 9, close, 100, "demo")
            for i, close in enumerate([10, 10.4, 10.2, 10.5], 2)
        ]
        store.upsert_prices(self.rows)

    def test_grounded_answer(self):
        answer, trace, _ = runner.ask_once(model([tool_call()], "涨幅77%"), "查涨幅")
        self.assertIn("+5.00%", answer)
        self.assertNotIn("77%", answer)
        data = trace[0][2]["data"]
        self.assertEqual((data["first_close"], data["last_close"]), (10, 10.5))
        self.assertAlmostEqual(data["rate"], 0.05)

    def test_missing_evidence_and_concept(self):
        client = Mock()
        client.complete.return_value = ({"content": "上涨77%"}, {})
        answer, trace, _ = runner.ask_once(client, "查行情")
        self.assertIn("待查询", answer)
        self.assertNotIn("77%", answer)
        self.assertEqual(trace, [])
        client.complete.return_value = ({"content": "复权是对价格序列的调整。"}, {})
        self.assertIn("价格序列", runner.ask_once(client, "什么是复权")[0])

    def test_requested_daily_view_uses_local_data(self):
        answer = runner.ask_once(model([tool_call()], "错误转述 77%"), "列出每日收盘价")[0]
        self.assertIn("2026-03-03 收盘 10.40 元", answer)
        self.assertNotIn("77%", answer)

    def test_empty_single_and_failed_query(self):
        for call, expected in [(tool_call(adjustment="qfq"), "没有匹配"),
                               (tool_call(end="2026-03-02"), "至少两个")]:
            answer = runner.ask_once(model([call], "涨幅77%"), "查")[0]
            self.assertIn(expected, answer)
            self.assertNotIn("77%", answer)
        with patch.object(registry, "get_prices", side_effect=OSError):
            answer = runner.ask_once(model([tool_call()], "涨幅77%"), "查")[0]
            self.assertIn("失败", answer)
            self.assertNotIn("77%", answer)

    def test_preflight_rejects_entire_batch(self):
        bad_name = tool_call("b")
        bad_name["function"]["name"] = "other"
        for bad in [tool_call(), tool_call(" "), bad_name, {}, tool_call("b", extra="x"),
                    tool_call("b", start="2026-02-30"), tool_call("b", adjustment="hfq")]:
            with self.subTest(bad=bad), patch.object(runner, "invoke") as spy:
                with self.assertRaises(ValueError):
                    runner.ask_once(model([tool_call(), bad]), "查")
                spy.assert_not_called()

    def test_dedup_and_call_ids(self):
        calls = [tool_call(), tool_call("b", symbol=" 000001.sz "), tool_call("c", adjustment="RAW"),
                 tool_call("d", end="2026-03-03")]
        client = model(calls)
        with patch.object(registry, "get_prices", wraps=store.get_prices) as read:
            answer, trace, _ = runner.ask_once(client, "比较")
            self.assertEqual(read.call_count, 2)
        self.assertEqual(len(trace), 4)
        self.assertEqual(answer.count("+5.00%"), 1)
        messages = client.complete.call_args.args[0]
        self.assertEqual([m["tool_call_id"] for m in messages[3:]], list("abcd"))
        self.assertEqual([json.loads(m["content"])["data"]["count"] for m in messages[3:]], [4, 4, 4, 2])

    def test_fifth_request_blocked_before_io(self):
        with patch.object(runner, "invoke") as spy:
            with self.assertRaisesRegex(ValueError, "最多允许 4"):
                runner.ask_once(model([tool_call(str(i)) for i in range(5)]), "查")
            spy.assert_not_called()

    def test_60_and_61_closes(self):
        for n in (60, 61):
            rows = [
                ("000002.SZ", (date(2026, 1, 1) + timedelta(days=i)).isoformat(),
                 "raw", 100, 200, 90, 100 + i, 1, "fixture")
                for i in range(n)
            ]
            store.upsert_prices(rows)
            call = tool_call(symbol="000002.SZ", start="2026-01-01", end="2026-04-01")
            answer, trace, _ = runner.ask_once(model([call], "daily"), "明细")
            data = trace[0][2]["data"]
            self.assertEqual(len(data["closes"]), 60)
            self.assertEqual(data["omitted"], n - 60)
            self.assertEqual(data["first_close"], 100)
            self.assertIn(f"+{n - 1}.00%", answer)
            self.assertEqual("省略 1 条" in answer, n == 61)

    def test_nonstream_and_context(self):
        client = LLMClient(stream=False)
        session = ChatSession(client, self.history)
        with patch.object(client, "_post", return_value=response()) as post:
            for _ in range(7):
                session.ask("问", lambda _: None)
        payload = post.call_args.args[0]
        self.assertFalse(payload["stream"])
        self.assertNotIn("stream_options", payload)
        self.assertEqual(len(payload["messages"]), 12)
        self.assertEqual(len(load_history(self.history)), 14)

    def test_nonstream_truncation(self):
        client = LLMClient(stream=False)
        session = ChatSession(client, self.history)
        with patch.object(client, "_post", return_value=response(reason="length")):
            with self.assertRaises(ValueError):
                session.ask("问", self.fail)
        self.assertFalse(self.history.exists())
        self.assertEqual(session.request_count, 0)

    def test_stream_completeness(self):
        client = LLMClient(stream=True)
        session = ChatSession(client, self.history)
        text = 'data: {"choices":[{"delta":{"content":"答"}}]}'
        stop = 'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}'
        counts = 'data: {"choices":[],"usage":{"prompt_tokens":5,"completion_tokens":2}}'
        done = "data: [DONE]"
        for lines in [(text, stop), (text, done), (text, stop.replace("stop", "length"), done),
                      (text, "data: {", stop, done), (text, 'data: {"error":{}}', done)]:
            with self.subTest(lines=lines), patch.object(client, "_post", return_value=response(*lines)):
                with self.assertRaises(IncompleteStreamError):
                    session.ask("问", lambda _: None)
                self.assertEqual(session.request_count, 0)
                self.assertFalse(self.history.exists())
                self.assertEqual(len(session.messages), 1)
        with patch.object(client, "_post", return_value=response(text, stop, counts, done)):
            turn = session.ask("问", lambda _: None)
        self.assertEqual((turn.input_tokens, turn.output_tokens), (5, 2))
        self.assertEqual(len(load_history(self.history)), 2)

    def test_clear_failed_then_restart(self):
        client = LLMClient(stream=False)
        session = ChatSession(client, self.history)
        with patch.object(client, "_post", return_value=response()):
            session.ask("旧问题", lambda _: None)
        before = self.history.read_bytes()
        output = io.StringIO()
        with patch.object(cli, "ChatSession", return_value=session), redirect_stdout(output), \
                patch("builtins.input", side_effect=["clear", "exit"]), \
                patch.object(Path, "replace", side_effect=PermissionError("test")):
            cli.main()
        self.assertIn("清空失败", output.getvalue())
        self.assertNotIn("已清空", output.getvalue())
        self.assertEqual(self.history.read_bytes(), before)
        self.assertEqual(session.messages, ChatSession(client, self.history).messages)
        self.assertFalse(self.history.with_suffix(".json.tmp").exists())
        session.clear()
        self.assertEqual(len(ChatSession(client, self.history).messages), 1)
        self.assertFalse(self.history.with_suffix(".json.tmp").exists())

    def test_usage_missing_malformed_and_zero(self):
        client = LLMClient(stream=False)
        for value in [None, "9", -1, True, 1.2, [], 0]:
            usage = dict(total_tokens=value, prompt_tokens=value, completion_tokens=value)
            output = io.StringIO()
            with redirect_stdout(output), patch.object(client, "_post", return_value=response(usage=usage)):
                cli.run_ask(client, "概念")
                cli.run_turn(ChatSession(client, self.history), "问题")
            self.assertEqual(output.getvalue().count("统计不完整"), 0 if value == 0 else 2)
            self.assertIn("已收到", output.getvalue())

    def test_local_start_without_model_config(self):
        project = Path(__file__).resolve().parents[1]
        for name in ("main.py", "llm.py", "config.py"):
            shutil.copy(project / name, self.root)
        shutil.copytree(project / "stock_agent", self.root / "stock_agent",
                        ignore=shutil.ignore_patterns("__pycache__"))
        commands = "help\nprices 000001.SZ 2026-03-02 2026-03-05 raw\n问\nask 查\ntokens\nexit\n"
        env = dict(os.environ, LLM_API_KEY="", LLM_API_URL="", LLM_MODEL="", PYTHONUTF8="1")
        # 在没有 .env 的项目副本中验证默认值，不受开发机流式偏好影响。
        env.pop("LLM_STREAM", None)
        probe = "from llm import LLMClient; print(LLMClient().stream)"
        for setting, expected in [(None, "False"), ("false", "False"), ("true", "True")]:
            with self.subTest(setting=setting):
                result = subprocess.run(
                    [sys.executable, "-B", "-c", probe], cwd=self.root,
                    env=env if setting is None else dict(env, LLM_STREAM=setting),
                    capture_output=True, text=True, timeout=10, check=True,
                )
                self.assertEqual(result.stdout.strip(), expected)
        proc = subprocess.run([sys.executable, "-B", "main.py"], cwd=self.root, env=env,
                              input=commands, capture_output=True, encoding="utf-8", timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("+5.00%", proc.stdout)
        self.assertEqual(proc.stdout.count("LLM_API_KEY"), 2)
        self.assertIn("对话结束", proc.stdout)
        self.assertFalse(self.history.exists())
