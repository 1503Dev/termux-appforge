import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from appforge.api import DeepSeekClient
from appforge.errors import ApiError
from tests.fake_server import FakeDeepSeekServer


class ApiTests(unittest.TestCase):
    def test_chat_content(self):
        server = FakeDeepSeekServer([{"content": "你好，世界"}])
        with server:
            client = DeepSeekClient("sk-test", server.base_url, "deepseek-flash", timeout=10)
            result = client.chat([{"role": "user", "content": "hi"}])
            self.assertEqual(result.content, "你好，世界")
            self.assertFalse(result.tool_calls)
            self.assertEqual(result.usage["total_tokens"], 120)
            self.assertEqual(server.requests[0]["model"], "deepseek-flash")
            self.assertEqual(server.requests[0]["thinking"]["type"], "disabled")

    def test_tool_call_parsed(self):
        server = FakeDeepSeekServer([
            {"tool": {"name": "write_file", "args": {"path": "a.txt", "content": "x"}}}
        ])
        with server:
            client = DeepSeekClient("sk-test", server.base_url, timeout=10)
            result = client.chat([{"role": "user", "content": "hi"}], tools=[{"type": "function", "function": {"name": "write_file"}}])
            self.assertTrue(result.has_tool_calls)
            self.assertEqual(result.tool_calls[0]["function"]["name"], "write_file")
            self.assertEqual(json.loads(result.tool_calls[0]["function"]["arguments"])["path"], "a.txt")

    def test_connection_and_models(self):
        server = FakeDeepSeekServer([])
        with server:
            client = DeepSeekClient("sk-test", server.base_url, timeout=10)
            ok, message = client.check_connection()
            self.assertTrue(ok)
            self.assertIn("deepseek-flash", message)

    def test_auth_error_not_retryable(self):
        class AuthErrorClient(DeepSeekClient):
            def _request_json(self, method, url, payload=None, timeout=None):
                raise ApiError("bad key", status=401, retryable=False)

        client = AuthErrorClient("sk-test", "http://127.0.0.1:1", max_retries=3)
        with self.assertRaises(ApiError) as ctx:
            client.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(ctx.exception.status, 401)

    def test_retry_then_success(self):
        class FlakyClient(DeepSeekClient):
            def __init__(self, *args, **kwargs):
                DeepSeekClient.__init__(self, *args, **kwargs)
                self.calls = 0

            def _request_json(self, method, url, payload=None, timeout=None):
                self.calls += 1
                if self.calls == 1:
                    raise ApiError("temporary", status=503, retryable=True)
                return {
                    "model": "deepseek-flash",
                    "choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                    "usage": {"total_tokens": 3},
                }

        client = FlakyClient("sk-test", "http://127.0.0.1:1", max_retries=2)
        result = client.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(result.content, "ok")
        self.assertEqual(client.calls, 2)

    def test_truncated_flag(self):
        server = FakeDeepSeekServer([{"content": "partial"}])
        with server:
            # 修改 fake 的 finish_reason 不容易，这里直接测解析器
            client = DeepSeekClient("sk-test", server.base_url, timeout=10)
            result = client._parse_response({
                "model": "deepseek-flash",
                "choices": [{"message": {"role": "assistant", "content": "x"}, "finish_reason": "length"}],
                "usage": {"total_tokens": 1},
            })
            self.assertTrue(result.truncated)


if __name__ == "__main__":
    unittest.main()
