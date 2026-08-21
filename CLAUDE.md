## Project Overview

This project, `social-auto-upload`, is a powerful automation tool designed to help content creators and operators efficiently publish video content to multiple domestic and international mainstream social media platforms in one click. The project implements video upload, scheduled release and other functions for platforms such as `Douyin`, `Bilibili`, `Xiaohongshu`, `Kuaishou`, `WeChat Channel`, `Baijiahao` and `TikTok`.

The project consists of a Python backend and a Vue.js frontend.

**Backend:**

*   Framework: Flask
*   Core Functionality:
    *   Handles file uploads and management.
    *   Interacts with a SQLite database to store information about files and user accounts.
    *   Uses `patchright` (an anti-detection fork of Playwright) for the Douyin, Kuaishou,
        WeChat Channels, Xiaohongshu and YouTube uploaders, and stock `playwright` for the
        legacy Baijiahao/TikTok uploaders and the cookie-check helpers in `myUtils/`.
    *   Provides a RESTful API for the frontend to consume.
    *   Uses Server-Sent Events (SSE) for real-time communication with the frontend during the login process.

**Frontend:**

*   Framework: Vue.js
*   Build Tool: Vite
*   UI Library: Element Plus
*   State Management: Pinia
*   Routing: Vue Router
*   Core Functionality:
    *   Provides a web interface for managing social media accounts, video files, and publishing videos.
    *   Communicates with the backend via a RESTful API.

**Command-line Interface:**

The project also provides a command-line interface (CLI) for users who prefer to work from the terminal. For new Douyin CLI work, prefer the `sau douyin ...` entrypoint over legacy example scripts.

*   `login`: To log in to the uploader account.
*   `check`: To verify whether the saved cookie is still valid.
*   `upload-video`: To upload one video file with explicit metadata flags.
*   `upload-note`: To upload an image/text note.

Supported platforms: `douyin`, `kuaishou`, `xiaohongshu`, `bilibili`, `tencent`, `youtube`
(not every platform implements every action — run `sau <platform> --help`).

## Building and Running

### Backend

1.  **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

2.  **Install browser drivers** (both are needed — see the uploader split above):
    ```bash
    playwright install chromium
    patchright install chromium
    ```

3.  **Create the config file:**
    ```bash
    cp conf.example.py conf.py
    ```
    Nothing imports successfully without it — `conf.py` is gitignored.

4.  **Initialize the database:**
    ```bash
    python db/createTable.py
    ```

5.  **Run the backend server:**
    ```bash
    python sau_backend.py
    ```
    The backend server will start on `http://127.0.0.1:5409`.

    The backend has no user accounts, so by default it binds the loopback address only
    and restricts CORS to the origins listed in `conf.CORS_ORIGINS`. To expose it beyond
    localhost you must also set an access token, otherwise it refuses to start:

    ```bash
    python -c "import secrets; print(secrets.token_urlsafe(32))"   # 生成令牌
    ```

    Set it as `API_TOKEN` in `conf.py`, or pass `SAU_API_TOKEN` / `SAU_HOST` / `SAU_PORT`
    as environment variables (the Docker image uses `SAU_HOST=0.0.0.0`, so
    `docker run` needs `-e SAU_API_TOKEN=...`).

### Frontend

1.  **Navigate to the frontend directory:**
    ```bash
    cd sau_frontend
    ```

2.  **Install dependencies:**
    ```bash
    npm install
    ```

3.  **Run the development server:**
    ```bash
    npm run dev
    ```
    The frontend development server will start on `http://localhost:5173`.

### Command-line Interface

The CLI is installed as the `sau` entry point (`pip install .`), or can be run from the
source tree as `python sau_cli.py`.

**Login:**

```bash
sau douyin login --account <account_name>
```

**Check:**

```bash
sau douyin check --account <account_name>
```

**Upload a video:**

```bash
sau douyin upload-video --account <account_name> --file <video_file> --title <title> [--desc <desc>] [--tags tag1,tag2] [--schedule "YYYY-MM-DD HH:MM"]
```

**Upload a note:**

```bash
sau douyin upload-note --account <account_name> --images 1.png 2.png --title <title> [--note <text> | --notef <file>] [--tags tag1,tag2]
```

Run `sau <platform> <action> --help` for the full flag list — flags differ per platform.

> Note: `docs/skill-distribution.md` describes a `sau skill install` command for installing
> the bundled skills under `skills/`. That command is a design proposal and is **not**
> implemented in `sau_cli.py` yet.

## Development Conventions

*   The backend code is located in the root directory and the `myUtils` and `uploader` directories.
*   The frontend code is located in the `sau_frontend` directory.
*   The project uses a SQLite database for data storage. The database file is located at `db/database.db`.
*   The `conf.example.py` file should be copied to `conf.py` and configured with the appropriate settings.
*   The `requirements.txt` file lists the Python dependencies.
*   The `package.json` file in the `sau_frontend` directory lists the frontend dependencies.
