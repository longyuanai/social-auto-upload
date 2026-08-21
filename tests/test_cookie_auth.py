"""myUtils.auth 的 cookie 校验行为测试。

回归背景：四个 cookie_auth_* 原先用裸 `except:` 兜住等待超时，于是任何异常
（浏览器起不来、选择器写错、网络中断，乃至 KeyboardInterrupt）都会被当成
"等不到登录提示 = cookie 有效"，返回 True。这类假阳性会让后续上传在真正开始
之后才失败。同时成功路径从不关闭浏览器，只有失败路径关。
"""
import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from playwright.async_api import TimeoutError as PlaywrightTimeoutError

import myUtils.auth as auth


class FakePlaywright:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def make_page(**behaviour):
    page = MagicMock()
    page.goto = AsyncMock()
    page.wait_for_url = AsyncMock(side_effect=behaviour.get("wait_for_url"))
    page.wait_for_selector = AsyncMock(side_effect=behaviour.get("wait_for_selector"))

    text_locator = MagicMock()
    text_locator.wait_for = AsyncMock(side_effect=behaviour.get("text_wait_for"))
    text_locator.count = AsyncMock(return_value=behaviour.get("text_count", 0))
    page.get_by_text = MagicMock(return_value=text_locator)
    return page


class CookieAuthTests(unittest.TestCase):
    def run_auth(self, func, page):
        browser = MagicMock()
        browser.close = AsyncMock()
        with patch.object(auth, "async_playwright", return_value=FakePlaywright()):
            with patch.object(auth, "_open_page", new=AsyncMock(return_value=(browser, page))):
                result = asyncio.run(func("cookie.json"))
        return result, browser

    def test_douyin_valid_when_login_prompt_never_appears(self):
        page = make_page(text_wait_for=PlaywrightTimeoutError("timeout"))
        result, browser = self.run_auth(auth.cookie_auth_douyin, page)
        self.assertTrue(result)
        browser.close.assert_awaited_once()

    def test_douyin_invalid_when_login_prompt_appears(self):
        page = make_page()
        result, _ = self.run_auth(auth.cookie_auth_douyin, page)
        self.assertFalse(result)

    def test_douyin_unexpected_error_is_not_reported_as_valid(self):
        """回归：裸 except 会把这种情况当成 cookie 有效。"""
        page = make_page(text_wait_for=RuntimeError("browser crashed"))
        browser = MagicMock()
        browser.close = AsyncMock()
        with patch.object(auth, "async_playwright", return_value=FakePlaywright()):
            with patch.object(auth, "_open_page", new=AsyncMock(return_value=(browser, page))):
                with self.assertRaises(RuntimeError):
                    asyncio.run(auth.cookie_auth_douyin("cookie.json"))
        browser.close.assert_awaited_once()

    def test_tencent_valid_when_selector_times_out(self):
        page = make_page(wait_for_selector=PlaywrightTimeoutError("timeout"))
        result, browser = self.run_auth(auth.cookie_auth_tencent, page)
        self.assertTrue(result)
        browser.close.assert_awaited_once()

    def test_tencent_invalid_when_selector_found(self):
        page = make_page()
        result, _ = self.run_auth(auth.cookie_auth_tencent, page)
        self.assertFalse(result)

    def test_tencent_unexpected_error_is_not_reported_as_valid(self):
        page = make_page(wait_for_selector=RuntimeError("boom"))
        browser = MagicMock()
        browser.close = AsyncMock()
        with patch.object(auth, "async_playwright", return_value=FakePlaywright()):
            with patch.object(auth, "_open_page", new=AsyncMock(return_value=(browser, page))):
                with self.assertRaises(RuntimeError):
                    asyncio.run(auth.cookie_auth_tencent("cookie.json"))

    def test_kuaishou_valid_when_selector_times_out(self):
        page = make_page(wait_for_selector=PlaywrightTimeoutError("timeout"))
        result, browser = self.run_auth(auth.cookie_auth_ks, page)
        self.assertTrue(result)
        browser.close.assert_awaited_once()

    def test_xhs_invalid_when_url_times_out(self):
        page = make_page(wait_for_url=PlaywrightTimeoutError("timeout"))
        result, browser = self.run_auth(auth.cookie_auth_xhs, page)
        self.assertFalse(result)
        browser.close.assert_awaited_once()

    def test_xhs_invalid_when_login_text_present(self):
        page = make_page(text_count=1)
        result, _ = self.run_auth(auth.cookie_auth_xhs, page)
        self.assertFalse(result)

    def test_xhs_valid_when_no_login_text(self):
        page = make_page(text_count=0)
        result, browser = self.run_auth(auth.cookie_auth_xhs, page)
        self.assertTrue(result)
        browser.close.assert_awaited_once()

    def test_browser_is_closed_on_every_path(self):
        """回归：原先只有失败分支 close，成功分支直接 return 把浏览器留着。"""
        for func, page in (
            (auth.cookie_auth_douyin, make_page(text_wait_for=PlaywrightTimeoutError("t"))),
            (auth.cookie_auth_tencent, make_page(wait_for_selector=PlaywrightTimeoutError("t"))),
            (auth.cookie_auth_ks, make_page(wait_for_selector=PlaywrightTimeoutError("t"))),
            (auth.cookie_auth_xhs, make_page(text_count=0)),
        ):
            with self.subTest(func=func.__name__):
                _, browser = self.run_auth(func, page)
                browser.close.assert_awaited_once()


class CheckCookieDispatchTests(unittest.TestCase):
    def test_unknown_type_returns_false(self):
        self.assertFalse(asyncio.run(auth.check_cookie(99, "x.json")))


if __name__ == "__main__":
    unittest.main()
