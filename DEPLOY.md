# 运行与部署说明

本项目围绕 **本地部署** 与 **服务器部署（云端自建）** 两种状态运行；个人账号配置保存在浏览器本地，邮件缓存与刷新队列状态按工作区保存在当前目录的 `./data` 中。

---

## 1. 本地部署（Windows 便携版 / 源码运行）

### Windows 免安装便携版

- 前往 [Releases](https://github.com/margetrp-hub/gpt-account-manager/releases/latest) 下载 `gpt-account-manager-win-x64.zip`，解压后双击 `gpt-account-manager.exe` 即可启动并自动打开浏览器（默认 `8765`，被占用时自动顺延端口）。
- 支持命令行参数：`--port 8765`、`--open`、`--no-browser`。
- 本地自主打包命令：`python scripts/build_portable.py`（需安装 `pyinstaller` 与 `PySocks`，产物输出至 `dist-portable/`）。

### 源码直接运行（Windows / macOS / Linux）

前置要求与按需依赖：

- **必选**：Python 3.10+（核心收信、查码、订阅权益/促销核验基础通路、CPA 仓管与仪表盘零第三方 Python 包）
- **可选**：`pip install PySocks`（仅在刷新、收信或代理检测使用 `socks4://` / `socks5://` 代理时需要）
- **可选**：`pip install curl_cffi`（在线检测套餐权益与 Plus/Team 促销资格若遇 Cloudflare 403，可安装以启用 Chrome TLS 指纹）
- **可选**：Node.js 18+ 并执行 `npm install --omit=dev`（仅“凭证刷新”流程生成 OpenAI Sentinel token 时需要）

启动方式：

```bat
:: Windows
start.bat
```

```bash
# macOS / Linux
chmod +x start.sh
./start.sh
```

或执行 `python server.py --open`。默认监听 `127.0.0.1:8765`，`GET /healthz` 返回 `"deploy_mode": "local"`。

---

## 2. 服务器部署（云端自建：Docker Compose / 反向代理）

无需预先创建 `.env` 即可直接启动（[docker-compose.yml](docker-compose.yml) 默认注入 `MAIL_PICKUP_HOST=0.0.0.0` 与 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE=server`）：

```bash
git clone https://github.com/margetrp-hub/gpt-account-manager.git
cd gpt-account-manager
docker compose up -d --build
```

容器默认仅将端口绑定到宿主机 `127.0.0.1:8765`，并将 `./data` 与 `./.cache` 挂载为持久化卷。

### 常用维护命令

```bash
# 升级并重建容器
git pull --ff-only origin main
docker compose up -d --build --force-recreate

# 健康检查（正常返回 {"ok": true, "mode": "personal", "deploy_mode": "server", ...}）
curl -fsS http://127.0.0.1:8765/healthz
```

### 反向代理 HTTPS 示例（对外开放访问时务必加访问控制）

> 个人版已移除管理后台与 `MAIL_PICKUP_ADMIN_TOKEN`，如需通过公网域名访问，请在 Nginx / Caddy 层配置 HTTPS 与 Basic Auth（或内网/VPN/Cloudflare Access 访问控制）。

<details>
<summary>Nginx 反代最小示例</summary>

```nginx
server {
    listen 443 ssl http2;
    server_name mail.example.com;

    # 按需配置证书与 basic auth
    # auth_basic "Restricted";
    # auth_basic_user_file /etc/nginx/.htpasswd;

    location / {
        proxy_pass http://127.0.0.1:8765;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
```

</details>

<details>
<summary>Caddy 反代最小示例</summary>

```caddyfile
mail.example.com {
    # basicauth {
    #     user <hashed-password>
    # }
    reverse_proxy 127.0.0.1:8765
}
```

</details>

---

## 3. 数据持久化与跨设备迁移

- **服务端数据目录**：`./data/workspaces/<workspace-id>/` 保存 SQLite/JSON 邮件缓存、忽略 key 与刷新任务状态；`./.cache` 保存运行缓存。
- **浏览器数据**：邮箱分组、Cloudflare Scoped Token、iCloud/CFMail 建址参数与推池目标预设保存在当前浏览器 `localStorage` 与 `IndexedDB`。
- **换机与迁移**：打开 `/settings.html` →「加密备份与安全」，设定高强度口令后导出（WebCrypto `PBKDF2-SHA256 + AES-256-GCM`），在新设备设置中心一键导入即可恢复。

---

## 4. 环境变量完整对照表

完整模板见 [`.env.example`](.env.example)，以下变量全部为可选：

| 变量名 | 默认值 | 说明 |
| --- | --- | --- |
| `MAIL_PICKUP_HOST` | `127.0.0.1` | 服务绑定地址（Docker 默认 `0.0.0.0`） |
| `MAIL_PICKUP_PORT` | `8765` | 监听端口（本地便携版被占用时自动顺延） |
| `GPT_ACCOUNT_MANAGER_DEPLOY_MODE` | `auto` | 部署模式：`auto`（自动识别）/ `local` / `server` |
| `GPT_ACCOUNT_MANAGER_APP_TITLE` | `GPT账号管理助手` | 页面标题与 `/public-config` 返回名称 |
| `GPT_ACCOUNT_MANAGER_ANNOUNCEMENT` | `""` | 可选顶部可关闭公告条文案 |
| `GPT_ACCOUNT_MANAGER_GROUP_LABEL` / `_URL` | `交流群` / `""` | 可选顶部群链接标签与地址 |
| `GPT_ACCOUNT_MANAGER_DOCS_LABEL` / `_URL` | `使用教程` / `""` | 可选顶部文档标签与地址 |
| `GPT_ACCOUNT_MANAGER_CUSTOM_LINK_LABEL` / `_URL` | `链接` / `""` | 可选顶部自定义链接标签与地址 |
| `GPT_ACCOUNT_MANAGER_PORTABLE_URL` / `PORTABLE_DOWNLOAD_URL` | Releases 最新版链接 | 设置中心与工具栏便携版下载地址 |
| `GPT_ACCOUNT_MANAGER_TEMP_WORKER_URL` | `""` | 可选默认 CFMail 临时邮箱服务地址 |
| `GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD` | `""` | 可选 CFMail 站点访问口令 |
| `MAIL_PICKUP_LOGIN_STRATEGY` | `protocol` | 登录/刷新策略标识 |
| `MAIL_PICKUP_NODE_BIN` | `node` | OpenAI Sentinel 脚本使用的 Node 可执行路径 |
| `MAIL_PICKUP_FETCH_CONCURRENCY` | `8` | 后台批量收信并发数 |
| `MAIL_PICKUP_CHATGPT_LOGIN_URL` | `https://chatgpt.com/auth/login` | OAuth 登录入口地址 |
| `OPENAI_OAUTH_REDIRECT_URI` | `http://localhost:1455/auth/callback` | OAuth 回调地址 |
| `OPENAI_OAUTH_REFRESH_SCOPE` | `openid profile email` | OAuth 刷新授权 scope |
| `MAIL_PICKUP_CPA_ALLOW_REMOTE` | `1` | 是否允许连接远程（非本机回环）CPA 管理端点 |
| `MAIL_PICKUP_CORS_ORIGINS` | `""` | 逗号分隔的额外允许跨域来源白名单 |

> 注：仓库另保留 `wrangler.jsonc` 与 `worker/` 作为可选无库 Cloudflare Workers 兼容目标（如需部署可手动执行 `npx wrangler deploy`），日常主推本地部署或服务器部署。

---

## 5. 常见部署问题排查

| 现象 | 原因说明 | 解决方法 |
| --- | --- | --- |
| 启动时报端口已被占用 | `8765` 被其它进程占用 | 运行 `python server.py --port 18765` 指定其它端口；便携版会自动向后顺延可用端口 |
| 使用 `socks5://` 代理报错 | Python 环境未装 `PySocks` | 源码模式执行 `pip install PySocks`，或改用 `http://` 代理；便携版已默认打包支持 |
| 权益检测返回 403 / 挑战页 | 上游 Cloudflare 拦截了标准库 TLS 握手 | 安装可选依赖 `pip install curl_cffi` 并确保所填代理出口正常 |
| 凭证刷新缺少 Sentinel token | 未安装 Node.js 或未安装依赖 | 安装 Node.js 18+ 并在仓库根目录运行 `npm install --omit=dev`，或通过 `MAIL_PICKUP_NODE_BIN` 指定路径 |
| 公网/浏览器跨域访问失败 | 浏览器来源不在白名单或未设反向代理 HTTPS | 本地地址及 `*.workers.dev`/`*.pages.dev` 已默认允许；自定义域名建议同域反代或填入 `MAIL_PICKUP_CORS_ORIGINS` |

---

## 6. GitHub Pages 与开发验证

- **GitHub Pages**：推送 `main` 后自动触发 [`.github/workflows/pages.yml`](.github/workflows/pages.yml) 调用 [`scripts/build_pages.py`](scripts/build_pages.py) 构建纯静态展示页；本地预构建可执行 `python scripts/build_pages.py`（输出位于已被忽略的 `dist-pages/`）。
- **回归测试命令**：

```bash
python -m unittest discover -s tests -v
node --test tests/test_*.js tests/test_*.mjs
python -m compileall -q .
```

---

## 7. 常用邮箱导入格式速查

Microsoft / Outlook：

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
