# 安全说明

## 凭证与数据边界

`2.0.0` 定位为个人本机 / 单容器工具，所有资料只保存在你自己的设备与浏览器中：

- 浏览器 `localStorage` 保存邮箱清单、分组、CPA 连接设置及忽略邮件 key。
- 本机或容器 `data/workspaces/<workspace-id>/` 保存完整邮件缓存与刷新结果，避免浏览器存储超额。
- GitHub Pages 上的 `converter.html` 为纯前端静态页面，所有 Session 解析与格式转换全部在浏览器本地完成，不会向远端发送任何凭证。

不要向仓库提交真实敏感值：

- `GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD`
- CPA management key
- Outlook `refresh_token` / 邮箱密码
- 临时邮箱 JWT
- 代理账号和密码

## 绑定与外网访问建议

- 默认仅监听 `127.0.0.1:8765`，建议仅在本机浏览器中使用。
- 如确需放开内网或局域网访问，请自行在防火墙或反向代理层做好访问控制；本个人轻量版已移除内置站长登录与 `MAIL_PICKUP_ADMIN_TOKEN`。

## 邮件删除

前端删除动作只删除或隐藏本地缓存邮件，并记录忽略 key，避免同一封缓存邮件反复出现。它不会删除 Microsoft 或临时邮箱服务商里的远端真实邮件。
