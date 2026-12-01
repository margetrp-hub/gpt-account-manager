# 个人运行与部署说明

从 `2.0.0` 起，本项目只保留个人运行方式，不再提供多人站长后台、`nginx` / `systemd` 自动升级服务或公共池；`2.1.0` 起新增 **Cloudflare Workers 一键免费部署** 与 **Windows 免安装便携版**，与本机/Docker 组成 L1+L2 双引擎。完整多租户运营版代码保留在 Git tag `legacy/v1.3.6`。

## 1. Cloudflare Workers 一键免费部署（L1 云端引擎）

- **一键部署链接**：<https://deploy.workers.cloudflare.com/?url=https://github.com/margetrp-hub/gpt-account-manager>
- **架构特点**：Worker 仅做无状态公网转发与静态资源托管，不建 D1/KV 账号库；所有邮箱与邮件数据留在用户浏览器的 `IndexedDB` + `localStorage`。私网请求会被 SSRF 校验拒绝并返回 `requires_local_engine`，提示用户切换回本机便携引擎。
- **可选环境变量（对应 `wrangler.jsonc` `vars`）**：

| 变量名 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_TITLE` | `GPT账号管理助手` | 页面与 `/public-config` 标题 |
| `APP_VERSION` | `2.1.0` | 版本号（注入 HTML `{{APP_VERSION}}`） |
| `ANNOUNCEMENT` | `""` | 顶部可关闭公告条内容（留空不显示） |
| `GROUP_LABEL` / `GROUP_URL` | `交流群` / `""` | 顶部交流群外链 |
| `DOCS_LABEL` / `DOCS_URL` | `使用教程` / `""` | 顶部使用教程外链 |
| `RELAY_LABEL` / `RELAY_URL` | `中转站` / `""` | 顶部中转站引流外链 |
| `STORE_LABEL` / `STORE_URL` | `商城` / `""` | 顶部商城引流外链 |
| `PUBLIC_POOL_LABEL` / `PUBLIC_POOL_URL` | `公益站` / `""` | 顶部公益站引流外链 |
| `TEMP_WORKER_URL` | `""` | 可选默认 CFMail 临时邮箱 Worker 地址 |
| `PORTABLE_DOWNLOAD_URL` | Releases 最新版链接 | 右上角“下载本机便携版”引导地址 |

## 2. Windows 免安装便携版与本机运行（L2 本机引擎）

### 便携版（推荐群友免装 Python 使用）

- 下载 Release 中的 `gpt-account-manager-win-x64.zip` 解压到普通文件夹，双击 `gpt-account-manager.exe` 即可自动寻找可用端口（默认 `8765`，被占用时自动顺延）并打开浏览器。
- 支持命令行参数：
  - `--port 8765`：指定监听起始端口
  - `--open` / `--no-browser`：控制启动后是否自动打开默认浏览器
- 本地构建便携版命令：`python scripts/build_portable.py`（需安装 `pyinstaller` 与 `PySocks`）。

### 源码直接运行（Windows / macOS / Linux）

前置要求：

- Python 3.10+（核心收信、查码、订阅管理、CPA 仓管与仪表盘**无需任何第三方 Python 包**）
- 可选：Node.js + `npm install --omit=dev`（仅在使用“凭证刷新”页面生成 OpenAI Sentinel token 时需要）
- 可选：`pip install PySocks`（仅在使用 `socks4://` / `socks5://` 代理时需要）

启动：

- Windows：双击 `start.bat` 或运行 `python server.py --open`
- macOS / Linux：运行 `./start.sh` 或 `python3 server.py --open`

健康检查：`GET http://127.0.0.1:8765/healthz` 返回 `{"ok": true, "mode": "personal", "engine": "local", ...}`。

## 3. Docker Compose 一键运行

无需创建 `.env` 即可直接启动：

```bash
git clone https://github.com/margetrp-hub/gpt-account-manager.git
cd gpt-account-manager
docker compose up -d --build
```

容器默认只监听本机 `127.0.0.1:8765`，并将个人数据持久化到当前目录的 `./data` 与 `./.cache`。

升级：

```bash
git pull --ff-only origin main
docker compose up -d --build --force-recreate
```

## 4. GitHub Pages 静态站点

仓库已内置 `.github/workflows/pages.yml` 与 `scripts/build_pages.py`：

- 推送到 `main` 后会自动构建纯静态主页 `index.html` 与纯浏览器离线 `converter.html`。
- 本地预构建命令：`python scripts/build_pages.py`（输出在已忽略的 `dist-pages/` 目录）。

## 5. 导入格式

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
