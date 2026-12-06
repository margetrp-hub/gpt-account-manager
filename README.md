# GPT账号管理助手（v2.4.1）

- 仓库地址：<https://github.com/margetrp-hub/gpt-account-manager>
- 项目主页（GitHub Pages）：<https://margetrp-hub.github.io/gpt-account-manager/>
- Windows 便携版下载（Releases）：<https://github.com/margetrp-hub/gpt-account-manager/releases/latest>
- 交流群：QQ 群 `260789529`

![AI 分享群 QQ 群二维码](docs/images/qq-group-qrcode.jpg)

## 两种运行形式（本地部署 / 服务器部署）

通过 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE`（`auto` / `local` / `server`，默认按监听地址与运行态自动识别）区分并在顶栏与设置中心实时显示：

| 运行形式 | 启动方式 | 数据与存储位置 | 代理与接口边界 |
| --- | --- | --- | --- |
| **本地部署** | Windows 便携版 `gpt-account-manager.exe` 或 `start.bat` / `./start.sh` / `python server.py` | 浏览器本地存储 + 本机 `./data/workspaces/` | 默认监听 `127.0.0.1:8765`，支持直连本机 `127.0.0.1` 代理、本地 IMAP 与本机 `127.0.0.1:8317` CPA |
| **服务器部署（云端自建）** | `docker compose up -d --build` 或设置 `MAIL_PICKUP_HOST=0.0.0.0` 部署到个人服务器 | 浏览器工作区隔离 + 服务端 `./data` 与 `./.cache` 持久化 | 多端浏览器访问，代理需填写服务器可达地址；通过 Nginx / Caddy 反代暴露 HTTPS |

> 仓库内另保留了 `wrangler.jsonc` 与 `worker/` 作为可选无库 Cloudflare Workers 边缘转发兼容目录，日常主推上述「本地部署」与「服务器部署（云端自建）」。

## 支持的邮箱与取码通道

| 类型 / 模式 | 支持状态 | 说明 |
| --- | --- | --- |
| Outlook（Microsoft Graph 优先） | 支持 | 含 IMAP 与兼容 API 兜底，支持轮换 `refresh_token` 写回 |
| CFMail 临时邮箱（`temp`） | 支持 | 优先请求 `/api/parsed_mails`，`404` 自动回退 `/api/mails` |
| iCloud 外部 API（`icloud-api`） | 支持 | 支持接码 API 与分享链接参数提取 |
| 通用外部接码 API（`external-api`） | 支持 | 支持 `{email}` / `{token}` 占位符与 JSON 验证码提取 |
| CloudMail Web | 支持 | 支持自建 CloudMail Web 地址取信 |
| Gmail / QQ / 163 / Yahoo IMAP/POP3 | 支持 | 需开启应用专用密码 / IMAP 授权码 |
| 验证码提取 | 支持 | 过滤常见 CSS 伪码，识别 `6` 位数字与 `ABCD-1234` 格式 |

## 三层功能结构

### 1. 邮箱与查码
- `/`：**收件箱** — 多来源收信、验证码提取、搜索、封禁邮件提醒与本地删除。
- `/mailboxes.html`：**邮箱管理** — 4 并发测活与诊断分桶筛选、Webhook 推池、常用导入预设、TXT/JSON 导出。
- `/cf.html`（别名 `/mail-pool`、`/pool-config`）：**邮箱池配置** — 一站式管理 Cloudflare 账号与 Token、Workers 服务与环境变量、域名 DNS 解析，以及 iCloud / CFMail 临时邮箱建址接口（含 `Workers 服务`、`域名与 DNS`、`临时邮箱建址`、`Token 权限说明` 4 个视图）。

### 2. 账号与凭证
- `/accounts.html`：**订阅管理** — 对齐 ChatGPT 真实接口（`/backend-api/accounts/check/v4-2023-04-27`、`/backend-api/promo_campaign/check_coupon`、`plus-1-month-free` / `team-1-month-free` 与 `/backend-api/wham/usage`）检测套餐权益与 Plus/Team 0 元试用、折扣资格；可选安装 `curl_cffi` 增强浏览器 TLS 指纹。
- `/warehouse.html`：**CPA 仓管** — 扫描公网或本机 CLIProxyAPI / CPA 管理端点，处理失效凭证并支持修复后自动测活。
- `/refresh.html`：**凭证刷新** — OpenAI OAuth 协议刷新、长效手机接码池（HeroSMS / SMSBower）、刷新后自动测活与一键推池（支持 CPA `/v0/management/auth-files`、Sub2API `/api/v1/admin/accounts/data` 与通用 Webhook）。
- `/converter.html`：**Session 转换** — 互转 `12` 种格式：`sub2api`、`CPA`、`Cockpit`、`9router`、`Codex auth.json`、`AxonHub`、`Codex-Manager`、`OpenCode auth.json`、`New API` 渠道 JSON、`TXT 批量`、`CSV 表格` 与 `.env 变量`。

### 3. 统计与系统
- `/dashboard.html`：**仪表盘** — 统计封禁邮件、验证码、邮箱资产与刷新结果。
- `/settings.html`：**设置中心** — 管理外观主题、本地/服务器部署状态与连接、推池目标预设及加密备份。

## 快速开始

### 方式一：本地部署（Windows 便携版 / 源码）

前往 [Releases](https://github.com/margetrp-hub/gpt-account-manager/releases/latest) 下载 `gpt-account-manager-win-x64.zip`，解压后运行 `gpt-account-manager.exe`（支持 `--port`、`--open`、`--no-browser`）。

源码运行需要 Python 3.10+（核心收信零第三方包）：

- 可选：`pip install PySocks`（支持 `socks4://` / `socks5://` 代理）
- 可选：`pip install curl_cffi`（在线权益与 Plus/Team 促销检测启用 Chrome TLS 指纹）
- 可选：Node.js + `npm install --omit=dev`（“凭证刷新”生成 OpenAI Sentinel token）

