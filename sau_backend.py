import asyncio
import ipaddress
import os
import secrets
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from queue import Empty, Queue
from flask_cors import CORS
from myUtils.auth import check_cookie
from flask import Flask, request, jsonify, Response, render_template, send_from_directory
from werkzeug.utils import secure_filename
from conf import BASE_DIR
from myUtils.login import get_tencent_cookie, douyin_cookie_gen, get_ks_cookie, xiaohongshu_cookie_gen
from myUtils.postVideo import post_video_tencent, post_video_DouYin, post_video_ks, post_video_xhs

active_queues = {}
app = Flask(__name__)

# 这些配置项是后加的，老用户的 conf.py 里没有，用 getattr 取默认值以保持兼容。
import conf as _conf

# 环境变量优先于 conf.py，方便容器里注入而不必改配置文件。
SERVER_HOST = os.environ.get("SAU_HOST") or getattr(_conf, "SERVER_HOST", "127.0.0.1")
SERVER_PORT = int(os.environ.get("SAU_PORT") or getattr(_conf, "SERVER_PORT", 5409))
API_TOKEN = (os.environ.get("SAU_API_TOKEN") or getattr(_conf, "API_TOKEN", "") or "").strip()
CORS_ORIGINS = getattr(_conf, "CORS_ORIGINS", [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5409",
    "http://127.0.0.1:5409",
])

# 只允许白名单来源跨域。原先是 CORS(app)，即 Access-Control-Allow-Origin: *，
# 而所有接口都不需要凭据，等于任何网页都能读 /getAccounts 再把
# /downloadCookie 里的登录态整个下载走。
CORS(app, origins=CORS_ORIGINS, supports_credentials=True)

# 不需要令牌的端点（纯静态资源）
PUBLIC_ENDPOINTS = {"index", "custom_static", "favicon", "vite_svg", "static"}


def _request_token():
    """按 Authorization 头 -> X-API-Token 头 -> ?token= 的顺序取令牌。

    EventSource 和 <img src> 没法带自定义头，所以必须保留查询参数这条路。
    """
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        return header[len("Bearer "):].strip()
    return (request.headers.get("X-API-Token") or request.args.get("token") or "").strip()


@app.before_request
def require_token():
    if not API_TOKEN:
        # 未配置令牌：仅回环地址可用，见文件末尾的启动校验
        return None
    if request.method == "OPTIONS" or request.endpoint in PUBLIC_ENDPOINTS:
        return None
    if secrets.compare_digest(_request_token(), API_TOKEN):
        return None
    return jsonify({"code": 401, "msg": "未授权：缺少或错误的访问令牌", "data": None}), 401

# 限制上传文件大小为160MB
app.config['MAX_CONTENT_LENGTH'] = 160 * 1024 * 1024


DB_PATH = Path(BASE_DIR / "db" / "database.db")


@contextmanager
def db_connection():
    """带连接关闭的 sqlite 上下文。

    sqlite3 的 `with conn` 只负责提交/回滚事务，并不关闭连接。原先 8 处
    直接写 `with sqlite3.connect(...)`，每个请求都会漏一个连接，长跑会把
    文件描述符耗光。
    """
    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


# 获取当前目录（假设 index.html 和 assets 在这里）
current_dir = os.path.dirname(os.path.abspath(__file__))

# 处理所有静态资源请求（未来打包用）
@app.route('/assets/<filename>')
def custom_static(filename):
    return send_from_directory(os.path.join(current_dir, 'assets'), filename)

# 处理 favicon.ico 静态资源（未来打包用）
@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(current_dir, 'assets'), 'vite.svg')

@app.route('/vite.svg')
def vite_svg():
    return send_from_directory(os.path.join(current_dir, 'assets'), 'vite.svg')

