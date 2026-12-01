# GPT账号管理助手客户端接口说明

`2.0.0` 个人轻量版只保留浏览器前端自用的 `/client-api/*` 与 `/healthz` 接口；原站长 `/admin-api/*`、`/api/*` 与 `/auth/*` 已全部移除并返回 `404`。

## 健康检查与基础配置

- `GET /healthz`：返回 `{"ok": true, "app": "gpt-account-manager", "version": "2.0.0", "mode": "personal"}`。
- `GET /public-config`：返回标题、版本与 `"mode": "personal"`。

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
- `POST /client-api/accounts/check-subscription`：在线核验订阅状态。
- `POST /client-api/cpa/*` 与 `GET /client-api/cpa/*`：CPA 仓管巡检、修复、删除与 OAuth 刷新任务控制。
- `GET /client-api/dashboard-stats`：仪表盘聚合统计。
- `POST /client-api/proxy/check`：代理出口检测。
- `POST /client-api/phone-code/poll`、`POST /client-api/phone-provider/*`：长效接码平台余额、订单同步与取码。
