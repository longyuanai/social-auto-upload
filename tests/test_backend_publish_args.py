"""sau_backend 发布接口的参数传递回归测试。

这些用例锁住两个曾经的线上 bug：
1. /postVideoBatch 少传一个位置参数，导致 productLink 被当成封面路径；
2. postVideo.py 把 start_days 传到了 generate_schedule_time_next_day 的 timestamps 位上。
"""
import datetime
import unittest
from unittest.mock import patch

import sau_backend
from utils.files_times import generate_schedule_time_next_day


PAYLOAD = {
    "fileList": ["a.mp4"],
    "accountList": ["acc.json"],
    "type": 3,
    "title": "标题",
    "tags": ["tag"],
    "category": 0,
    "enableTimer": False,
    "thumbnail": "COVER.png",
    "productLink": "LINK",
    "productTitle": "PRODUCT",
}


class DouyinPublishArgsTests(unittest.TestCase):
    """抖音发布必须把封面/商品链接/商品标题分别送到正确的形参上。"""

    def _capture(self, url, payload):
        with patch("sau_backend.post_video_DouYin") as mock_post:
            with sau_backend.app.test_client() as client:
                response = client.post(url, json=payload)
        self.assertEqual(response.status_code, 200, response.data)
        mock_post.assert_called_once()
        return mock_post.call_args

    def test_post_video_passes_douyin_fields(self):
        _, kwargs = self._capture("/postVideo", PAYLOAD)
        self.assertEqual(kwargs["thumbnail_path"], "COVER.png")
        self.assertEqual(kwargs["productLink"], "LINK")
        self.assertEqual(kwargs["productTitle"], "PRODUCT")

    def test_post_video_batch_passes_douyin_fields(self):
        """回归：批量接口曾漏传 thumbnail_path，导致三个参数整体左移一位。"""
        _, kwargs = self._capture("/postVideoBatch", [PAYLOAD])
        self.assertEqual(kwargs["thumbnail_path"], "COVER.png")
        self.assertEqual(kwargs["productLink"], "LINK")
        self.assertEqual(kwargs["productTitle"], "PRODUCT")

    def test_both_endpoints_agree(self):
        """两个端点对同一份 payload 必须产生同样的调用。"""
        single = self._capture("/postVideo", PAYLOAD)[1]
        batch = self._capture("/postVideoBatch", [PAYLOAD])[1]
        self.assertEqual(single, batch)


class ScheduleStartDaysTests(unittest.TestCase):
    def test_start_days_shifts_the_first_publish_date(self):
        """回归：start_days 曾落到 timestamps 形参上，天数被忽略且返回 int。"""
        base = generate_schedule_time_next_day(1, 1, [6])[0]
        delayed = generate_schedule_time_next_day(1, 1, [6], start_days=3)[0]
        self.assertIsInstance(delayed, datetime.datetime)
        self.assertEqual((delayed - base).days, 3)

    def test_positional_start_days_is_rejected(self):
        """timestamps / start_days 已改为仅限关键字，位置传参必须直接报错而不是静默错位。"""
        with self.assertRaises(TypeError):
            generate_schedule_time_next_day(1, 1, [6], 3)


class MediaDownloadTests(unittest.TestCase):
    def test_download_route_is_registered(self):
        """回归：前端 material.js 一直请求 /download/<file>，后端此前没有该路由。"""
        rules = {rule.rule for rule in sau_backend.app.url_map.iter_rules()}
        self.assertIn("/download/<path:filename>", rules)

    def test_download_rejects_path_traversal(self):
        with sau_backend.app.test_client() as client:
            for bad in ("/download/../../etc/passwd", "/getFile?filename=../conf.py",
                        "/getFile?filename=/etc/passwd"):
                self.assertEqual(client.get(bad).status_code, 400, bad)


if __name__ == "__main__":
    unittest.main()


class BatchEndpointRobustnessTests(unittest.TestCase):
    """回归：/postVideoBatch 原先没有 try/except 也没有 case _ 兜底。"""

    def test_unsupported_type_returns_400_json(self):
        payload = dict(PAYLOAD, type=99)
        with sau_backend.app.test_client() as client:
            resp = client.post("/postVideoBatch", json=[payload])
        self.assertEqual(resp.status_code, 400)
        self.assertIn("不支持的平台类型", resp.get_json()["msg"])

    def test_upload_failure_returns_500_json_not_html(self):
        with patch("sau_backend.post_video_DouYin", side_effect=RuntimeError("上传失败")):
            with sau_backend.app.test_client() as client:
                resp = client.post("/postVideoBatch", json=[PAYLOAD])
        self.assertEqual(resp.status_code, 500)
        self.assertEqual(resp.headers["Content-Type"].split(";")[0], "application/json")
        self.assertIn("上传失败", resp.get_json()["msg"])

    def test_empty_list_is_rejected(self):
        with sau_backend.app.test_client() as client:
            self.assertEqual(client.post("/postVideoBatch", json=[]).status_code, 400)