# （未来打包用）
@app.route('/')
def index():  # put application's code here
    return send_from_directory(current_dir, 'index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({
            "code": 400,
            "data": None,
            "msg": "No file part in the request"
        }), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({
            "code": 400,
            "data": None,
            "msg": "No selected file"
        }), 400
    try:
        # 保存文件到指定位置
        uuid_v1 = uuid.uuid1()
        print(f"UUID v1: {uuid_v1}")
        safe_name = secure_filename(file.filename)
        if not safe_name:
            return jsonify({"code": 400, "data": None, "msg": "Invalid filename"}), 400
        filepath = Path(BASE_DIR / "videoFile" / f"{uuid_v1}_{safe_name}")
        file.save(filepath)
        return jsonify({"code":200,"msg": "File uploaded successfully", "data": f"{uuid_v1}_{safe_name}"}), 200
    except Exception as e:
        return jsonify({"code":500,"msg": str(e),"data":None}), 500

def resolve_media_file(filename):
    """把用户传入的文件名解析到 videoFile 目录内。

    只做字符串黑名单（'..'、前导 '/'）挡不住绝对路径、Windows 反斜杠和软链接，
    这里统一改成 resolve() 之后校验是否仍在 videoFile 之内。
    """
    base = Path(BASE_DIR / "videoFile").resolve()
    target = (base / filename).resolve()
    if not target.is_relative_to(base):
        raise ValueError("非法文件路径")
    return target


@app.route('/getFile', methods=['GET'])
def get_file():
    # 获取 filename 参数
    filename = request.args.get('filename')

    if not filename:
        return jsonify({"code": 400, "msg": "filename is required", "data": None}), 400

    try:
        target = resolve_media_file(filename)
    except ValueError:
        return jsonify({"code": 400, "msg": "Invalid filename", "data": None}), 400

    if not target.is_file():
        return jsonify({"code": 404, "msg": "File not found", "data": None}), 404

    # 返回文件
    return send_from_directory(str(target.parent), target.name)


@app.route('/download/<path:filename>', methods=['GET'])
def download_file(filename):
    """下载素材。前端 material.js 的 downloadMaterial 一直指向这个地址，之前后端没实现，点了就是 404。"""
    try:
        target = resolve_media_file(filename)
    except ValueError:
        return jsonify({"code": 400, "msg": "Invalid filename", "data": None}), 400

    if not target.is_file():
        return jsonify({"code": 404, "msg": "File not found", "data": None}), 404

    return send_from_directory(str(target.parent), target.name, as_attachment=True)