```bat
start.bat
```

macOS / Linux：

```bash
chmod +x start.sh
./start.sh
```

或直接运行 `python server.py --open`，浏览器打开 `http://127.0.0.1:8765/`。

### 方式二：服务器部署（Docker Compose）

```bash
git clone https://github.com/margetrp-hub/gpt-account-manager.git
cd gpt-account-manager
docker compose up -d --build
```

默认环境变量 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE=server`，数据持久化到 `./data` 与 `./.cache`。详见 [部署与运行说明](DEPLOY.md)。

## 可选环境变量

不配置任何环境变量即可运行，可在 `.env`（参见 [`.env.example`](.env.example)）中按需配置：

- `MAIL_PICKUP_HOST`、`MAIL_PICKUP_PORT`、`GPT_ACCOUNT_MANAGER_DEPLOY_MODE`（`auto` / `local` / `server`）、`MAIL_PICKUP_NODE_BIN`、`MAIL_PICKUP_FETCH_CONCURRENCY`
- `GPT_ACCOUNT_MANAGER_APP_TITLE`、`GPT_ACCOUNT_MANAGER_ANNOUNCEMENT`、`GPT_ACCOUNT_MANAGER_GROUP_URL`、`GPT_ACCOUNT_MANAGER_DOCS_URL`、`GPT_ACCOUNT_MANAGER_CUSTOM_LINK_URL`
- `GPT_ACCOUNT_MANAGER_PORTABLE_URL`、`GPT_ACCOUNT_MANAGER_TEMP_WORKER_URL`、`GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD`、`MAIL_PICKUP_CPA_ALLOW_REMOTE`、`MAIL_PICKUP_CORS_ORIGINS`

## 界面截图

### 收件箱工作台

![收件箱工作台](docs/screenshots/account-workbench-masked.png)

### 邮箱管理

![邮箱管理页](docs/screenshots/mailbox-manager-masked.png)

### CPA 仓管

![CPA 仓管](docs/screenshots/cpa-warehouse-masked.png)

### 凭证刷新

![凭证刷新工作台](docs/screenshots/refresh-workbench-masked.png)

### Session 转换

![Session 转换](docs/screenshots/converter-workbench-masked.png)

### 风险仪表盘

![风险仪表盘](docs/screenshots/dashboard-overview-masked.png)

### 邮箱池配置

![邮箱池配置](docs/screenshots/cf-fleet-masked.png)

### 统一设置中心

![统一设置中心](docs/screenshots/settings-center-masked.png)

## 相关文档

- [部署与运行说明](DEPLOY.md)
- [客户端接口说明](docs/API.md)
- [接码平台兼容说明](docs/phone-providers.md)
- [更新记录](CHANGELOG.md)
- [安全说明](SECURITY.md)

## 致谢

- [maowuzz/chatgpt-session-forge](https://github.com/maowuzz/chatgpt-session-forge)
- [gtxx3600/GPTSession2CPAandSub2API](https://github.com/gtxx3600/GPTSession2CPAandSub2API)
