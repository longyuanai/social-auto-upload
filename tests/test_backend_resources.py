"""sau_backend 的资源回收回归测试。"""
import sqlite3
import unittest
from queue import Queue
from unittest.mock import MagicMock, patch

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


class ValidAccountsConcurrencyTests(unittest.TestCase):
    """回归：cookie 校验原先是逐个 await，10 个账号要串行等 50 秒。"""

    def _rows(self, n):
        return [(i, 3, f"c{i}.json", f"user{i}", 1) for i in range(1, n + 1)]

    def test_checks_run_concurrently(self):
        import asyncio

        rows = self._rows(8)
        in_flight = 0
        peak = 0

        async def fake_check(account_type, file_path):
            nonlocal in_flight, peak
            in_flight += 1
            peak = max(peak, in_flight)
            await asyncio.sleep(0.02)
            in_flight -= 1
            return True

        conn = MagicMock()
        cursor = MagicMock()
        cursor.fetchall.return_value = rows
        conn.cursor.return_value = cursor

        with patch.object(sau_backend, "check_cookie", new=fake_check):
            with patch.object(sau_backend, "db_connection") as db:
                db.return_value.__enter__.return_value = conn
                with sau_backend.app.test_client() as client:
                    resp = client.get("/getValidAccounts")

        self.assertEqual(resp.status_code, 200)
        self.assertGreater(peak, 1, "cookie 校验仍然是串行的")
        self.assertLessEqual(peak, sau_backend.COOKIE_CHECK_CONCURRENCY, "并发未受限流约束")

    def test_one_failing_account_does_not_break_the_list(self):
        """单个账号校验抛异常不应让整个接口 500。"""
        rows = self._rows(3)

        async def fake_check(account_type, file_path):
            if file_path == "c2.json":
                raise RuntimeError("browser crashed")
            return True

        conn = MagicMock()
        cursor = MagicMock()
        cursor.fetchall.return_value = rows
        conn.cursor.return_value = cursor

        with patch.object(sau_backend, "check_cookie", new=fake_check):
            with patch.object(sau_backend, "db_connection") as db:
                db.return_value.__enter__.return_value = conn
                with sau_backend.app.test_client() as client:
                    resp = client.get("/getValidAccounts")

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()["data"]
        self.assertEqual([r[4] for r in data], [1, 0, 1])