@app.route('/uploadSave', methods=['POST'])
def upload_save():
    if 'file' not in request.files:
        return jsonify({
            "code": 400,
            "data": None,
            "msg": "No file part in the request"
        }), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({
            "code": 400,
            "data": None,
            "msg": "No selected file"
        }), 400

    # 获取表单中的自定义文件名（可选）
    custom_filename = request.form.get('filename', None)
    if custom_filename:
        filename = secure_filename(custom_filename + "." + file.filename.split('.')[-1])
    else:
        filename = secure_filename(file.filename)
    if not filename:
        return jsonify({"code": 400, "data": None, "msg": "Invalid filename"}), 400

    try:
        # 生成 UUID v1
        uuid_v1 = uuid.uuid1()
        print(f"UUID v1: {uuid_v1}")

        # 构造文件名和路径
        final_filename = f"{uuid_v1}_{filename}"
        filepath = Path(BASE_DIR / "videoFile" / f"{uuid_v1}_{filename}")

        # 保存文件
        file.save(filepath)

        with db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                                INSERT INTO file_records (filename, filesize, file_path)
            VALUES (?, ?, ?)
                                ''', (filename, round(float(os.path.getsize(filepath)) / (1024 * 1024),2), final_filename))
            conn.commit()
            print("✅ 上传文件已记录")

        return jsonify({
            "code": 200,
            "msg": "File uploaded and saved successfully",
            "data": {
                "filename": filename,
                "filepath": final_filename
            }
        }), 200

    except Exception as e:
        print(f"Upload failed: {e}")
        return jsonify({
            "code": 500,
            "msg": f"upload failed: {e}",
            "data": None
        }), 500

@app.route('/getFiles', methods=['GET'])
def get_all_files():
    try:
        # 使用 with 自动管理数据库连接
        with db_connection() as conn:
            conn.row_factory = sqlite3.Row  # 允许通过列名访问结果
            cursor = conn.cursor()

            # 查询所有记录
            cursor.execute("SELECT * FROM file_records")
            rows = cursor.fetchall()

            # 将结果转为字典列表，并提取UUID
            data = []
            for row in rows:
                row_dict = dict(row)
                # 从 file_path 中提取 UUID (文件名的第一部分，下划线前)
                if row_dict.get('file_path'):
                    file_path_parts = row_dict['file_path'].split('_', 1)  # 只分割第一个下划线
                    if len(file_path_parts) > 0:
                        row_dict['uuid'] = file_path_parts[0]  # UUID 部分
                    else:
                        row_dict['uuid'] = ''
                else:
                    row_dict['uuid'] = ''
                data.append(row_dict)

            return jsonify({
                "code": 200,
                "msg": "success",
                "data": data
            }), 200
    except Exception as e:
        print(f"获取文件列表时出错: {e}")
        return jsonify({
            "code": 500,
            "msg": "get file failed!",
            "data": None
        }), 500


@app.route("/getAccounts", methods=['GET'])
def getAccounts():
    """快速获取所有账号信息，不进行cookie验证"""
    try:
        with db_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('''
            SELECT * FROM user_info''')
            rows = cursor.fetchall()
            rows_list = [list(row) for row in rows]

            print("\n📋 当前数据表内容（快速获取）：")
            for row in rows:
                print(row)

            return jsonify(
                {
                    "code": 200,
                    "msg": None,
                    "data": rows_list
                }), 200
    except Exception as e:
        print(f"获取账号列表时出错: {str(e)}")
        return jsonify({
            "code": 500,
            "msg": f"获取账号列表失败: {str(e)}",
            "data": None
        }), 500


# 每个 cookie 校验都要真起一个浏览器，并发太高会吃满内存，这里限流。
COOKIE_CHECK_CONCURRENCY = 4


async def _check_cookie_guarded(semaphore, account_type, file_path):
    """校验单个 cookie；异常一律视为失效，避免一个账号拖垮整个列表。"""
    async with semaphore:
        try:
            return await check_cookie(account_type, file_path)
        except Exception as e:
            print(f"校验 cookie 失败({file_path}): {e}")
            return False


@app.route("/getValidAccounts",methods=['GET'])
async def getValidAccounts():
    with db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
        SELECT * FROM user_info''')
        rows = cursor.fetchall()
        rows_list = [list(row) for row in rows]
        print("\n📋 当前数据表内容：")
        for row in rows:
            print(row)

        # 原先是逐个 await，每个最长等 5 秒，10 个账号就要卡 50 秒。
        semaphore = asyncio.Semaphore(COOKIE_CHECK_CONCURRENCY)
        flags = await asyncio.gather(
            *(_check_cookie_guarded(semaphore, row[1], row[2]) for row in rows_list)
        )

        for row, flag in zip(rows_list, flags):
            if not flag:
                row[4] = 0
                cursor.execute('''
                UPDATE user_info 
                SET status = ? 
                WHERE id = ?
                ''', (0,row[0]))
                print("✅ 用户状态已更新")
        conn.commit()
        for row in rows_list:
            print(row)
        return jsonify(
                        {
                            "code": 200,
                            "msg": None,
                            "data": rows_list
                        }),200

def _requested_id():
    """从 JSON body / 表单 / 查询串里取 id，统一返回字符串。"""
    payload = request.get_json(silent=True) or {}
    raw = payload.get("id", request.form.get("id", request.args.get("id")))
    return "" if raw is None else str(raw).strip()


