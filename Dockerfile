FROM node:22.21.1 AS builder

WORKDIR /app

RUN npm config set registry https://registry.npmmirror.com

COPY sau_frontend .

RUN npm install

ENV NODE_ENV=production
ENV PATH=/app/node_modules/.bin:$PATH

# 前端地址：.env.production 里 VITE_API_BASE_URL 留空即走同源相对路径。
# 这里不再用 sed 改源码——原先三条 sed 依赖源码里的精确字符串，改动一个字符
# 就会静默失效，构建出来的前端仍然打向 http://localhost:5409。
RUN npm run build


FROM python:3.10.19

WORKDIR /app

ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright

RUN apt-get update && apt-get install -y --no-install-recommends libnss3 \
    libnspr4 \
    libdbus-1-3 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libatspi2.0-0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libxkbcommon0 \
    libasound2 && rm -rf /var/lib/apt/lists/*

RUN pip config set global.index-url https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple

COPY requirements.txt requirements.txt

RUN pip install -r requirements.txt

# 两套驱动都要装：myUtils/ 与 baijiahao/tk 上传器用 playwright，
# 抖音/快手/视频号/小红书/YouTube 五个上传器用 patchright（反检测分支）。
# patchright 需要完整 chromium，headless-shell 不适用。
RUN playwright install chromium && patchright install chromium

COPY . .

COPY --from=builder /app/dist/index.html /app
COPY --from=builder /app/dist/assets /app/assets
COPY --from=builder /app/dist/vite.svg /app/assets

RUN cp conf.example.py conf.py

# 容器内必须绑 0.0.0.0（暴露范围由 docker run -p 控制）。
# 后端在非回环地址下会强制要求令牌，运行时用 -e SAU_API_TOKEN=<令牌> 传入。
ENV SAU_HOST=0.0.0.0

RUN mkdir -p /app/videoFile
RUN mkdir -p /app/cookiesFile

EXPOSE 5409

CMD ["python", "sau_backend.py"]
