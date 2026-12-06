# GPT账号管理助手客户端接口说明

`2.5.0` 仅保留前端页面自用的 `/client-api/*`、`/healthz` 与 `/public-config` 接口；历史版本中已剥离的 `/admin-api/*`、`/api/*` 与 `/auth/*` 路径一律返回 `404`。

---

## 1. 页面路由与别名

| 路由 | 说明 |
| --- | --- |
| `/` | 收件箱工作台（`index.html`） |
| `/mailboxes.html` | 邮箱管理（4 并发测活、分桶筛选、推池） |
| `/cf.html`、`/mail-pool`、`/pool-config` | 邮箱池配置（Cloudflare Workers / DNS / 临时邮箱建址） |
| `/accounts.html` | 订阅管理（账号权益与 Plus/Team 促销资格检测） |
| `/warehouse.html` | CPA 仓管（巡检、替换修复、401 复测） |
| `/refresh.html` | 凭证刷新（OAuth 协议刷新、长效手机池、测活与推池） |
| `/converter.html` | Session 转换（12 种格式双向互转与推池） |
| `/dashboard.html` | 风险仪表盘（缓存邮件、封禁通知与刷新统计） |
| `/settings.html` | 统一设置中心（主题、部署状态、建址配置、推池预设、加密备份） |

---

## 2. 运行边界与工作区约定

- **部署模式识别**：服务端根据 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE`（`auto` / `local` / `server`）及运行环境在响应中标注 `deploy_mode: "local" | "server"`。
- **工作区隔离**：浏览器生成 `ctgptm.workspaceId` 并通过 `X-Workspace-Id` 请求头传给当前服务端（本地部署或服务器部署）；服务端按 `data/workspaces/<workspace-id>/` 隔离写入邮件缓存与刷新任务。
- **CORS / Private Network Access**：支持 `http://127.0.0.1`、`http://localhost`、自定义 `MAIL_PICKUP_CORS_ORIGINS` 及 `https://*.workers.dev` / `https://*.pages.dev` 跨域访问，并在预检响应附带 `Access-Control-Allow-Private-Network: true`。
- **可选边缘兼容**：`worker/` 目录保留了无库边缘静态/公网转发路由，仅作可选兼容目标；涉及本地私有网络或原生 IMAP 时返回 `error_code: "requires_local_engine"`。

---

## 3. 基础健康检查与配置

| 方法与路径 | 说明 |
| --- | --- |
| `GET /healthz` | 返回 `{"ok": true, "app": "gpt-account-manager", "version": "2.5.0", "mode": "personal", "engine": "local" \| "cloudflare", "deploy_mode": "local" \| "server", "capabilities": [...]}` |
| `GET /public-config` | 返回 `title`、`version`、`mode`、`engine`、`deploy_mode`、`capabilities`、`announcement`、`top_links` 与 `portable_download_url` |

---

## 4. 邮件缓存与验证码接口

| 方法与路径 | 说明 |
| --- | --- |
| `GET /client-api/messages` | 分页查询当前工作区邮件缓存（支持 `query`、`sender`、`source`、`mail_type`、`service`、`account`、`limit`、`offset`） |
| `POST /client-api/messages/delete` | 删除本地缓存邮件并写入忽略 key，不影响远端邮箱 |
| `GET` / `POST /client-api/mail-code` | 提取指定邮箱最新验证码；传入 `live=1` 时触发实时取信 |
| `POST /client-api/fetch` | 同步执行一次收信取码 |
| `POST /client-api/fetch-start` | 异步启动批量收信后台任务并返回 `job_id` |
| `GET /client-api/fetch-status` | 轮询收信任务进度、结果摘要与逐条诊断信息 |

---

## 5. 邮箱资产、权益检测与 Token 测活接口

| 方法与路径 | 说明 |
| --- | --- |
| `GET /client-api/accounts` / `temp-addresses` / `generic-accounts` | 读取当前工作区保存的 Outlook、临时邮箱与通用邮箱清单 |
| `POST /client-api/accounts/import-pickup` | 批量导入 Outlook 取信账号 |
| `POST /client-api/temp-addresses/import` / `sync-jwts` | 导入临时邮箱或通过 CFMail 管理员口令同步地址 JWT |
| `POST /client-api/generic-accounts/import` | 导入 `icloud-api` / `external-api` / IMAP 邮箱 |
| `POST /client-api/accounts/delete` | 从当前工作区移除指定邮箱 |
| `POST /client-api/accounts/check-subscription` | 依次请求 `/backend-api/accounts/check/v4-2023-04-27`、`/backend-api/promo_campaign/check_coupon`（`plus-1-month-free` / `team-1-month-free`）与 `/backend-api/wham/usage`，返回真实套餐权益及 `coupon_checks` 逐条实测证据 |
| `POST /client-api/accounts/probe-tokens` | 批量并发测活 `access_token`（优先探测 `/backend-api/wham/usage`，`0`/`404` 回退 `accounts/check`，返回 `200` 存活 / `401` 失效 / `403` 封禁风控 / `429` 限额及耗时） |

---

## 6. 邮箱池配置代理接口

- `POST /client-api/cf/action`：配合 `/cf.html`（`/mail-pool`、`/pool-config`）代理 Cloudflare v4 接口请求，**严格校验仅允许访问 `https://api.cloudflare.com/client/v4`** 并校检路径参数格式防注入：

| `action` 值 | 用途与安全约束 |
| --- | --- |
| `verify` | 验证 Scoped API Token 有效性并读取默认 Account ID |
| `overview` | 拉取当前账号的 Workers 列表、自定义绑定域、`workers.dev` 子域及 Zones 列表 |
| `list-dns` | 读取指定 Zone 下的 DNS 解析记录 |
| `upsert-dns` | 创建或更新 DNS 记录 |
| `delete-dns` | 删除指定 DNS 记录 |
| `worker-settings` | 读取指定 Worker 的脚本设置与绑定（对已有 `secret_text` 仅返回名称与类型脱敏列表） |
| `update-worker-vars` | 通过 `PATCH /settings` 更新明文 `plain_text` 变量：**严格仅提交 `{"bindings": [...]}`**，保留原有 Secret 绑定且不发送外层只读字段 |

---

## 7. CPA 仓管、推池、建址、代理与长效接码接口

| 方法与路径 | 说明 |
| --- | --- |
| `GET` / `POST /client-api/cpa/*` | CPA 仓管巡检、清理、替换 Auth 上传与修复后 200/401 自动复测，以及 OAuth 刷新任务控制 |
| `GET /client-api/dashboard-stats` | 汇总仪表盘邮件、封禁趋势与刷新统计 |
| `POST /client-api/proxy/check` | 代理连通性与出口检测 |
| `POST /client-api/phone-code/poll`、`POST /client-api/phone-provider/*` | 长效手机接码平台（HeroSMS / SMSBower / 自定义 API）余额查询、活跃订单同步与短信读取 |
| `POST /client-api/pool/push` | 一键推池：支持 **CPA**（`/v0/management/auth-files`）、**Sub2API**（`POST /api/v1/admin/accounts/data`，标准 `sub2api-data` v1）与 **通用 Webhook / HTTP JSON** |
| `POST /client-api/mail/provision` | 一键生成临时邮箱：支持 iCloud API（`type=icloud\|icloud-code` 并返回分享链接）及 CFMail（`/api/new_address` / `/admin/new_address`） |
