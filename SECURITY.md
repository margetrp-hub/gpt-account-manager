# 安全说明

## 凭证与数据边界

本项目定位为个人桌面与单容器工具，所有账号与配置数据只保存在用户自己的设备与浏览器中：

- 浏览器 `localStorage` 与 `IndexedDB` 保存邮箱清单、分组、邮件缓存、CPA 连接设置、Cloudflare API Token 与忽略邮件 key。
- 本机或容器 `data/workspaces/<workspace-id>/` 保存工作区邮件缓存与刷新结果，避免浏览器存储超额。
- 所有 Session 格式转换、加密备份与解密均在浏览器本地执行。

不要向仓库提交真实敏感值：

- `GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD`
- CPA management key
- Outlook `refresh_token` / 邮箱密码
- 临时邮箱 JWT
- 代理账号和密码

## 绑定与外网访问建议

- 默认仅监听 `127.0.0.1:8765`，建议仅在本机浏览器中使用。
- 如确需放开内网或局域网访问，请自行在防火墙或反向代理层做好访问控制；本个人轻量版已移除管理后台登录与 `MAIL_PICKUP_ADMIN_TOKEN`。

## 邮件删除

前端删除动作只删除或隐藏本地缓存邮件，并记录忽略 key，避免同一封缓存邮件反复出现。它不会删除 Microsoft 或临时邮箱服务商里的远端真实邮件。
