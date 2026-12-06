# 安全说明

## 凭证与数据边界

本项目定位为个人桌面与单容器工具，所有账号与配置数据只保存在用户自己的设备与浏览器中：

- 浏览器 `localStorage` 与 `IndexedDB` 保存邮箱清单、分组、邮件缓存、CPA 连接设置、Cloudflare API Token 与忽略邮件 key。
- 本机或容器 `data/workspaces/<workspace-id>/` 保存工作区邮件缓存与刷新结果，避免浏览器存储超额。
- 所有 Session 格式转换、加密备份与解密均在浏览器本地执行。

不要向仓库提交真实敏感值：

- `GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD`
- CPA management key
- Cloudflare API Token
- Sub2API 管理员 Token / API Key
- iCloud API Key
- Outlook `refresh_token` / 邮箱密码
- 临时邮箱 JWT
- 代理账号和密码

## 绑定与外网访问建议

- **本地部署**：默认仅监听 `127.0.0.1:8765`（`deploy_mode=local`），建议仅在本机浏览器中使用。
- **服务器部署（云端自建）**：Docker Compose 默认启用 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE=server` 并绑定宿主机 `127.0.0.1:8765`。对外提供访问时，请在 Nginx / Caddy 等反向代理层配置 HTTPS、Basic Auth 或访问控制列表；本个人轻量版已移除管理后台登录与 `MAIL_PICKUP_ADMIN_TOKEN`。
- **备份加密**：在 `/settings.html` 设置中心导出的全量备份支持浏览器端 WebCrypto `PBKDF2-SHA256 + AES-256-GCM` 口令加密，换机迁移或异地保存时建议设置高强度口令。

## 邮件删除

前端删除动作只删除或隐藏本地缓存邮件，并记录忽略 key，避免同一封缓存邮件反复出现。它不会删除 Microsoft 或临时邮箱服务商里的远端真实邮件。
