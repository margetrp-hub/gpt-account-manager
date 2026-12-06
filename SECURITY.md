# 安全说明

## 1. 数据存放与权限边界

本项目定位为个人桌面与单容器自托管工具（已移除多租户管理后台与 `MAIL_PICKUP_ADMIN_TOKEN`），核心数据流边界如下：

| 数据类别 | 存放位置 | 说明 |
| --- | --- | --- |
| 邮箱列表、分组、CPA 配置、CF API Token、建址凭据、推池目标预设 | 浏览器 `localStorage` 与 `IndexedDB` | 仅保存在当前用户浏览器；可通过设置中心加密导出 |
| 工作区邮件缓存、忽略 key 与刷新任务日志 | 本机或容器 `data/workspaces/<workspace-id>/` | 通过 `X-Workspace-Id` 与浏览器工作区绑定，避免浏览器本地配额溢出 |
| 12 种 Session 格式转换、WebCrypto 加解密 | 浏览器内存（本地执行） | 格式转换与加密解密均在浏览器本地完成 |

---

## 2. 禁止提交到代码仓库的敏感信息

向 Git 提交或公开分支推送前，请确认以下真实凭据未写入仓库文件、示例或测试夹具：

- `GPT_ACCOUNT_MANAGER_TEMP_SITE_PASSWORD`
- CPA management key
- Cloudflare API Token（`Account` / `Workers` / `DNS` 权限 Token）
- Sub2API 管理员 Token / API Key
- iCloud 外部 API Key / HeroSMS / SMSBower API Key
- Outlook `refresh_token`、应用客户端密钥或 IMAP 授权码
- 临时邮箱 JWT
- 代理账号与密码（`http://user:pass@host:port` / `socks5://...`）

---

## 3. 部署安全基线

- **本地部署**：默认监听 `127.0.0.1:8765`（`deploy_mode=local`），仅允许本机回环访问，风险面最低。
- **服务器部署（云端自建）**：Docker Compose 默认启用 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE=server`，并将容器端口绑定在宿主机 `127.0.0.1:8765`。**切勿直接把无鉴权的 `8765` 端口暴露在公网**；对外访问时必须在 Nginx / Caddy 等反向代理层强制配置 **HTTPS** 与 **访问控制**（Basic Auth、IP 白名单或 Zero Trust 访问网关）。
- **加密备份**：在 `/settings.html`「加密备份与安全」中导出全量配置时，建议设置高强度口令，使用浏览器原生 WebCrypto `PBKDF2-SHA256 + AES-256-GCM` 加密保护导出文件。

---

## 4. 外部接口与防误操作保护

- **Cloudflare 代理接口（`/client-api/cf/action`）**：严格校验目标地址仅允许访问 `https://api.cloudflare.com/client/v4` 并校检路径参数防止路径注入；修改 Workers 环境变量时（`update-worker-vars`）仅提交 `{"bindings": [...]}`，保留原有 `secret_text` 绑定不覆写或泄露秘钥内容。
- **在线权益与登录检测**：需用户在 `/accounts.html` 显式勾选确认并填写代理后才会向外发起请求，不会在后台静默联网。
- **邮件删除**：收件箱删除仅从当前工作区本地缓存中隐藏/删除并写入忽略 key，不会删除 Microsoft、CFMail 或 IMAP 远端邮箱中的真实邮件。
- **接码平台订单**：长效手机接码池仅同步和读取用户已购买的活跃订单，不调用任何买号、租号或自动续费接口。

---

## 5. 安全问题反馈

如发现依赖隐患或潜在凭证泄露风险，请通过 GitHub 仓库 Issue 或安全联系通道提交复现步骤与环境信息，**切勿在公开 Issue 中附带真实 Token、JWT、账号或抓包响应体**。
