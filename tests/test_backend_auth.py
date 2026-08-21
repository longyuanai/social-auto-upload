"""sau_backend 鉴权与 CORS 的安全回归测试。

背景：后端原先没有任何鉴权，且 CORS(app) 等于 Access-Control-Allow-Origin: *，
任何网页都能 /getAccounts 拿到 filePath 再 /downloadCookie 把登录态下载走。
"""
import unittest
from unittest.mock import patch

import sau_backend


TOKEN = "test-token-abc123"


class TokenAuthTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(sau_backend, "API_TOKEN", TOKEN)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = sau_backend.app.test_client()

    def test_unauthenticated_request_is_rejected(self):
        for url in ("/getAccounts", "/getFiles", "/downloadCookie?filePath=x.json"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 401)

    def test_cookie_download_requires_token(self):
        """最关键的一条：cookie 文件不能在无令牌时被下载。"""
        self.assertEqual(self.client.get("/downloadCookie?filePath=any.json").status_code, 401)

    def test_bearer_header_is_accepted(self):
        resp = self.client.get("/getFiles", headers={"Authorization": f"Bearer {TOKEN}"})
        self.assertNotEqual(resp.status_code, 401)

    def test_x_api_token_header_is_accepted(self):
        resp = self.client.get("/getFiles", headers={"X-API-Token": TOKEN})
        self.assertNotEqual(resp.status_code, 401)

    def test_query_param_is_accepted_for_header_less_requests(self):
        """EventSource / <img src> 带不了请求头，必须支持 ?token=。"""
        resp = self.client.get(f"/getFiles?token={TOKEN}")
        self.assertNotEqual(resp.status_code, 401)

    def test_wrong_token_is_rejected(self):
        resp = self.client.get("/getFiles", headers={"Authorization": "Bearer wrong"})
        self.assertEqual(resp.status_code, 401)

    def test_static_endpoints_stay_public(self):
        """前端页面本身不需要令牌，否则浏览器根本打不开。"""
        self.assertNotEqual(self.client.get("/vite.svg").status_code, 401)

    def test_no_token_configured_means_no_check(self):
        """未配置令牌时保持原有行为（此时只监听回环地址）。"""
        with patch.object(sau_backend, "API_TOKEN", ""):
            self.assertNotEqual(sau_backend.app.test_client().get("/getFiles").status_code, 401)


class CorsTests(unittest.TestCase):
    def test_arbitrary_origin_is_not_allowed(self):
        """回归：原先是 CORS(app)，任意站点都能读响应。"""
        resp = sau_backend.app.test_client().get(
            "/getFiles", headers={"Origin": "https://evil.example"}
        )
        self.assertNotEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
        self.assertNotEqual(resp.headers.get("Access-Control-Allow-Origin"), "https://evil.example")

    def test_configured_origin_is_allowed(self):
        resp = sau_backend.app.test_client().get(
            "/getFiles", headers={"Origin": "http://localhost:5173"}
        )
        self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "http://localhost:5173")


class CsrfTests(unittest.TestCase):
    def test_delete_endpoints_reject_get(self):
        """回归：删除曾是 GET，一个 <img src> 就能删号删文件。"""
        client = sau_backend.app.test_client()
        self.assertEqual(client.get("/deleteFile?id=1").status_code, 405)
        self.assertEqual(client.get("/deleteAccount?id=1").status_code, 405)


class StartupGuardTests(unittest.TestCase):
    def test_loopback_detection(self):
        self.assertTrue(sau_backend._is_loopback("127.0.0.1"))
        self.assertTrue(sau_backend._is_loopback("localhost"))
        self.assertTrue(sau_backend._is_loopback("::1"))
        self.assertFalse(sau_backend._is_loopback("0.0.0.0"))
        self.assertFalse(sau_backend._is_loopback("192.168.1.10"))


if __name__ == "__main__":
    unittest.main()
