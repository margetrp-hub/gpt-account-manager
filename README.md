# GPT账号管理助手（v2.4.0 双引擎个人轻量版）

[![Deploy to Cloudflare](https://deploy.workers.cloudflare.com/button)](https://deploy.workers.cloudflare.com/?url=https://github.com/margetrp-hub/gpt-account-manager)

仓库地址：<https://github.com/margetrp-hub/gpt-account-manager>

在线静态主页与离线 Session 转换（GitHub Pages）：<https://margetrp-hub.github.io/gpt-account-manager/>

Windows 免安装便携版下载（GitHub Releases）：<https://github.com/margetrp-hub/gpt-account-manager/releases/latest>

交流群：QQ 群 `260789529`，欢迎大家进群交流项目使用、部署、邮箱通道和问题反馈。

![AI 分享群 QQ 群二维码](docs/images/qq-group-qrcode.jpg)

> `2.4.0` 新增 **CF 多账号舰队总控台（`/cf.html`）**、**账号权益深度检测（套餐/续费/工作区/features）与 Plus 折扣/0 元试用资格检测**、以及 **401 刷新/上传后自动 200 测活闭环**；延续 `AI-Design-System` 1.1.0 × **Glacier Liquid Glass 2.2** 双主题工作台与 `12` 种 Session 格式互转；原有完整多租户运营版归档在 Git tag [`legacy/v1.3.6`](https://github.com/margetrp-hub/gpt-account-manager/tree/legacy/v1.3.6)。

## 双引擎设计：0 成本免费开放，同时保留满血本机能力

1. **L1 云端免费引擎（Cloudflare Workers + 浏览器 IndexedDB）**：
   - 点击上方 **Deploy to Cloudflare** 一键部署到自己的 Cloudflare 账户，零 VPS 费用、零服务端存库。
   - 所有群友的邮箱凭据、邮件缓存与仪表盘数据仅保存在各自浏览器的 `IndexedDB`（`gam_local_mail_v1`）与 `localStorage` 中。
   - 支持通过 Cloudflare 环境变量配置顶部引流位（`GROUP_URL`、`DOCS_URL`、`RELAY_URL`、`STORE_URL`、`PUBLIC_POOL_URL`）和可关闭公告条（`ANNOUNCEMENT`）。
2. **L2 本机免安装便携引擎（Windows Portable ZIP + 源码 / Docker）**：
   - 从 Releases 下载 `gpt-account-manager-win-x64.zip` 解压，双击 `gpt-account-manager.exe` 即可自动打开浏览器使用（免装 Python，端口被占用自动顺延）。
   - 云端版网页右上角点击 **运行引擎 -> 本机便携引擎**，可通过 `Access-Control-Allow-Private-Network: true` 无缝连回本机，在不迁移数据的前提下解锁 IMAP/POP3、OpenAI OAuth 协议刷新、在线订阅核验、代理检测与本机 `127.0.0.1:8317` CPA 管理。

## 支持的邮箱与取码能力矩阵

| 类型 / 模式 | L1 云端引擎 | L2 本机引擎 | 说明 |
| --- | --- | --- | --- |
| Outlook（Microsoft Graph 优先） | 支持 | 支持（含 IMAP/旧 API 兜底） | 支持轮换 `refresh_token` 写回 |
| CFMail 临时邮箱（`temp`） | 支持 | 支持 | 优先请求 `/api/parsed_mails`，`404` 自动回退 `/api/mails` |
| iCloud 外部 API（`icloud-api`） | 支持 | 支持 | 支持接码 API 与分享链接防缓存参数、`/api/user/mail` 自动拉取 |
| 通用外部接码 API（`external-api`） | 支持 | 支持 | 支持 `{email}` / `{token}` 占位符与 JSON 结构化验证码优先提取 |
| CloudMail Web | 支持 | 支持 | 支持自建 CloudMail Web 地址取信 |
| Gmail / QQ / 163 / Yahoo IMAP/POP3 | 引导切换本机 | 支持 | 内置对应应用专用密码/授权码开启指引 |
| 验证码提取 | 支持 | 支持 | 内置防 CSS 颜色/尺寸伪码过滤，支持 `6` 位数字与 `ABCD-1234` 短横线格式 |

## 9 个个人核心模块

- `/`：**收件箱** — 顶部「极速查码 & 风险提醒条」、3 步极速上手卡、多来源收信、验证码提取、搜索与本地删除。
- `/mailboxes.html`：**邮箱管理** — 一键 4 并发测活与 4 格诊断分桶条、一键推池到 reg 邮箱池/Webhook、8 枚预设导入芯片、TXT/JSON 导出。
- `/accounts.html`：**订阅与权益管理** — 识别 FREE / PLUS / PRO / TEAM / GO 权益详情（到期/续费/工作区/features）与 Plus 折扣、0 元试用资格，区分实测接口与历史推断。
- `/warehouse.html`：**CPA 仓管** — 扫描公网或本机 CLIProxyAPI / CPA 管理端点，诊断并处理失效 auth file，支持修复上传后自动 200 测活。
- `/refresh.html`：**凭证刷新** — OpenAI OAuth 协议刷新、长效手机接码池（HeroSMS / SMSBower）、刷新后自动测活与一键复测、一键推池到个人 CPA / Sub2API。
- `/converter.html`：**Session 转换** — 本地离线互转 `12` 种格式：`sub2api`、`CPA`、`Cockpit`、`9router`、`Codex auth.json`、`AxonHub`、`Codex-Manager`、`OpenCode auth.json`、`New API` 渠道 JSON、`TXT 批量`（`email----access_token----...`）、`CSV 表格` 与 `.env 变量`，在线模式支持直接「一键推池」（同步发布到 GitHub Pages）。
- `/dashboard.html`：**风险仪表盘** — 统计封禁邮件、验证码、邮箱资产与刷新结果。
- `/cf.html`：**CF 多账号舰队** — 本地保存多个 Cloudflare Scoped API Token（随设置中心 AES-256-GCM 加密备份），集中管理 Workers、环境变量（如公告/引流位）与域名 DNS。
- `/settings.html`：**设置中心** — 统一管理外观（浅/深色、色板、密度、字号、光学微光）、双引擎切换、iCloud/CFMail 一键建址、推池目标预设与加密备份。

## 快速开始

### 方式一：Cloudflare 一键免费部署（推荐公开给群友）

点击仓库顶部的 **Deploy to Cloudflare** 按钮，或本地使用 Wrangler 部署：

```bash
npm ci
npx wrangler deploy
```

### 方式二：Windows 免安装便携版（推荐满血本地用）

前往 [Releases](https://github.com/margetrp-hub/gpt-account-manager/releases/latest) 下载 `gpt-account-manager-win-x64.zip`，解压后双击 `gpt-account-manager.exe`（免装 Python；支持 `--port`、`--open`、`--no-browser`）。

### 方式三：源码 / Docker 本机运行

需要 Python 3.10+（核心收信零第三方 Python 依赖；可选 `pip install PySocks` 支持 SOCKS4/5；可选安装 Node.js 并执行 `npm install --omit=dev` 以支持 Sentinel token 生成）：

```bat
start.bat
```

macOS / Linux：

```bash
chmod +x start.sh
./start.sh
```

或者直接 `python server.py` / `docker compose up -d --build`，浏览器打开 `http://127.0.0.1:8765/`。

## 可选环境变量（引流与配置）

不配置任何环境变量即可运行；如需开启 Cloudflare 顶部引流位或公告条，可在 Cloudflare Workers 变量或 `.env`（参见 [`.env.example`](.env.example)）中按需填写：

- Cloudflare Workers（`wrangler.jsonc`）：`APP_TITLE`、`ANNOUNCEMENT`、`GROUP_LABEL` / `GROUP_URL`、`DOCS_LABEL` / `DOCS_URL`、`RELAY_LABEL` / `RELAY_URL`、`STORE_LABEL` / `STORE_URL`、`PUBLIC_POOL_LABEL` / `PUBLIC_POOL_URL`、`TEMP_WORKER_URL`、`PORTABLE_DOWNLOAD_URL`
- 本机引擎（`.env`）：`MAIL_PICKUP_HOST`、`MAIL_PICKUP_PORT`、`GPT_ACCOUNT_MANAGER_ANNOUNCEMENT`、`GPT_ACCOUNT_MANAGER_GROUP_URL`、`GPT_ACCOUNT_MANAGER_DOCS_URL`、`GPT_ACCOUNT_MANAGER_RELAY_URL`、`GPT_ACCOUNT_MANAGER_STORE_URL`、`GPT_ACCOUNT_MANAGER_PUBLIC_POOL_URL`、`GPT_ACCOUNT_MANAGER_PORTABLE_URL`、`GPT_ACCOUNT_MANAGER_TEMP_WORKER_URL`、`GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD`、`MAIL_PICKUP_CPA_ALLOW_REMOTE`、`MAIL_PICKUP_CORS_ORIGINS`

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

### CF 多账号舰队

![CF 多账号舰队](docs/screenshots/cf-fleet-masked.png)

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
