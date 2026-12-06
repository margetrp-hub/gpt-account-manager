# GPT账号管理助手客户端接口说明

`2.4.0` 仅保留前端页面自用的 `/client-api/*`、`/healthz` 与 `/public-config` 接口；已移除的 `/admin-api/*`、`/api/*` 与 `/auth/*` 全部返回 `404`。

## 健康检查与基础配置

- `GET /healthz`：返回 `{"ok": true, "app": "gpt-account-manager", "version": "2.4.0", "mode": "personal", "engine": "local" | "cloudflare", "deploy_mode": "local" | "server", "capabilities": [...]}`（含 `mail-pool-config`、`cf-fleet`、`entitlements`、`promo-check`、`post-refresh-probe`、`token-probe`、`pool-push`、`mail-provision`）。
- `GET /public-config`：返回 `title`、`version`、`mode`、`engine`（`"local"` 或 `"cloudflare"`）、`deploy_mode`（`"local"` 或 `"server"`）、`capabilities`、`announcement`、`top_links` 与 `portable_download_url`。

## 部署模式、工作区与兼容性

- **本地部署与服务器部署**：通过 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE`（`auto` / `local` / `server`）区分当前运行形态，工作区数据按浏览器 `X-Workspace-Id` 写入服务端 `data/workspaces/<workspace-id>/`。
- **Private Network Access（CORS）**：服务响应 `OPTIONS` 与跨域请求时校验来源（含 `http://127.0.0.1`、`http://localhost`、自定义 `MAIL_PICKUP_CORS_ORIGINS` 及 `https://*.workers.dev` / `https://*.pages.dev`），并附带 `Access-Control-Allow-Private-Network: true`。
- **可选边缘兼容**：`worker/` 目录保留了无库边缘静态/公网转发路由，仅作可选兼容运行目标；遇到内网资源或 IMAP 等能力时返回 `error_code: "requires_local_engine"`。

## 页面路由别名

- `/mail-pool`、`/pool-config`：等价路由至 `/cf.html`（邮箱池配置）。

## 工作区标识

- 浏览器自动生成 `ctgptm.workspaceId` 并通过 `X-Workspace-Id` 请求头传给当前服务端（本地部署或服务器部署）。

## 邮件与验证码

- `GET /client-api/messages`：读取本地缓存邮件（支持 `query`、`sender`、`source`、`mail_type`、`service`、`account`、`limit`、`offset`）。
- `POST /client-api/messages/delete`：删除本地缓存邮件并记录忽略 key，不影响远端邮箱。
- `GET /client-api/mail-code` / `POST /client-api/mail-code`：按指定邮箱提取最新验证码，支持 `live=1` 触发实时收信。
- `POST /client-api/fetch` / `POST /client-api/fetch-start` / `GET /client-api/fetch-status`：同步或异步取信。

## 邮箱、订阅、CPA 与接码

- `GET /client-api/accounts`、`GET /client-api/temp-addresses`、`GET /client-api/generic-accounts`
- `POST /client-api/accounts/import-pickup`、`POST /client-api/temp-addresses/import`、`POST /client-api/temp-addresses/sync-jwts`、`POST /client-api/generic-accounts/import`、`POST /client-api/accounts/delete`
- `POST /client-api/accounts/check-subscription`：基于 `/backend-api/accounts/check/v4-2023-04-27`、`/backend-api/promo_campaign/check_coupon`（`plus-1-month-free` / `team-1-month-free`）与 `/backend-api/wham/usage` 核验订阅权益（到期/续费/赠送/工作区/features）及 Plus/Team 0 元试用、折扣资格，返回 `coupon_checks` 逐条证据。
- `POST /client-api/accounts/probe-tokens`：批量并发测活 `access_token`（本地与服务器部署均可用；优先探测 `/backend-api/wham/usage`，`0`/`404` 回退 `accounts/check`，返回 200 存活 / 401 失效 / 403 封禁风控 / 429 限额与延迟）。
- `POST /client-api/cf/action`：邮箱池配置 Cloudflare 代理（配合 `/cf.html`、`/mail-pool`、`/pool-config`，支持 `verify`、`overview`、`list-dns`、`upsert-dns`、`delete-dns`、`worker-settings`、`update-worker-vars`；仅允许请求 `https://api.cloudflare.com/client/v4`，`update-worker-vars` 严格仅提交 `{"bindings": [...]}`）。
- `POST /client-api/cpa/*` 与 `GET /client-api/cpa/*`：CPA 仓管巡检、修复、删除、替换上传后自动测活与 OAuth 刷新任务控制。
- `GET /client-api/dashboard-stats`：仪表盘聚合统计。
- `POST /client-api/proxy/check`：代理出口检测。
- `POST /client-api/phone-code/poll`、`POST /client-api/phone-provider/*`：长效接码平台余额、订单同步与取码。
- `POST /client-api/pool/push`：一键推池（支持 CPA `/v0/management/auth-files`、Sub2API `/api/v1/admin/accounts/data` 与自定义 Webhook）。
- `POST /client-api/mail/provision`：一键申请新临时邮箱（支持 iCloud API `type=icloud|icloud-code` + 分享链接返回，及 CFMail `/api/new_address` / `/admin/new_address`）。
