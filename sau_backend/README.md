## 启动项目：
python 版本：3.10
1. 安装依赖
    pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
2. 安装浏览器驱动（两套都要，主力上传器用的是 patchright）
    playwright install chromium
    patchright install chromium
3. cp conf.example.py conf.py（conf.py 不在版本库里，缺了任何模块都 import 不起来）
4. 建库：python db/createTable.py（在哪个目录执行都可以，脚本会相对自身定位到 db/database.db）
   想清掉脏数据就先删除 db/database.db 再执行
5. 修改 conf.py 中 LOCAL_CHROME_PATH 为本地 chrome 浏览器地址
6. 运行根目录的 sau_backend.py
7. type字段（平台标识） 1 小红书 2 视频号 3 抖音 4 快手

## 访问控制
后端没有用户体系，任何能访问它的人都可以通过 /getAccounts + /downloadCookie
把所有平台的登录 cookie 下载走。因此：

- 默认只监听 127.0.0.1，跨域来源限于 conf.CORS_ORIGINS 白名单
- 要对外提供服务，必须设置访问令牌，否则启动会被直接拒绝：
    python -c "import secrets; print(secrets.token_urlsafe(32))"
  写进 conf.py 的 API_TOKEN，或用环境变量 SAU_API_TOKEN 传入
  （SAU_HOST / SAU_PORT 同理；Docker 镜像已设 SAU_HOST=0.0.0.0，
   所以 docker run 需要 -e SAU_API_TOKEN=...）
- 请求带 Authorization: Bearer <令牌>；EventSource、<img src> 这类
  带不了请求头的场景用 ?token=<令牌>
## 接口说明
1. /upload post
    上传接口，上传成功会返回文件的唯一id，后期靠这个发布视频
2. /login id参数 用户名 type参数 平台标识：登录流程，前端和后端建立sse连接，后端获取到图片base64编码后返回给前端，前端接受扫码后后端存库后返回200，前端主动断开连接，然后调取/getValidAccounts获取当前所有可用账号
3. /getValidAccounts 会获取当前所有可用cookie，时间较慢，会逐个校验cookie，status 1 有效 0 无效cookie
4. /postVideo 发布视频接口 post json传参
    file_list      /upload获取的文件唯一标识
    account_list   /getValidAccounts获取的filePath字段
    type           类型字段（平台标识）
    title          视频标题
    tags           视频tag 列表，不带#
    category       原作者说是原创表示，0表示不是原创其他表示为原创，但测试该字段没有效果
    enableTimer    是否开启定时发布，默认关闭，开启传True，如果开启，下面三个必传，否则不传
    videos_per_day 每天发布几个视频
    daily_times    每天发布视频的时间，整形列表，与上面列表长度保持一致
    start_days     开始天数，0 代表明天开始定时发布 1 代表明天的明天
    以上三个字段是我的理解，不知道对不对，也不知道原作者为什么要这么设置
5. /deleteFile、/deleteAccount 均为 POST，id 走 JSON body
   （原先是 GET，会被第三方页面用一个 <img src> 触发删除）
6. /download/<filename> 下载素材，/getFile?filename= 预览素材
## 数据库说明
见当前目录下 db目录，py文件是创建脚本，db文件是sqlite数据库
## 文件说明
cookiesFile文件夹 存储cookie文件
myUtils文件夹 存储自己封装的python模块
videoFile文件夹 文件上传存放位置
web 文件夹 web路由目录
conf.py 全局配置，记得修改配置中 LOCAL_CHROME_PATH 为本机浏览器地址