@app.route('/deleteFile', methods=['POST'])
def delete_file():
    file_id = _requested_id()

    if not file_id.isdigit():
        return jsonify({
            "code": 400,
            "msg": "Invalid or missing file ID",
            "data": None
        }), 400

    try:
        # 获取数据库连接
        with db_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # 查询要删除的记录
            cursor.execute("SELECT * FROM file_records WHERE id = ?", (file_id,))
            record = cursor.fetchone()

            if not record:
                return jsonify({
                    "code": 404,
                    "msg": "File not found",
                    "data": None
                }), 404

            record = dict(record)

            # 获取文件路径并删除实际文件
            file_path = Path(BASE_DIR / "videoFile" / record['file_path'])
            if file_path.exists():
                try:
                    file_path.unlink()  # 删除文件
                    print(f"✅ 实际文件已删除: {file_path}")
                except Exception as e:
                    print(f"⚠️ 删除实际文件失败: {e}")
                    # 即使删除文件失败，也要继续删除数据库记录，避免数据不一致
            else:
                print(f"⚠️ 实际文件不存在: {file_path}")

            # 删除数据库记录
            cursor.execute("DELETE FROM file_records WHERE id = ?", (file_id,))
            conn.commit()

        return jsonify({
            "code": 200,
            "msg": "File deleted successfully",
            "data": {
                "id": record['id'],
                "filename": record['filename']
            }
        }), 200

    except Exception as e:
        print(f"删除文件时出错: {e}")
        return jsonify({
            "code": 500,
            "msg": "delete failed!",
            "data": None
        }), 500

@app.route('/deleteAccount', methods=['POST'])
def delete_account():
    account_id = _requested_id()

    if not account_id.isdigit():
        return jsonify({
            "code": 400,
            "msg": "Invalid or missing account ID",
            "data": None
        }), 400

    account_id = int(account_id)

    try:
        # 获取数据库连接
        with db_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # 查询要删除的记录
            cursor.execute("SELECT * FROM user_info WHERE id = ?", (account_id,))
            record = cursor.fetchone()

            if not record:
                return jsonify({
                    "code": 404,
                    "msg": "account not found",
                    "data": None
                }), 404

            record = dict(record)

            # 删除关联的cookie文件
            if record.get('filePath'):
                cookie_file_path = Path(BASE_DIR / "cookiesFile" / record['filePath'])
                if cookie_file_path.exists():
                    try:
                        cookie_file_path.unlink()
                        print(f"✅ Cookie文件已删除: {cookie_file_path}")
                    except Exception as e:
                        print(f"⚠️ 删除Cookie文件失败: {e}")

            # 删除数据库记录
            cursor.execute("DELETE FROM user_info WHERE id = ?", (account_id,))
            conn.commit()

        return jsonify({
            "code": 200,
            "msg": "account deleted successfully",
            "data": None
        }), 200

    except Exception as e:
        return jsonify({
            "code": 500,
            "msg": f"delete failed: {str(e)}",
            "data": None
        }), 500


# SSE 登录接口
SUPPORTED_LOGIN_TYPES = {'1', '2', '3', '4'}


@app.route('/login')
def login():
    # 1 小红书 2 视频号 3 抖音 4 快手
    type = request.args.get('type')
    # 账号名
    id = request.args.get('id')

    # 原先不校验：传个 5 进来线程会直接退出，而 SSE 流永远不结束，前端一直转圈。
    if type not in SUPPORTED_LOGIN_TYPES:
        return jsonify({"code": 400, "msg": f"不支持的平台类型: {type}", "data": None}), 400
    if not id:
        return jsonify({"code": 400, "msg": "账号名不能为空", "data": None}), 400

    # 模拟一个用于异步通信的队列
    status_queue = Queue()
    active_queues[id] = status_queue

    # 启动异步任务线程
    thread = threading.Thread(target=run_async_function, args=(type,id,status_queue), daemon=True)
    thread.start()
    response = Response(sse_stream(id, status_queue), mimetype='text/event-stream')
    response.headers['Cache-Control'] = 'no-cache'
    response.headers['X-Accel-Buffering'] = 'no'  # 关键：禁用 Nginx 缓冲
    response.headers['Content-Type'] = 'text/event-stream'
    response.headers['Connection'] = 'keep-alive'
    return response

