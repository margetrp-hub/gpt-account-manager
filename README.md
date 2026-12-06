# GPT账号管理助手（v2.4.1）

面向个人使用的 GPT 账号与取码邮箱自托管工作台：集多通道收信查码、Cloudflare 邮箱池配置、订阅权益与优惠资格核验、OAuth 凭证刷新测活、CPA 仓管及 12 格式 Session 互转于一体，支持 **本地部署** 与 **服务器部署（云端自建）** 两种运行形式。

> [项目主页（GitHub Pages）](https://margetrp-hub.github.io/gpt-account-manager/) · [Windows 便携版下载（Releases）](https://github.com/margetrp-hub/gpt-account-manager/releases/latest) · [部署与运行说明](DEPLOY.md) · [客户端接口说明](docs/API.md) · [安全说明](SECURITY.md) · [更新记录](CHANGELOG.md) · 交流 QQ 群 `260789529`

---

## 两种运行形式对比

系统通过 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE`（`auto` / `local` / `server`，默认按监听地址与运行态自动识别）区分运行形式，并在全站顶栏与设置中心实时标注：

| 运行形式 | 启动方式 | 默认监听与暴露边界 | 数据与存储位置 | 代理与本地资源特性 |
| --- | --- | --- | --- | --- |
| **本地部署** | Windows 便携版 `gpt-account-manager.exe`、`start.bat`、`./start.sh` 或 `python server.py --open` | `127.0.0.1:8765`（端口占用自动顺延） | 浏览器本地存储 + 本机 `./data/workspaces/` | 支持直连本机 `127.0.0.1` 代理、本地 IMAP 与本机 `127.0.0.1:8317` CPA |
| **服务器部署（云端自建）** | `docker compose up -d --build`（默认 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE=server`）或 `MAIL_PICKUP_HOST=0.0.0.0` | 容器内 `0.0.0.0:8765` 映射宿主机 `127.0.0.1:8765` | 浏览器工作区隔离 + 服务端 `./data` 与 `./.cache` | 支持多端浏览器远程访问，代理需填写服务器可达地址；建议经 Nginx / Caddy 反代启用 HTTPS |

> 仓库另保留了 `wrangler.jsonc` 与 `worker/` 作为可选无库 Cloudflare Workers 边缘转发兼容目录，日常主推上述「本地部署」与「服务器部署（云端自建）」。

---

## 三层功能结构

| 层级 | 页面与路由 | 核心能力说明 |
| --- | --- | --- |
| **1. 邮箱与查码** | `/`（收件箱） | 多来源收信缓存、6 位数字 / `ABCD-1234` 验证码提取、极速查码条、封禁邮件提醒与本地删除 |
| | `/mailboxes.html`（邮箱管理） | 4 并发测活、健康分桶过滤、常用邮箱导入预设、Webhook / CPA / Sub2API 一键推池、TXT/JSON 导出 |
| | `/cf.html`、`/mail-pool`、`/pool-config`（邮箱池配置） | 一站式管理 Cloudflare 多账号与 Scoped Token、Workers 服务与环境变量、域名 DNS 解析、iCloud / CFMail 临时邮箱建址（`Workers 服务`、`域名与 DNS`、`临时邮箱建址`、`Token 权限说明` 4 个视图） |
| **2. 账号与凭证** | `/accounts.html`（订阅管理） | 对齐 ChatGPT 接口（`accounts/check/v4-2023-04-27`、`promo_campaign/check_coupon`、`wham/usage`）检测套餐权益（到期/续费/工作区/features）及 Plus / Team 0 元试用与折扣资格；支持可选 `curl_cffi` TLS 指纹 |
| | `/warehouse.html`（CPA 仓管） | 连接公网或本机 CLIProxyAPI / CPA 管理端点，巡检 401/失效凭证并支持修复上传后自动测活与存活徽章展示 |
| | `/refresh.html`（凭证刷新） | OpenAI OAuth 协议刷新、长效手机接码池（HeroSMS / SMSBower / 自定义 API）、刷新后自动测活与一键推池（支持 CPA `/v0/management/auth-files`、Sub2API `/api/v1/admin/accounts/data` 与 Webhook） |
| | `/converter.html`（Session 转换） | 12 种格式离线双向互转：`sub2api`、`CPA`、`Cockpit`、`9router`、`Codex auth.json`、`AxonHub`、`Codex-Manager`、`OpenCode auth.json`、`New API` 渠道 JSON、`TXT 批量`、`CSV 表格` 与 `.env 变量` |
| **3. 统计与系统** | `/dashboard.html`（仪表盘） | 汇总当前工作区缓存邮件、封禁通知趋势、邮箱资产与刷新结果 |
| | `/settings.html`（设置中心） | 管理外观主题/色板/密度/字号、本地/服务器连接、iCloud/CFMail 建址配置、推池目标预设及 WebCrypto `AES-256-GCM` 口令加密备份 |

---

## 支持的邮箱与取码通道

| 类型 / 模式 | 支持状态 | 说明 |
| --- | --- | --- |
| Outlook（Microsoft Graph 优先） | 支持 | 优先走 Graph，失败后回退 IMAP 与兼容路径；授权服务返回新 `refresh_token` 时自动写回 |
| CFMail 临时邮箱（`temp`） | 支持 | 优先请求 `/api/parsed_mails`，`404` 自动回退 `/api/mails`；支持可选站点口令与一键建址 |
| iCloud 外部 API（`icloud-api`） | 支持 | 支持接码 API 与分享链接提取，支持配置页一键申请邮箱并附带分享链接 |
| 通用外部接码 API（`external-api`） | 支持 | 支持 `{email}` / `{token}` 占位符、JSON 字段与正则表达式验证码提取 |
| CloudMail Web | 支持 | 支持自建 CloudMail Web 地址取信 |
| Gmail / QQ / 163 / Yahoo IMAP/POP3 | 支持 | 需使用应用专用密码或客户端 IMAP 授权码 |
| 验证码提取与风控识别 | 支持 | 自动过滤 HTML/CSS `#hex` 等常见伪码，识别 6 位数字与 `ABCD-1234`，标注封禁/停用通知 |

---

## 快速开始

### 方式一：本地部署（Windows 免安装便携版 / 源码）

1. **Windows 便携版**：前往 [Releases](https://github.com/margetrp-hub/gpt-account-manager/releases/latest) 下载 `gpt-account-manager-win-x64.zip`，解压后双击运行 `gpt-account-manager.exe`（支持 `--port`、`--open`、`--no-browser` 参数，免装 Python）。
2. **源码直接运行**：需 Python 3.10+（核心收信、查码、订阅解析、CPA 仓管与仪表盘均仅依赖标准库）：

```bat
:: Windows
start.bat
```

```bash
# macOS / Linux
chmod +x start.sh
./start.sh
```

或直接运行 `python server.py --open`，浏览器访问 `http://127.0.0.1:8765/`。

#### 可选依赖（按需安装）

| 依赖 | 安装命令 | 适用场景 |
| --- | --- | --- |
| `PySocks` | `pip install PySocks` | 刷新或代理检测使用 `socks4://` / `socks5://` 代理时 |
| `curl_cffi` | `pip install curl_cffi` | 在线权益与 Plus/Team 促销资格检测启用 Chrome TLS 指纹时 |
| `Node.js` + npm 依赖 | `npm install --omit=dev` | 凭证刷新流程生成 OpenAI Sentinel token 时 |

### 方式二：服务器部署（Docker Compose）

```bash
git clone https://github.com/margetrp-hub/gpt-account-manager.git
cd gpt-account-manager
docker compose up -d --build
```

默认设置 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE=server`，数据持久化到 `./data` 与 `./.cache`，容器默认映射宿主机 `127.0.0.1:8765`。反代 HTTPS 配置、升级命令与健康检查详见 [部署与运行说明](DEPLOY.md)。

---

## 可选环境变量

不创建 `.env` 也可零配置运行。按需在 `.env`（模板见 [`.env.example`](.env.example)）中覆盖监听与功能参数：

- **服务与运行模式**：`MAIL_PICKUP_HOST`、`MAIL_PICKUP_PORT`、`GPT_ACCOUNT_MANAGER_DEPLOY_MODE`（`auto` / `local` / `server`）、`MAIL_PICKUP_NODE_BIN`、`MAIL_PICKUP_FETCH_CONCURRENCY`
- **标题与顶部信息**：`GPT_ACCOUNT_MANAGER_APP_TITLE`、`GPT_ACCOUNT_MANAGER_ANNOUNCEMENT`、`GPT_ACCOUNT_MANAGER_GROUP_URL`、`GPT_ACCOUNT_MANAGER_DOCS_URL`、`GPT_ACCOUNT_MANAGER_CUSTOM_LINK_URL`
- **连接与跨域兼容**：`GPT_ACCOUNT_MANAGER_PORTABLE_URL`、`GPT_ACCOUNT_MANAGER_TEMP_WORKER_URL`、`GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD`、`MAIL_PICKUP_CPA_ALLOW_REMOTE`、`MAIL_PICKUP_CORS_ORIGINS`

完整字段默认值表参见 [部署与运行说明](DEPLOY.md#4-环境变量完整对照表)。

---

## 界面预览

### 收件箱工作台

![收件箱工作台](docs/screenshots/account-workbench-masked.png)

### 邮箱池配置

![邮箱池配置](docs/screenshots/cf-fleet-masked.png)

<details>
<summary>展开查看更多页面截图（6 张）</summary>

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

### 统一设置中心

![统一设置中心](docs/screenshots/settings-center-masked.png)

</details>

---

## 常见问题（FAQ）

<details>
<summary>1. 本地部署与服务器部署之间如何迁移邮箱、Token 与推池预设？</summary>

打开 `/settings.html` →「🔐 加密备份与安全」，填写加密口令（支持浏览器端 `PBKDF2-SHA256 + AES-256-GCM` 加密）导出全量备份 `.json`；在新环境的设置中心直接导入同一备份文件，即可恢复邮箱资产、Cloudflare 账号、临时邮箱建址参数及推池目标预设。

</details>

<details>
<summary>2. 在线检测订阅权益或促销资格时遇到 403 / 超时怎么办？</summary>

- 确认在 `/accounts.html` 中填写了可用代理（服务器部署需填服务器出口可达代理地址）；
- 若宿主机网络或上游返回 Cloudflare 挑战，建议安装可选依赖 `pip install curl_cffi` 启用浏览器 TLS 指纹后再核验。

</details>

<details>
<summary>3. 使用 SOCKS5 代理或 Gmail / QQ / 163 IMAP 无法收信怎么办？</summary>

- `socks4://` / `socks5://` 代理需要安装 `pip install PySocks`（Windows 便携版已内置）；
- Gmail / QQ / 163 等 IMAP 邮箱不要填写网页登录密码，请在邮箱安全设置开启 IMAP 并填入专用授权码（`imap----you@qq.com----16位授权码`）。

</details>

<details>
<summary>4. 在收件箱里“删除邮件”会删除远端邮箱里的原始邮件吗？</summary>

不会。删除动作仅移除并屏蔽本地工作区缓存中的对应记录，避免同一封邮件重复拉取出现，不会对 Microsoft、CFMail 或 IMAP 远端邮箱做任何修改或删信操作。

</details>

---

## 相关文档与交流

- [部署与运行说明](DEPLOY.md) · [客户端接口说明](docs/API.md) · [接码平台兼容说明](docs/phone-providers.md) · [安全说明](SECURITY.md) · [开源检查清单](OPEN_SOURCE_CHECKLIST.md) · [更新记录](CHANGELOG.md)
- 交流反馈 QQ 群：`260789529`

<img src="docs/images/qq-group-qrcode.jpg" alt="AI 分享群 QQ 群二维码" width="220">

## 致谢

- [maowuzz/chatgpt-session-forge](https://github.com/maowuzz/chatgpt-session-forge)
- [gtxx3600/GPTSession2CPAandSub2API](https://github.com/gtxx3600/GPTSession2CPAandSub2API)
