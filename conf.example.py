from pathlib import Path

BASE_DIR = Path(__file__).parent.resolve()
XHS_SERVER = "http://127.0.0.1:11901"  # only used by xhs-related flows
LOCAL_CHROME_PATH = ""  # optional, e.g. C:/Program Files/Google/Chrome/Application/chrome.exe
LOCAL_CHROME_HEADLESS = True  # default headless behavior for uploader/examples
DEBUG_MODE = True  # default debug behavior
# Optional proxy for the YouTube uploader. Where youtube.com is blocked, direct
# connections time out and the (patchright) chromium does NOT use the system proxy.
# Point this at your local proxy port, e.g. "http://127.0.0.1:7890". None = no proxy.
YT_PROXY = None

# ---------------- Web 后端（sau_backend.py）----------------
# 监听地址。默认只绑回环地址：后端没有用户体系，任何能访问它的人都能
# 通过 /getAccounts + /downloadCookie 把你所有平台的登录 cookie 下载走。
# 要暴露到局域网/公网，必须同时设置 API_TOKEN，否则启动会被拒绝。
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 5409

# 访问令牌。留空 = 不校验（仅在 SERVER_HOST 为回环地址时允许）。
# 前端通过 Authorization: Bearer <token> 头发送；EventSource / <img> 这类
# 无法带头的请求可以用 ?token=<token> 查询参数。
# 生成方式：python -c "import secrets; print(secrets.token_urlsafe(32))"
API_TOKEN = ""

# 允许跨域的前端来源。绝对不要填 "*"：那等于允许任意网页读取你的 cookie 文件。
CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5409",
    "http://127.0.0.1:5409",
]