@app.route('/postVideo', methods=['POST'])
def postVideo():
    # 获取JSON数据
    data = request.get_json()

    if not data:
        return jsonify({"code": 400, "msg": "请求数据不能为空", "data": None}), 400

    # 从JSON数据中提取fileList和accountList
    file_list = data.get('fileList', [])
    account_list = data.get('accountList', [])
    type = data.get('type')
    title = data.get('title')
    tags = data.get('tags')
    category = data.get('category')
    enableTimer = data.get('enableTimer')
    if category == 0:
        category = None
    productLink = data.get('productLink', '')
    productTitle = data.get('productTitle', '')
    thumbnail_path = data.get('thumbnail', '')
    is_draft = data.get('isDraft', False)  # 新增参数：是否保存为草稿

    videos_per_day = data.get('videosPerDay')
    daily_times = data.get('dailyTimes')
    start_days = data.get('startDays')

    # 参数校验
    if not file_list:
        return jsonify({"code": 400, "msg": "文件列表不能为空", "data": None}), 400
    if not account_list:
        return jsonify({"code": 400, "msg": "账号列表不能为空", "data": None}), 400
    if not type:
        return jsonify({"code": 400, "msg": "平台类型不能为空", "data": None}), 400
    if not title:
        return jsonify({"code": 400, "msg": "标题不能为空", "data": None}), 400

    # 打印获取到的数据（仅作为示例）
    print("File List:", file_list)
    print("Account List:", account_list)

    try:
        match type:
            case 1:
                post_video_xhs(title, file_list, tags=tags, account_file=account_list, category=category, enableTimer=enableTimer,
                    videos_per_day=videos_per_day, daily_times=daily_times, start_days=start_days)
            case 2:
                post_video_tencent(title, file_list, tags=tags, account_file=account_list, category=category, enableTimer=enableTimer,
                    videos_per_day=videos_per_day, daily_times=daily_times, start_days=start_days, is_draft=is_draft)
            case 3:
                post_video_DouYin(title, file_list, tags=tags, account_file=account_list, category=category, enableTimer=enableTimer,
                    videos_per_day=videos_per_day, daily_times=daily_times, start_days=start_days,
                    thumbnail_path=thumbnail_path, productLink=productLink, productTitle=productTitle)
            case 4:
                post_video_ks(title, file_list, tags=tags, account_file=account_list, category=category, enableTimer=enableTimer,
                    videos_per_day=videos_per_day, daily_times=daily_times, start_days=start_days)
            case _:
                return jsonify({"code": 400, "msg": f"不支持的平台类型: {type}", "data": None}), 400

        # 注意：上传是在当前请求线程里同步跑完的，走到这里说明已经发布结束，
        # 而不是"已提交待处理"。长视频会让这个请求持续数分钟，反向代理需要
        # 相应调大超时。
        return jsonify(
            {
                "code": 200,
                "msg": "发布完成",
                "data": None
            }), 200
    except Exception as e:
        print(f"发布视频时出错: {str(e)}")
        return jsonify({
            "code": 500,
            "msg": f"发布失败: {str(e)}",
            "data": None
        }), 500


@app.route('/updateUserinfo', methods=['POST'])
def updateUserinfo():
    # 获取JSON数据
    data = request.get_json()

    # 从JSON数据中提取 type 和 userName
    user_id = data.get('id')
    type = data.get('type')
    userName = data.get('userName')
    try:
        # 获取数据库连接
        with db_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # 更新数据库记录
            cursor.execute('''
                           UPDATE user_info
                           SET type     = ?,
                               userName = ?
                           WHERE id = ?;
                           ''', (type, userName, user_id))
            conn.commit()

        return jsonify({
            "code": 200,
            "msg": "account update successfully",
            "data": None
        }), 200

    except Exception as e:
        print(f"更新账号信息时出错: {e}")
        return jsonify({
            "code": 500,
            "msg": "update failed!",
            "data": None
        }), 500

