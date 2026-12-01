# GPT账号管理助手（个人轻量版）

仓库地址：<https://github.com/margetrp-hub/gpt-account-manager>

在线静态工具（GitHub Pages）：<https://margetrp-hub.github.io/gpt-account-manager/converter.html>

> `2.0.0` 已收敛为**个人轻量版**：移除站长后台、公共池、用户数统计、多租户工作区找回与宿主机自动升级服务；原有完整运营版归档在 Git tag [`legacy/v1.3.6`](https://github.com/margetrp-hub/gpt-account-manager/tree/legacy/v1.3.6)。

## 为什么「GitHub 托管 + 本机运行 + Pages 在线转换」最适合个人免费使用

1. **零服务器费用**：源码和 Release 托管在 GitHub，纯前端的 **Session 转换器**通过 GitHub Pages 免费在线运行（数据完全不离开当前浏览器）。
2. **完整功能本机 0 配置启动**：IMAP/POP3 需要原生 TCP/TLS 连接、微软经典 OAuth token 刷新会受浏览器 CORS 限制，CPA 仓管也常连接本机 `127.0.0.1:8317`；本机直接运行 `python server.py`（核心收信零第三方 Python 依赖）或 `docker compose up -d` 即可 100% 跑通所有能力，无需 VPS。
3. **数据纯本地**：账号、分组、邮件缓存、刷新结果只保留在你自己的本机 `data/` 与浏览器 `localStorage` 中，不设置任何站长鉴权密钥。

## 7 个个人核心模块

- `/`：**收件箱** — Outlook（`Graph -> IMAP -> 旧 Outlook API`）、临时邮箱、163/QQ/Gmail/Yahoo 收信、验证码提取、搜索与本地删除。
- `/mailboxes.html`：**邮箱管理** — 批量导入、来源筛选、分组、TXT/JSON 导出与本地备份恢复。
- `/accounts.html`：**订阅管理** — 整理 FREE / PLUS / PRO / 封禁 / 未注册状态，支持在线核验。
- `/warehouse.html`：**CPA 仓管** — 扫描 CLIProxyAPI / CPA 管理端点，诊断并处理失效 auth file。
- `/refresh.html`：**凭证刷新** — OpenAI OAuth 协议刷新、手动/自动接码、长效手机接码池（HeroSMS / SMSBower）与 auth JSON 导出。
- `/converter.html`：**Session 转换** — 本地转换 `sub2api` / `CPA` / `Cockpit` / `9router` / `AxonHub` / `Codex-Manager` 格式（同步发布到 GitHub Pages）。
- `/dashboard.html`：**风险仪表盘** — 统计封禁邮件、验证码、邮箱资产与刷新结果。

## 快速开始（个人本机 / Docker）

### 方式一：本机直接运行（推荐，无 Docker 也能跑）

需要 Python 3.10+（如需 SOCKS4/5 代理支持可额外 `pip install PySocks`；如需使用凭证刷新页生成 Sentinel token，还需安装 Node.js 并执行 `npm install --omit=dev`）。

Windows（双击 `start.bat` 或在终端执行）：

```bat
start.bat
```

macOS / Linux：

```bash
chmod +x start.sh
./start.sh
```

或者直接：

```bash
python server.py
```

浏览器打开：`http://127.0.0.1:8765/`

### 方式二：Docker Compose（零配置开箱即用）

```bash
git clone https://github.com/margetrp-hub/gpt-account-manager.git
cd gpt-account-manager
docker compose up -d --build
```

浏览器打开：`http://127.0.0.1:8765/`。所有个人数据保存在 `./data/`，缓存保存在 `./.cache/`。

### 方式三：纯在线工具（GitHub Pages）

只需转换 Session / auth JSON 格式时，无需启动任何本地服务，直接访问 GitHub Pages 托管的静态转换页：

- 主页与指引：`https://margetrp-hub.github.io/gpt-account-manager/`
- 在线 Session 转换：`https://margetrp-hub.github.io/gpt-account-manager/converter.html`

## 可选环境变量

不配置任何环境变量即可直接运行；如需接入自建 Cloudflare Temp Email Worker 或自定义端口，可复制 `.env.example` 为 `.env` 后按需修改：

- `MAIL_PICKUP_HOST`（默认 `127.0.0.1`）
- `MAIL_PICKUP_PORT`（默认 `8765`）
- `GPT_ACCOUNT_MANAGER_TEMP_WORKER_URL`（可选，临时邮箱 Worker 地址）
- `GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD`（可选，临时邮箱站点口令）
- `MAIL_PICKUP_CPA_ALLOW_REMOTE`（设为 `1` 允许连接私网/局域网 CPA 端点）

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

## 相关文档

- [部署与运行说明](DEPLOY.md)
- [客户端接口说明](docs/API.md)
- [接码平台兼容说明](docs/phone-providers.md)
- [更新记录](CHANGELOG.md)
- [安全说明](SECURITY.md)

## 致谢

- [maowuzz/chatgpt-session-forge](https://github.com/maowuzz/chatgpt-session-forge)
- [gtxx3600/GPTSession2CPAandSub2API](https://github.com/gtxx3600/GPTSession2CPAandSub2API)
