"""sau_backend 的资源回收回归测试。"""
import sqlite3
import unittest
from queue import Queue
from unittest.mock import patch

import sau_backend


class SseStreamTests(unittest.TestCase):
    """回归：login() 里的 on_close() 从未被调用，active_queues 只增不减；
    sse_stream 的 while True 也没有退出条件。"""

    def setUp(self):
        sau_backend.active_queues.clear()

    def test_stream_ends_on_terminal_message(self):
        q = Queue()
        q.put("二维码内容")
        q.put("200")
        sau_backend.active_queues["acct"] = q

        chunks = list(sau_backend.sse_stream("acct", q))

        self.assertEqual(chunks, ["data: 二维码内容\n\n", "data: 200\n\n"])
        self.assertNotIn("acct", sau_backend.active_queues)

    def test_stream_ends_on_failure_message(self):
        q = Queue()
        q.put("500")
        sau_backend.active_queues["acct"] = q

        list(sau_backend.sse_stream("acct", q))

        self.assertNotIn("acct", sau_backend.active_queues)

    def test_queue_is_released_when_client_disconnects(self):
        """客户端断开时 Flask 会关闭生成器，队列同样必须被摘掉。"""
        q = Queue()
        q.put("二维码内容")
        sau_backend.active_queues["acct"] = q

        stream = sau_backend.sse_stream("acct", q)
        next(stream)
        self.assertIn("acct", sau_backend.active_queues)
        stream.close()

        self.assertNotIn("acct", sau_backend.active_queues)


class LoginValidationTests(unittest.TestCase):
    def setUp(self):
        sau_backend.active_queues.clear()

    def test_unsupported_type_is_rejected(self):
        """回归：不支持的 type 原先会让 SSE 永远挂着。"""
        with sau_backend.app.test_client() as client:
            self.assertEqual(client.get("/login?type=9&id=a").status_code, 400)
        self.assertEqual(sau_backend.active_queues, {})

    def test_missing_id_is_rejected(self):
        with sau_backend.app.test_client() as client:
            self.assertEqual(client.get("/login?type=1").status_code, 400)
        self.assertEqual(sau_backend.active_queues, {})


class DbConnectionTests(unittest.TestCase):
    """回归：`with sqlite3.connect(...)` 只管事务不管连接，8 处全都没关。"""

    def test_connection_is_closed_after_use(self):
        with patch.object(sau_backend, "DB_PATH", ":memory:"):
            with sau_backend.db_connection() as conn:
                conn.execute("CREATE TABLE t (a INTEGER)")
                held = conn
        with self.assertRaises(sqlite3.ProgrammingError):
            held.execute("SELECT 1")

    def test_connection_is_closed_even_on_error(self):
        with patch.object(sau_backend, "DB_PATH", ":memory:"):
            with self.assertRaises(ValueError):
                with sau_backend.db_connection() as conn:
                    held = conn
                    raise ValueError("boom")
        with self.assertRaises(sqlite3.ProgrammingError):
            held.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