@app.route('/postVideoBatch', methods=['POST'])
def postVideoBatch():
    data_list = request.get_json()

    if not isinstance(data_list, list):
        return jsonify({"code": 400, "msg": "Expected a JSON array", "data": None}), 400
    if not data_list:
        return jsonify({"code": 400, "msg": "发布列表不能为空", "data": None}), 400
    try:
        for index, data in enumerate(data_list):
            # 从JSON数据中提取fileList和accountList
            file_list = data.get('fileList', [])
            account_list = data.get('accountList', [])
            type = data.get('type')
            title = data.get('title')
            tags = data.get('tags')
            category = data.get('category')
            enableTimer = data.get('enableTimer')
            if category == 0:
                category = None
            productLink = data.get('productLink', '')
            productTitle = data.get('productTitle', '')
            thumbnail_path = data.get('thumbnail', '')
            is_draft = data.get('isDraft', False)

            videos_per_day = data.get('videosPerDay')
            daily_times = data.get('dailyTimes')
            start_days = data.get('startDays')
            # 打印获取到的数据（仅作为示例）
            print("File List:", file_list)
            print("Account List:", account_list)
            match type:
                case 1:
                    post_video_xhs(title, file_list, tags=tags, account_file=account_list, category=category, enableTimer=enableTimer,
                        videos_per_day=videos_per_day, daily_times=daily_times, start_days=start_days)
                case 2:
                    post_video_tencent(title, file_list, tags=tags, account_file=account_list, category=category, enableTimer=enableTimer,
                        videos_per_day=videos_per_day, daily_times=daily_times, start_days=start_days, is_draft=is_draft)
                case 3:
                    post_video_DouYin(title, file_list, tags=tags, account_file=account_list, category=category, enableTimer=enableTimer,
                        videos_per_day=videos_per_day, daily_times=daily_times, start_days=start_days,
                        thumbnail_path=thumbnail_path, productLink=productLink, productTitle=productTitle)
                case 4:
                    post_video_ks(title, file_list, tags=tags, account_file=account_list, category=category, enableTimer=enableTimer,
                        videos_per_day=videos_per_day, daily_times=daily_times, start_days=start_days)
                case _:
                    return jsonify({
                        "code": 400,
                        "msg": f"第 {index + 1} 条：不支持的平台类型: {type}",
                        "data": None
                    }), 400
    except Exception as e:
        print(f"批量发布视频时出错: {e}")
        return jsonify({
            "code": 500,
            "msg": f"发布失败: {e}",
            "data": None
        }), 500

    # 与 /postVideo 一致：上传是同步跑完的，走到这里说明全部发布结束
    return jsonify(
        {
            "code": 200,
            "msg": "发布完成",
            "data": None
        }), 200

# Cookie文件上传API
@app.route('/uploadCookie', methods=['POST'])
def upload_cookie():
    try:
        if 'file' not in request.files:
            return jsonify({
                "code": 400,
                "msg": "没有找到Cookie文件",
                "data": None
            }), 400

        file = request.files['file']
        if file.filename == '':
            return jsonify({
                "code": 400,
                "msg": "Cookie文件名不能为空",
                "data": None
            }), 400

        if not file.filename.endswith('.json'):
            return jsonify({
                "code": 400,
                "msg": "Cookie文件必须是JSON格式",
                "data": None
            }), 400

        # 获取账号信息
        account_id = request.form.get('id')
        platform = request.form.get('platform')

        if not account_id or not platform:
            return jsonify({
                "code": 400,
                "msg": "缺少账号ID或平台信息",
                "data": None
            }), 400

        # 从数据库获取账号的文件路径
        with db_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute('SELECT filePath FROM user_info WHERE id = ?', (account_id,))
            result = cursor.fetchone()

        if not result:
            return jsonify({
                "code": 500,
                "msg": "账号不存在",
                "data": None
            }), 404

        # 保存上传的Cookie文件到对应路径
        cookie_file_path = Path(BASE_DIR / "cookiesFile" / result['filePath'])
        cookie_file_path.parent.mkdir(parents=True, exist_ok=True)

        file.save(str(cookie_file_path))

        # 更新数据库中的账号信息（可选，比如更新更新时间）
        # 这里可以根据需要添加额外的处理逻辑

        return jsonify({
            "code": 200,
            "msg": "Cookie文件上传成功",
            "data": None
        }), 200

    except Exception as e:
        print(f"上传Cookie文件时出错: {str(e)}")
        return jsonify({
            "code": 500,
            "msg": f"上传Cookie文件失败: {str(e)}",
            "data": None
        }), 500


