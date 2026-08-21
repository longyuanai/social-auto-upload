from pathlib import Path

from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

from conf import BASE_DIR, LOCAL_CHROME_HEADLESS
from utils.base_social_media import set_init_script
from utils.log import tencent_logger, kuaishou_logger, douyin_logger, xiaohongshu_logger


async def _open_page(playwright, account_file):
    """用已保存的登录态开一个页面，返回 (browser, page)。"""
    browser = await playwright.chromium.launch(headless=LOCAL_CHROME_HEADLESS)
    context = await browser.new_context(storage_state=account_file)
    context = await set_init_script(context)
    page = await context.new_page()
    return browser, page


async def cookie_auth_douyin(account_file):
    async with async_playwright() as playwright:
        browser, page = await _open_page(playwright, account_file)
        try:
            await page.goto("https://creator.douyin.com/creator-micro/content/upload")
            try:
                await page.wait_for_url(
                    "https://creator.douyin.com/creator-micro/content/upload", timeout=5000
                )
            except PlaywrightTimeoutError:
                douyin_logger.error("[+] 等待5秒 cookie 失效")
                return False

            # 2024.06.17 抖音创作者中心改版：出现"扫码登录"即说明登录态已失效。
            # 等不到该文案（超时）才是 cookie 有效。
            try:
                await page.get_by_text("扫码登录").wait_for(timeout=5000)
            except PlaywrightTimeoutError:
                douyin_logger.success("[+] cookie 有效")
                return True
            douyin_logger.error("[+] cookie 失效，需要扫码登录")
            return False
        finally:
            await browser.close()


async def cookie_auth_tencent(account_file):
    async with async_playwright() as playwright:
        browser, page = await _open_page(playwright, account_file)
        try:
            await page.goto("https://channels.weixin.qq.com/platform/post/create")
            try:
                await page.wait_for_selector('div.title-name:has-text("微信小店")', timeout=5000)
            except PlaywrightTimeoutError:
                tencent_logger.success("[+] cookie 有效")
                return True
            tencent_logger.error("[+] 等待5秒 cookie 失效")
            return False
        finally:
            await browser.close()


async def cookie_auth_ks(account_file):
    async with async_playwright() as playwright:
        browser, page = await _open_page(playwright, account_file)
        try:
            await page.goto("https://cp.kuaishou.com/article/publish/video")
            try:
                await page.wait_for_selector(
                    "div.names div.container div.name:text('机构服务')", timeout=5000
                )
            except PlaywrightTimeoutError:
                kuaishou_logger.success("[+] cookie 有效")
                return True
            kuaishou_logger.info("[+] 等待5秒 cookie 失效")
            return False
        finally:
            await browser.close()


async def cookie_auth_xhs(account_file):
    async with async_playwright() as playwright:
        browser, page = await _open_page(playwright, account_file)
        try:
            await page.goto("https://creator.xiaohongshu.com/creator-micro/content/upload")
            try:
                await page.wait_for_url(
                    "https://creator.xiaohongshu.com/creator-micro/content/upload", timeout=5000
                )
            except PlaywrightTimeoutError:
                xiaohongshu_logger.error("[+] 等待5秒 cookie 失效")
                return False

            if await page.get_by_text('手机号登录').count() or await page.get_by_text('扫码登录').count():
                xiaohongshu_logger.error("[+] cookie 失效，需要重新登录")
                return False
            xiaohongshu_logger.success("[+] cookie 有效")
            return True
        finally:
            await browser.close()


async def check_cookie(type, file_path):
    match type:
        # 小红书
        case 1:
            return await cookie_auth_xhs(Path(BASE_DIR / "cookiesFile" / file_path))
        # 视频号
        case 2:
            return await cookie_auth_tencent(Path(BASE_DIR / "cookiesFile" / file_path))
        # 抖音
        case 3:
            return await cookie_auth_douyin(Path(BASE_DIR / "cookiesFile" / file_path))
        # 快手
        case 4:
            return await cookie_auth_ks(Path(BASE_DIR / "cookiesFile" / file_path))
        case _:
            return False
