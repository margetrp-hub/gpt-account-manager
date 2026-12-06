# 运行与部署说明

本项目核心围绕 **本地部署** 与 **服务器部署** 两种状态运行，个人数据分别保存在用户浏览器与当前工作区 `./data` 目录。

## 1. 本地部署（Windows 便携版 / 源码运行）

### Windows 免安装便携版

- 下载 Release 中的 `gpt-account-manager-win-x64.zip` 解压到普通文件夹，双击 `gpt-account-manager.exe` 即可自动寻找可用端口（默认 `8765`，被占用时自动顺延）并打开浏览器。
- 支持命令行参数：`--port 8765`、`--open`、`--no-browser`。
- 本地构建便携版命令：`python scripts/build_portable.py`（需安装 `pyinstaller` 与 `PySocks`）。

### 源码直接运行（Windows / macOS / Linux）

前置要求：

- Python 3.10+（核心收信、查码、订阅管理、CPA 仓管与仪表盘**无需第三方 Python 包**）
- 可选：`pip install PySocks`（仅使用 `socks4://` / `socks5://` 代理时需要）
- 可选：`pip install curl_cffi`（在线权益与 Plus/Team 促销资格检测若遇 Cloudflare 403，可安装以启用 Chrome TLS 指纹）
- 可选：Node.js + `npm install --omit=dev`（仅“凭证刷新”生成 OpenAI Sentinel token 时需要）

启动：

- Windows：双击 `start.bat` 或运行 `python server.py --open`
- macOS / Linux：运行 `./start.sh` 或 `python3 server.py --open`

默认监听 `127.0.0.1:8765`，`/healthz` 返回 `"deploy_mode": "local"`。

## 2. 服务器部署（云端自建：Docker Compose / 反向代理）

无需创建 `.env` 即可直接启动（`docker-compose.yml` 默认传入 `MAIL_PICKUP_HOST=0.0.0.0` 与 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE=server`）：

```bash
git clone https://github.com/margetrp-hub/gpt-account-manager.git
cd gpt-account-manager
docker compose up -d --build
```

容器默认绑定宿主机 `127.0.0.1:8765`，并将数据持久化到 `./data` 与 `./.cache`。若需域名访问，请在 Nginx / Caddy 等反向代理层配置 HTTPS 与访问控制。

升级：

```bash
git pull --ff-only origin main
docker compose up -d --build --force-recreate
```

健康检查：`GET http://127.0.0.1:8765/healthz` 返回 `{"ok": true, "mode": "personal", "deploy_mode": "server", ...}`。

## 3. 可选环境变量

完整变量见 [`.env.example`](.env.example)：

| 变量名 | 默认值 | 说明 |
| --- | --- | --- |
| `MAIL_PICKUP_HOST` / `MAIL_PICKUP_PORT` | `127.0.0.1` / `8765` | 监听地址与端口 |
| `GPT_ACCOUNT_MANAGER_DEPLOY_MODE` | `auto` | `auto`（按监听地址识别）/ `local` / `server` |
| `GPT_ACCOUNT_MANAGER_APP_TITLE` | `GPT账号管理助手` | 页面与 `/public-config` 标题 |
| `GPT_ACCOUNT_MANAGER_ANNOUNCEMENT` | `""` | 顶部可关闭公告条内容 |
| `GPT_ACCOUNT_MANAGER_GROUP_URL` / `DOCS_URL` / `CUSTOM_LINK_URL` | `""` | 可选顶部自定义链接与文案 |
| `GPT_ACCOUNT_MANAGER_TEMP_WORKER_URL` / `TEMP_SITE_PASSWORD` | `""` | 可选默认 CFMail 地址与访问口令 |
| `PORTABLE_DOWNLOAD_URL` / `GPT_ACCOUNT_MANAGER_PORTABLE_URL` | Releases 最新版链接 | 右上角“下载本机便携版”链接 |
| `MAIL_PICKUP_NODE_BIN` / `MAIL_PICKUP_FETCH_CONCURRENCY` | `node` / `8` | Sentinel 脚本 Node 路径与并发收信数 |
| `MAIL_PICKUP_CPA_ALLOW_REMOTE` / `MAIL_PICKUP_CORS_ORIGINS` | `1` / `""` | 允许远程 CPA 端点与跨域白名单 |

> 注：仓库内另保留了 `wrangler.jsonc` 与 `worker/` 作为可选无库 Cloudflare Workers 静态/公网转发兼容目标（按需手动运行 `npx wrangler deploy`），日常主推上述本地部署或服务器部署。

## 4. GitHub Pages 静态主页

仓库已内置 `.github/workflows/pages.yml` 与 `scripts/build_pages.py`：

- 推送到 `main` 后会自动构建静态项目主页 `index.html`。
- 本地预构建命令：`python scripts/build_pages.py`（输出在已忽略的 `dist-pages/` 目录）。

## 5. 开发与回归验证

```bash
python -m unittest discover -s tests -v
node --test tests/test_*.js tests/test_*.mjs
```

## 6. 导入格式

Microsoft / Outlook 邮箱：

```text
email----password----client_id----refresh_token----分类(可选)
```

CFMail 临时邮箱：

```text
邮箱----JWT----分类(可选)
```

iCloud 外部 API / 分享链接：

```text
icloud-api----you@icloud.com----https://example.com/share-or-api----分类(可选)
you@icloud.com----https://example.com/share-or-api
```

通用外部接码 API：

```text
external-api----you@example.com----https://api.example.com/mail?email={email}&token={token}----token_or_empty----分类(可选)
```

Gmail / QQ / 163 / Yahoo IMAP：

```text
imap----you@qq.com----应用授权码----分类(可选)
```