# Cookie文件下载API
@app.route('/downloadCookie', methods=['GET'])
def download_cookie():
    try:
        file_path = request.args.get('filePath')
        if not file_path:
            return jsonify({
                "code": 500,
                "msg": "缺少文件路径参数",
                "data": None
            }), 400

        # 验证文件路径的安全性，防止路径遍历攻击
        cookie_file_path = Path(BASE_DIR / "cookiesFile" / file_path).resolve()
        base_path = Path(BASE_DIR / "cookiesFile").resolve()

        if not cookie_file_path.is_relative_to(base_path):
            return jsonify({
                "code": 500,
                "msg": "非法文件路径",
                "data": None
            }), 400

        if not cookie_file_path.exists():
            return jsonify({
                "code": 500,
                "msg": "Cookie文件不存在",
                "data": None
            }), 404

        # 返回文件
        return send_from_directory(
            directory=str(cookie_file_path.parent),
            path=cookie_file_path.name,
            as_attachment=True
        )

    except Exception as e:
        print(f"下载Cookie文件时出错: {str(e)}")
        return jsonify({
            "code": 500,
            "msg": f"下载Cookie文件失败: {str(e)}",
            "data": None
        }), 500


# 包装函数：在线程中运行异步函数
def run_async_function(type,id,status_queue):
    match type:
        case '1':
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(xiaohongshu_cookie_gen(id, status_queue))
            loop.close()
        case '2':
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(get_tencent_cookie(id,status_queue))
            loop.close()
        case '3':
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(douyin_cookie_gen(id,status_queue))
            loop.close()
        case '4':
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(get_ks_cookie(id,status_queue))
            loop.close()

# SSE 流生成器函数
# 登录线程结束时会推 "200"（成功）或 "500"（失败），见 myUtils/login.py
SSE_TERMINAL_MESSAGES = {"200", "500"}
SSE_POLL_INTERVAL = 0.5


def sse_stream(account_id, status_queue):
    """把登录线程的状态推给前端。

    两处历史问题：
    1. 原来是 `while True` + `time.sleep(0.1)` 忙等轮询，且没有任何退出条件，
       登录结束或客户端断开后生成器仍然常驻；
    2. login() 里定义的 on_close() 从未被注册调用，active_queues 只增不减。
    改成阻塞式 get + 收到终态后收尾，并在 finally 里摘掉队列（客户端断开时
    Flask 会关闭生成器，同样会走到 finally）。
    """
    try:
        while True:
            try:
                msg = status_queue.get(timeout=SSE_POLL_INTERVAL)
            except Empty:
                # 注释行既是心跳，也让断开的连接有机会抛出而结束生成器
                yield ": keep-alive\n\n"
                continue
            yield f"data: {msg}\n\n"
            if str(msg) in SSE_TERMINAL_MESSAGES:
                break
    finally:
        active_queues.pop(account_id, None)
        print(f"清理队列: {account_id}")

def _is_loopback(host):
    if host in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


if __name__ == '__main__':
    if not _is_loopback(SERVER_HOST) and not API_TOKEN:
        raise SystemExit(
            "\n拒绝启动：SERVER_HOST 被设为 {!r}（非回环地址）但 API_TOKEN 为空。\n"
            "后端没有用户体系，这样任何能连到本机的人都可以通过 /getAccounts + /downloadCookie\n"
            "把你所有平台的登录 cookie 下载走。\n\n"
            "请在 conf.py 里设置：\n"
            '    API_TOKEN = "<令牌>"   # python -c "import secrets; print(secrets.token_urlsafe(32))"\n'
            "或通过环境变量传入：SAU_API_TOKEN=<令牌>（Docker: docker run -e SAU_API_TOKEN=...）\n"
            "也可以把 SERVER_HOST 改回 \"127.0.0.1\"。\n".format(SERVER_HOST)
        )

    if not API_TOKEN:
        print("提示：未设置 API_TOKEN，仅监听 {}:{}（回环地址）。".format(SERVER_HOST, SERVER_PORT))
    app.run(host=SERVER_HOST, port=SERVER_PORT)
