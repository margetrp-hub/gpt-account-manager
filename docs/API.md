# GPT账号管理助手客户端接口说明

`2.4.0` 双引擎个人轻量版继续仅保留浏览器前端自用的 `/client-api/*`、`/healthz` 与 `/public-config` 接口；原站长 `/admin-api/*`、`/api/*` 与 `/auth/*` 全部返回 `404`。

## 健康检查与基础配置

- `GET /healthz`：返回 `{"ok": true, "app": "gpt-account-manager", "version": "2.4.0", "mode": "personal", "engine": "local" | "cloudflare", "capabilities": [...]}`（含 `cf-fleet`、`entitlements`、`promo-check`、`post-refresh-probe`、`token-probe`、`pool-push`、`mail-provision`）。
- `GET /public-config`：返回 `title`、`version`、`mode`、`engine`（`"local"` 或 `"cloudflare"`）、`capabilities`、`announcement`、`top_links` 与 `portable_download_url`。

## 双引擎、CORS 与 `requires_local_engine`

- **云端版本地持久化**：在 Cloudflare Workers 云端模式（`engine == "cloudflare"`）下，`/client-api/accounts*`、`/client-api/temp-addresses*`、`/client-api/generic-accounts*`、`/client-api/messages*`、`/client-api/mail-code`、`/client-api/dashboard-stats`、`/client-api/fetch-start`、`/client-api/fetch-status` 由前端 `static/shared/engine-runtime.js` + `IndexedDB`（`gam_local_mail_v1`）闭环处理；Worker 仅提供无状态公网转发（`/client-api/fetch`、`/client-api/temp-addresses/sync-jwts`、`/client-api/cpa/*`、`/client-api/accounts/lifecycle-refresh`、`/client-api/phone-*`）。
- **Private Network Access（CORS）**：本机引擎响应 `OPTIONS` 与跨域请求时校允许 `http://127.0.0.1`、`http://localhost`、`https://*.workers.dev`、`https://*.pages.dev` 与自定义 `MAIL_PICKUP_CORS_ORIGINS`，并附带 `Access-Control-Allow-Private-Network: true`，允许云端页面安全切换连回本机便携版。
- **能力降级引导**：当云端 Worker 遇到 IMAP/POP3、私网 SSRF 拦截（如 `127.0.0.1:8317` CPA）、`/client-api/proxy/check`、`/client-api/accounts/check-subscription` 或 `/client-api/cpa/login-*` 时，返回 HTTP `400` 且 `error_code: "requires_local_engine"`，前端据此弹窗提示下载或切至本机便携引擎。

## 工作区标识

- 浏览器自动生成 `ctgptm.workspaceId` 并通过 `X-Workspace-Id` 请求头传给本机服务。

## 邮件与验证码

- `GET /client-api/messages`：读取本地缓存邮件（支持 `query`、`sender`、`source`、`mail_type`、`service`、`account`、`limit`、`offset`）。
- `POST /client-api/messages/delete`：删除本地缓存邮件并记录忽略 key，不影响远端邮箱。
- `GET /client-api/mail-code` / `POST /client-api/mail-code`：按指定邮箱提取最新验证码，支持 `live=1` 触发实时收信。
- `POST /client-api/fetch` / `POST /client-api/fetch-start` / `GET /client-api/fetch-status`：同步或异步取信。

## 邮箱、订阅、CPA 与接码

- `GET /client-api/accounts`、`GET /client-api/temp-addresses`、`GET /client-api/generic-accounts`
- `POST /client-api/accounts/import-pickup`、`POST /client-api/temp-addresses/import`、`POST /client-api/temp-addresses/sync-jwts`、`POST /client-api/generic-accounts/import`、`POST /client-api/accounts/delete`
- `POST /client-api/accounts/check-subscription`：在线核验订阅状态、权益详情（到期/续费/工作区/features）与 Plus 折扣/0 元试用资格。
- `POST /client-api/accounts/probe-tokens`：批量并发测活 `access_token`（双引擎均可用，返回 200 存活 / 401 失效 / 403 封禁风控 / 429 限额与延迟）。
- `POST /client-api/cf/action`：Cloudflare 多账号舰队代理（支持 `verify`、`overview`、`list-dns`、`upsert-dns`、`delete-dns`、`worker-settings`、`update-worker-vars`，双引擎严格仅请求 `https://api.cloudflare.com/client/v4`）。
- `POST /client-api/cpa/*` 与 `GET /client-api/cpa/*`：CPA 仓管巡检、修复、删除、替换上传后自动测活与 OAuth 刷新任务控制。
- `GET /client-api/dashboard-stats`：仪表盘聚合统计。
- `POST /client-api/proxy/check`：代理出口检测。
- `POST /client-api/phone-code/poll`、`POST /client-api/phone-provider/*`：长效接码平台余额、订单同步与取码。
- `POST /client-api/pool/push`：一键推池（支持 CPA `/v0/management/auth-files`、Sub2API、reg-factory 邮箱池及自定义 Webhook；云端 Worker 拦截私网并返回 `requires_local_engine`）。
- `POST /client-api/mail/provision`：一键申请新临时邮箱（支持 iCloud API `type=icloud|icloud-code` + 分享链接返回，及 CFMail `/api/new_address` / `/admin/new_address`）。
