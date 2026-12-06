# 更新记录

## 2.5.0

- **设计库升级至 `AI-Design-System v1.13.0` 与 7 套主色板**：
  - 同步升级前端设计库样式与 Token，在设置中心扩展至 7 套主色板（`Cobalt`、`Glacier`、`Jade`、`Mineral`、`Vermilion`、`Iris`、`Neutral`），新增可视化色点预览芯片与微组件实时预览区，支持外观偏好即时保存并同步刷新顶栏按钮文案。
- **线性 SVG 图标体系与全站视觉对齐**：
  - 将 9 大核心模块导航与设置中心分组图标全面升级为细线性内联 SVG；统一全站品牌名称、顶栏 `GitHub` 链接与操作提示文案，消除残余 Emoji 与历史部署术语。
- **全局快捷命令面板（`Ctrl/Cmd + K` 与 `/`）**：
  - 顶栏新增「命令」快捷触发胶囊，实现玻璃态命令面板（`openCommandPalette`）：支持中英文搜索跳转 9 大页面、切换明暗外观、7 套设计库色板与界面密度，内置输入法合成保护（`isComposing` / `keyCode === 229`）、Focus Trap 与关闭焦点还原，并支持 `/` 快速聚焦当前页搜索框。
- **全站 9 页深色模式高对比适配与布局精修**：
  - 优化主 CTA 按钮、复选框、原生 `<select>` 渐进增强（`appearance: base-select` + `::picker(select)`）与黏性表头；统一适配 `/cf.html`、`/mailboxes.html`、`/accounts.html`、`/warehouse.html`、`/refresh.html`、`/converter.html` 与 `/dashboard.html` 的暗黑玻璃表面、指标卡、队列面板与日志区对比度。
  - 桌面端加宽收件箱左侧栏至 `312px` 并重构双行邮箱条目完整展示地址，修复工具区与分页「批量删除」按钮宽度、导入分组提示一致、清空本地彻底重置分类、`/mailboxes.html` 操作列防裁切与 `/accounts.html` 首屏紧凑统计条。
- **在线演示迁移至 `https://mail.yhoo.lol`**：
  - 下线旧 GitHub Pages 静态构建工作流与入口，仓库文档与演示入口统一切换至 `https://mail.yhoo.lol`。

## 2.4.1

- **回归「本地部署 / 服务器部署（云端自建）」双形态**：
  - `server.py` 新增 `detect_deploy_mode()`（支持 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE=auto|local|server`），在 `/healthz` 与 `/public-config` 暴露 `deploy_mode`，顶栏与设置中心实时标注运行状态。
  - 清理配置与仓库说明中不相关的推广预设，并从 GitHub Pages 静态发布中移除离线 `converter.html`。
- **重构「邮箱池配置」（`/cf.html`、`/mail-pool`、`/pool-config`）与三层分组导航**：
  - 将导航重整为「邮箱与查码 / 账号与凭证 / 统计与系统」三层结构，在邮箱池配置页集中管理 Cloudflare 多账号、Workers 环境变量、域名 DNS 解析以及 iCloud / CFMail 临时邮箱建址。
- **外部接口协议真实化对齐**：
  - **账号权益与优惠资格检测**：对齐 `/backend-api/accounts/check/v4-2023-04-27`、`/backend-api/promo_campaign/check_coupon`（`plus-1-month-free`、`team-1-month-free`）与 `/backend-api/wham/usage`，严格区分 0 元试用、折扣与付费套餐；可选安装 `curl_cffi` 增强浏览器 TLS 指纹。
  - **一键推池与 Token 测活**：推池对齐 Sub2API `POST /api/v1/admin/accounts/data`（标准 `sub2api-data` v1）与 CPA `/v0/management/auth-files`，移除旧虚构目标并对旧配置平滑迁移；`POST /client-api/accounts/probe-tokens` 优先探测 `/backend-api/wham/usage`；Cloudflare `PATCH /settings` 严格仅提交 `{"bindings": [...]}`。
- **界面交互与仓库文档同步**：
  - 重构收件箱状态栏为带状态圆点与计数胶囊的紧凑样式（空态自动隐藏），优化全站说明文案并同步更新仓库文档与脱敏截图。

## 2.4.0

- **新增邮箱池配置页（`/cf.html`、`/mail-pool` + `/client-api/cf/action`）与三层分组导航**：
  - 将导航重整为「邮箱与查码 / 账号与凭证 / 统计与系统」三层结构，把 Cloudflare 多账号、Workers 环境变量、域名 DNS 与 iCloud / CFMail 临时邮箱建址整合到「邮箱池配置」。
  - 后端新增 `worker/cf.mjs` 与 `server.py` `cf_fleet_action`（严格限定请求 `https://api.cloudflare.com/client/v4`、`PATCH /settings` 仅提交 `bindings`，并防路径注入）。
- **回归本地部署 / 服务器部署双状态**：
  - `server.py` 新增 `detect_deploy_mode()`（通过 `GPT_ACCOUNT_MANAGER_DEPLOY_MODE=auto|local|server` 或监听地址/运行态自动识别），在 `/healthz`、`/public-config` 暴露 `deploy_mode`，前端顶栏与 `/settings.html` 同步显示当前为「本地部署」或「服务器部署」。
  - `scripts/build_pages.py` 移除 GitHub Pages 静态 `converter.html` 输出，并清理配置与文档中不相关的顶部展示预设与推广文案。
- **对齐真实生产接口的账号权益与促销资格检测**：
  - 对齐 `reg-factory` 生产实现，基于 `/backend-api/accounts/check/v4-2023-04-27`、`/backend-api/promo_campaign/check_coupon`（`plus-1-month-free`、`team-1-month-free`）与 `/backend-api/wham/usage` 解析套餐、到期/续费/赠送标记（`is_gratis`）、工作区与核心功能 `features`，严格区分 `Plus 0元试用`、`Plus折扣可用`、`Team 0元试用`、`已是付费套餐` 与 `无可用活动`，并展示 `coupon_checks` 实测证据；可选安装 `curl_cffi` 增强浏览器 TLS 指纹。
- **完善 401 刷新/上传后测活闭环**：
  - `cpa_client.repair_401`、`refresh_lifecycle` 与 `worker/cpa.mjs` `/client-api/cpa/replace-auth` 上传后自动回查并探测真实可用性（200 存活 / 401 仍失效 / 403 风控）；`refresh_lifecycle_service.py` 明确标出 `post_refresh_401` 与 `verified_alive` 汇总。
  - 新增 `POST /client-api/accounts/probe-tokens`（优先探测 `/backend-api/wham/usage`，`0`/`404` 时回退 `accounts/check`），`/refresh.html` 新增「刷新成功后自动测活」勾选框与「刷新后测活」一键批量复测按钮，`/warehouse.html` 同步展示测活存活徽章。
- **真实推池协议对齐与界面文案细节收敛**：
  - 一键推池（`server.py` `push_items_to_pool` + `worker/pool.mjs`）严格对齐 Sub2API `POST /api/v1/admin/accounts/data`（标准 `sub2api-data` v1），移除虚构推池目标类型，旧配置平滑迁移。
  - 重构收件箱状态栏为带状态圆点与计数胶囊的紧凑样式（空态自动隐藏），精简全站说明文字并同步更新仓库文档与接口说明。

## 2.3.0

- **同步上游 `gtxx3600/GPTSession2CPAandSub2API` 最新转换逻辑**：
  - 新增原生 **Codex CLI（`~/.codex/auth.json`）** 导出（`codex`），生成 `auth_mode: "chatgpt"`、`OPENAI_API_KEY: null`、`tokens` 与 `last_refresh`，缺少 `refresh_token` 时保留空字符串。
  - 修复 `sub2api` 可刷新账号过期字段行为：当输入包含真实 `refresh_token` 时，自动省略 `expires_at`、`auto_pause_on_expired` 与 `credentials.expires_at` / `credentials.expires_in`；无 `refresh_token` 的短效 Session 保留 JWT `exp` 秒级时间戳。
- **扩充 Session 转换器至 12 种输出格式与双向互转**：
  - 新增 **OpenCode（`~/.local/share/opencode/auth.json`）** OAuth JSON 导出与反向导入识别。
  - 新增 **New API / One API** 渠道导入 JSON（`type: 1`、`key`、`models`、`other`）导出与反向识别。
  - 新增 **TXT 批量**（`email----access_token----refresh_token----account_id----plan_type`，支持反向贴回或上传 `.txt` 互转为任意格式）、**CSV 表格**（RFC 4180 转义）与 **`.env 变量`**（多账号自动加 `_1` / `_2` 后缀），并按目标格式匹配 `.json` / `.txt` / `.csv` / `.env` 文件名与下载后缀。
- **在线模式联动与响应排版**：
  - 转换结果工具栏在 L1/L2 引擎页面自动显示 **「一键推池」** 按钮（GitHub Pages 离线构建自动隐藏），可将转换结果一键推送到 CPA / Sub2API / Webhook；12 枚格式按钮重构为桌面自适应换行 + 移动端 3 列栅格。

## 2.2.0

- **消费 `AI-Design-System` 0.7.0 统一设计语言**：引入 `@ai-design-system/tokens` 与 `@ai-design-system/styles`（`tokens.css` / `core.css` / `languages.css` / `effects.css`）并与 Glacier Liquid Glass 2.2 桥接，新增基于 `--ui-spot-x` / `--ui-spot-y` 的 1px 指针追踪光学边缘微光，全站统一弹窗与 `Esc` 关闭、紧凑/标准密度及字号实时缩放。
- **新增统一双栏设置中心（`/settings.html`）**：集中管理外观（深浅色/色板/密度/字号/光学微光）、双引擎切换与本机探活、iCloud / CFMail 一键建址凭据、个人推池目标预设与 AES-256-GCM 口令加密备份。
- **新增「一键测活诊断条」与「一键推池」**：邮箱管理页（`/mailboxes.html`）支持 4 并发一键测活与 4 格健康分桶过滤（`存活可用` / `需切本机` / `授权/配置异常` / `待测活`）；邮箱管理页与凭证刷新页（`/refresh.html`）支持一键推池（CPA Auth JSON、Sub2API、TXT/Webhook）或零配置一键复制，后端新增 `POST /client-api/pool/push` 与 `POST /client-api/mail/provision`。
- **新增「极速查码条」与邮箱导入预设芯片**：收件箱（`/`）顶部新增最近验证码一键复制卡片条、登录链接直达按钮、封禁邮件提醒与 3 步上手引导卡；导入弹窗内置 8 枚一键预设芯片（Outlook、CFMail、iCloud 分享链接、iCloud API、外部接码 API、Gmail、QQ、163）并修复 URL-only 分享链接预检误报。
- **WebCrypto 口令加密备份**：`local-store.js` 新增 PBKDF2-SHA256 + AES-256-GCM 加解密导出与自动识别加密文件解密导入。

## 2.1.0

- **L1 Cloudflare Workers 云端引擎**：新增 `wrangler.jsonc` 与 `worker/` 无状态路由，支持 `Deploy to Cloudflare` 部署；用户账号、邮件缓存与统计数据全部保存在浏览器 `IndexedDB`（`gam_local_mail_v1`）与 `localStorage`，零服务端存库；支持环境变量配置顶部自定义链接（`GROUP_URL`、`DOCS_URL` 等）与可关闭公告条（`ANNOUNCEMENT`）。
- **L2 本机免安装便携引擎与无缝双引擎切换**：`server.py` 新增 PyInstaller 打包兼容、`--port` / `--open` / `--no-browser` 端口顺延与自动打开浏览器、`Access-Control-Allow-Private-Network: true` 安全 CORS 预检；新增 `scripts/build_portable.py` 与 Release 工作流自动构建 `gpt-account-manager-win-x64.zip`。
- **复用 reg/next 取信与智能提取能力**：新增 `icloud-api`（分享链接/API 取信）与 `external-api`（占位符与结构化 JSON 优先取码）两种无状态邮箱模式；CFMail `temp` 优先请求 `/api/parsed_mails` 并在 `404` 时回退 `/api/mails`；新增防 CSS 伪码拦截及 `ABCD-1234` 短横线验证码识别，补充 Gmail/QQ/163 应用专用密码指引。
- **Glacier Liquid Glass 2.2 双主题 UI**：升级 `static/forge-theme.css`、静态展示主页与全站顶栏，提供浅色冰川 / 深色午夜极光一键切换、双引擎切换弹层及云端/本机无缝切换引导（`requires_local_engine`）。

## 2.0.0

- **个人向轻量化重构**：移除全部管理后台与多租户运维模块，包括 `/admin.html`、`/login.html`、`/health.html`、`/recover.html`、`/cdk.html`、`/api.html`、`/plugins.html`、`/admin-api/*`、`/api/*`、`/auth/*`、公共池推送、宿主机 `upgrade-agent`、`deploy/` 运维脚本及首页统计徽章。
- **保留全部 7 个个人核心工具并扁平化主导航**：收件箱（`/`）、邮箱管理（`/mailboxes.html`）、订阅管理（`/accounts.html`）、CPA 仓管（`/warehouse.html`）、凭证刷新（`/refresh.html`）、Session 转换（`/converter.html`）与风险仪表盘（`/dashboard.html`）。
- **零配置本机与 Docker 启动**：移除必填 `MAIL_PICKUP_ADMIN_TOKEN`，新增 `start.bat`、`start.sh` 与免 `.env` 的 `docker-compose.yml`，健康检查收敛为无鉴权 `GET /healthz`。
- **GitHub Pages 静态主页发布**：新增 `scripts/build_pages.py` 与 `.github/workflows/pages.yml`，自动构建静态项目主页并部署到 GitHub Pages。
- 原多租户运营版已归档至 Git tag `legacy/v1.3.6`。

## 1.3.6

- 修正微软自动收信顺序：现在优先使用真正的 Microsoft Graph `graph.microsoft.com/v1.0`，失败后再回退 IMAP 和旧 Outlook API 兼容通道。
- Graph 换取访问令牌优先使用个人 Microsoft 账户 `consumers` 端点，并只请求 `Mail.Read` 与 `offline_access`；不再把 IMAP scope 或旧 Outlook API 当成 Graph。
- 明确区分“Graph 权限不足”“Graph 收信失败”和“refresh_token 已过期/撤销”。有效 Graph 凭证可直接通过 Graph 读取邮件；已过期的 RT 仍需重新授权，不能由切换通道绕过。
- 增加 Graph 优先、个人账户 token endpoint、自动回退顺序的回归测试。

## 1.3.5

- 修正 Outlook 自动收信链路：优先使用微软当前的 IMAP OAuth scope，并保留 Graph 与兼容路径回退；短暂网络、TLS 中断会在当前通道内自动重试，授权服务返回的新 refresh token 会写回当前工作区。
- 修复异步收信完成后账号状态和轮换凭据没有可靠落盘的问题。结果只合并到本次执行且已存在的邮箱，不会把临时请求账号写入邮箱库，也不会覆盖未选中的邮箱。
- 邮件删除新增服务端忽略记录和写入锁。单封或批量删除后的邮件不会在下一次收信时重新进入缓存，并减少删除与收信并发时的状态竞争。
- 收件箱搜索支持主题、正文、验证码、链接、发件人和收件邮箱；新增服务来源与邮箱活跃度筛选，邮件列表同时显示服务和邮件类型。
- 长效手机接码收敛为“连接平台、同步号码、绑定账号、接收验证码”四步流程，常用配置保持在主流程，高级端点和手动订单放入折叠区。
- 仪表盘和 Session 转换进入主导航，插件中心移除重复入口；工作区标识增加 Cookie 兜底，降低浏览器本地指针丢失后切到空工作区的概率。
- 回归测试增加到 134 项，覆盖微软授权路径、通道重试、异步结果持久化、邮件删除防回流、服务分类和工作区恢复。

## 1.3.4

- Outlook Graph / Outlook API 取信改为保留清洗后的完整 HTML 正文与链接，普通邮件不再只显示 `bodyPreview` 摘要；邮件去重同时忽略邮箱地址大小写。
- 临时邮箱取信会复用当前工作区配置的全局站点密钥；未配置时明确显示为“可选”，不再误导为邮箱凭据缺失。
- 对照 HeroSMS 官方 OpenAPI 补齐已有订单的完整管理路径：`getActiveActivations` 现在按 `start / limit=100` 分页同步；`setStatus` 已接入“请求下一条短信 / 完成订单 / 取消订单”三个官方状态值。结束订单会保留记录但不再自动分配给刷新任务。
- 修复兼容接口对 `ACCESS_BALANCE`、`ACCESS_RETRY_GET`、`ACCESS_ACTIVATION`、`ACCESS_CANCEL` 等成功响应的误判，文本余额可以正常显示。
- 长效手机区重排为“模式、平台连接、号码与绑定、已同步号码与订单”四段；平台连接配置会保存在当前工作区，刷新页面后不再需要重复填写 API Key 或兼容端点。
- 批量号码导入只在“批量池”模式显示，避免 1 对 1 绑定时混入无关输入项；号码列表支持直接请求短信、完成或取消平台订单。
- 手机号区继续收紧为“接码平台 / 号码绑定 / 号码与订单”三块：订单列表支持按全部、已绑定、可分配、已结束筛选，并直接显示服务、国家、运营商、费用、到期时间、最近短信和可否继续收码。
- 兼容 HeroSMS / SMSBower 文本与 JSON 返回：`response` / `result` / `status` / `data` 中的成功或错误文本都会识别；同步订单会保留 `smsCode`、`smsText`、运营商、费用、货币、到期和 `canGetAnotherSms` 等订单字段。

## 1.3.3

- 重做凭证刷新页的长效手机区：平台连接、手机号保存、批量导入和已绑定号码收敛为一条紧凑流程，移除重复的“手机号对照单”，未选中刷新账号时不再占用手动填码区域。
- HeroSMS 已补齐官方 SMS-Activate 兼容协议中的 `getBalance`、`getStatusV2`、`getActiveActivations`；SMSBower 补齐 `getBalance`、`getStatus`、`getActiveActivations`。现在可验证 API Key、同步已有活跃订单，并将订单号、号码、服务和国家信息合并进本地手机池。
- 修复平台 JSON 错误分类：SMSBower 的 `No access` 会明确显示为“接码平台密钥无效”。同时订单号、手机号、余额等元数据不再被误判为短信验证码。
- 新增 `docs/phone-providers.md`，记录内置平台端点、已支持操作、自定义 API 占位符和不支持的边界。

## 1.3.1

- 修复邮箱服务首页左侧邮件列表顶部工具条在窄列下重叠的问题：邮件类型、每页数量、翻页和批量删除现在会按两行紧凑网格排列。
- 静态资源版本号提升到 `1.3.1`，让线上浏览器重新拉取新的样式文件。

## 1.3.0

- 新增工作区找回页 `/recover.html`，支持当前浏览器工作区恢复、管理员查看服务器工作区摘要，以及本地导出 / 导入备份。
- 备份恢复支持可选密码加密，恢复时会还原账号、分组、队列和常用设置，但不会导出管理员工具 token。
- 修复新用户共享硬编码默认工作区的问题，避免不同浏览器实例互相看到同一个默认空间。
- 更新静态资源版本号到 `1.3.0`，让前端脚本自动换新。
- 本地回归测试保持通过：`92 passed`。

## 1.2.0

- 修复线上邮箱管理页初始化顺序问题：先创建邮箱账号模型，再读取当前工作区邮箱资产，避免页面显示 0、按钮看起来失效。
- 修复凭证刷新页长效手机池初始化顺序问题：手机池 helper 变量提前进入作用域，刷新队列不再因为前端脚本报错停在空状态。
- 版本号提升到 `1.2.0`，让线上静态资源 URL 自动换新，减少浏览器继续缓存旧 `mailboxes.js` / `refresh.js` 的概率。

## 1.1.1

- 凭证刷新页继续完成前端分层整理：新增 `refresh-source-list.js`、`refresh-manual-code.js`、`refresh-phone-pool.js` 和 `refresh-queue-model.js`，把来源列表、邮箱验证、手动验证码弹窗、长效手机池和本地刷新队列拼装从主文件里抽出来，`refresh.js` 从 4300+ 行收薄到更容易继续维护的体量。
- 邮箱管理页新增“加入刷新队列”批量入口，真正按当前勾选邮箱把账号推进刷新队列；首页、邮箱管理页和刷新页共用同一套本地队列模型，减少三个页面各自维护一套入队逻辑带来的回归风险。
- 首页和刷新页继续收紧界面交互：来源列表、手动邮箱码/手机码、长效手机绑定与拉码、删除刷新队列但保留邮箱库等关键行为统一走共享 helper，主文件更多只保留桥接和事件绑定。
- 这一版重点不是再加新页面，而是把已有刷新链路继续拆稳，给后续继续拆 `refresh-runner / job-polling / login-payload` 和整理 `styles.css` 打好基础。
- 当前这一轮整理后，回归测试仍然保持 `89 passed`。

## 1.1.0

- 并行完成三条核心基础设施升级：A1 仪表盘/活动统计 SQLite 查询层、A2 登录任务状态 SQLite 持久化、A3 邮件缓存 SQLite 化，项目从“JSON 为主、SQLite 试探接入”推进到“活动与邮件缓存已有稳定 SQLite 主路径”。
- `dashboard_stats.py` 新增面向活动路径的 SQLite 优先统计入口，`refresh_results / login_history` 支持可复用的 SQLite 查询接口，同时保留旧 JSON 兼容兜底和自动回填。
- 新增 `storage/login_job_store.py`，把登录任务关键状态、日志、手动邮箱码/手机码、终止状态和重启恢复写入 SQLite；服务重启后会恢复队列/历史视图，未完成任务统一标记为 `login_interrupted`，避免前端无限轮询假运行状态。
- 新增 `storage/message_sqlite_store.py`，邮件缓存现在支持 SQLite sidecar，服务端读取邮件缓存优先走 SQLite；如果只有旧 `messages.json`，首次读取会自动回填到 SQLite，同时继续兼容现有前端接口和 `public` 工作区 root/workspace 双路径缓存。
- 补齐 `tests/test_dashboard_stats.py`、`tests/test_login_job_store.py`、`tests/test_login_job_persistence.py`、`tests/test_message_store.py` 等回归覆盖，当前这一轮合并后的总测试结果为 `89 passed`。

## 1.0.8

- 活动数据读取正式切到 SQLite 优先：`refresh_results` 和 `login_history` 现在会先读 `.sqlite3` sidecar，没有 sidecar 时再回退到原有 JSON 快照。
- 旧 JSON 活动数据第一次被读取时会自动回填到 SQLite sidecar，不需要额外的手工迁移步骤；这样现有部署升级后，活动数据会自然完成“边读边迁”。
- 扩展 `tests/test_activity_store.py`，补齐旧 JSON 回填 SQLite 的覆盖，确保这次不是只做双写，而是真正把活动读取主路径切到了更稳的持久化层。

## 1.0.7

- 开始把活动数据从纯 JSON 向更稳的持久化层推进：新增 `storage/activity_sqlite_store.py`，为刷新结果和登录历史生成 SQLite sidecar。
- `storage/activity_store.py` 现在在保持原有 JSON 快照兼容的同时，会把刷新结果和登录历史双写到对应的 `.sqlite3` 文件里，为后续把活动查询和统计逐步切到 SQLite 做准备。
- 新增 `tests/test_activity_store.py`，覆盖刷新结果和登录历史的快照写入、追加更新以及 SQLite sidecar 建表和去重行为，确保这次落地是“先稳接口，再迁存储”。

## 1.0.6

- 继续完成 `server.py` 的 HTTP 分发拆层，新增总的 `http_handlers.py`，把公共 GET、管理员 GET、client API、workspace API、认证 POST 和管理员 POST 统一移入独立分发模块。
- `server.py` 里的 `Handler` 现在主要保留 `BaseHTTPRequestHandler` 外壳、鉴权辅助、工作区解析、静态文件服务和 JSON 输出底层方法，通用路由不再继续堆在一个巨型 `if/elif` 里。
- 新增 `tests/test_http_handlers.py`，覆盖 public-config、client accounts、workspace messages、auth login、client fetch、workspace import 和静态页兜底，保证完整分发层拆完后主路径仍然稳定。

## 1.0.5

- 继续拆分 `server.py`，把 CPA 仓管和凭证刷新相关的客户端 HTTP 路由独立到新的 `cpa_http_handlers.py`，包括登录状态查询、生命周期刷新、401 扫描/修复、auth 替换、手动填码、任务终止和已停用 OAuth 路径提示。
- `Handler` 里的 CPA/刷新路由分支改为调用独立 handler 模块，`server.py` 继续收缩成入口层，后面再拆 `http_handlers` 其他部分时能沿着同样的模式继续推进。
- 新增 `tests/test_cpa_http_handlers.py`，覆盖 CPA 登录状态、生命周期刷新、登录启动参数补丁、登录异常分类和已停用 OAuth 接口，保证路由抽离后返回结构保持稳定。

## 1.0.4

- 继续拆分 `server.py`，把凭证生命周期刷新逻辑独立到新的 `refresh_lifecycle_service.py`：统一接管 RT / session_token / access_token 三条刷新与探测路径，减少 `server.py` 和 `cpa_client.py` 之间的隐式耦合。
- `server.py` 保留兼容旧调用的薄包装入口，`cpa_client.py` 改为直接依赖新的生命周期 service 方法，后面继续拆 `http_handlers`、刷新预算和错误聚合时，不需要再穿回主文件里找一堆 helper。
- 新增 `tests/test_refresh_lifecycle_service.py`，覆盖空请求、RT 成功刷新、封禁 RT 分类、access_token 探测和汇总计数，保证这次抽离有回归保护。

## 1.0.3

- 继续推进 `server.py` 分层，这一轮先把 CPA 远端交互和仓管操作独立成新的 `cpa_client.py`，把 OAuth 授权入口、auth file 上传/下载、401 巡检、批量修复、删除和生命周期刷新从主文件里抽出来。
- `server.py` 里的 CPA 路由现在只保留薄入口，旧的 CPA helper 已清理掉，后面继续拆 `refresh_state_machine`、`http_handlers` 和更多 provider 时，边界会更清楚。
- 新增 `tests/test_cpa_client.py`，直接覆盖 CPA OAuth 启动、auth 替换探测和 401 生命周期筛选，保证这次分层不是只挪代码、没有回归保护。

## 1.0.2

- 继续收紧工作区级数据隔离：工作区邮件查询、已保存邮箱收信和收信结果落盘统一走新的消息查询服务与收信服务封装，减少 `server.py` 里的重复筛选和状态写回逻辑。
- 修复邮箱列表与凭证刷新队列在恢复轮询、重新入队和手动单个执行时的边界行为，避免任务状态刷新把不可见筛选项、旧轮询状态或重复日志重新带回来。
- 提升前端同步稳定性：邮箱同步、收信状态轮询增加超时保护和更细粒度的局部刷新，降低页面长时间挂起时整块 UI 一起抖动的概率。

## 1.0.1

- 修复首页邮箱清单“全选后再搜索”时的收取范围判断：当前如果已经通过搜索、来源或分类把可见邮箱缩小，点击“收取邮件”会优先只处理当前可见且被勾选的邮箱，不再把隐藏掉的旧选中邮箱一起带进去。
- 静态资源版本提升到 `1.0.1`，避免浏览器继续缓存 `1.0.0` 的旧 `client.js`，导致收取范围修复不生效。

## 1.0.0

- 版本号正式提升到 `1.0.0`，把这一阶段已经稳定下来的收件箱、邮箱管理、订阅管理、凭证刷新、CPA 仓管、仪表盘和 Docker 部署能力收成首个里程碑版本。
- 收信链路继续按来源拆开处理：Outlook / Microsoft、临时邮箱 JWT、其他 IMAP / POP3 邮箱分别走各自取信逻辑，同时统一错误分类、导入入口和页面命名。
- 邮件缓存改为服务端工作区存储，首页、邮箱管理、刷新页和仪表盘围绕同一份工作区数据协作，减少浏览器 `localStorage` 超额和多用户串数据风险。
- 凭证刷新保持协议状态机主链路，补齐邮箱验证码、手机验证码、失败分类、手动填码、终止任务和队列执行等关键交互，便于把错误收敛到可处理类型。
- 页面结构完成一轮整理：主线聚焦收件箱、邮箱管理、订阅管理、CPA 仓管和仪表盘；凭证刷新、Session 转换、部署自检等能力进入插件入口，适合继续按模块迭代。
- 部署方式以 Docker Compose 为主线，补齐迁移脚本、升级 agent、自检页面和版本化静态资源，方便 VPS 持久化部署、同步升级和回滚排查。

## 0.8.5

- 第一阶段拆分 `server.py`：新增 `storage/workspace.py`，把工作区 ID 归一化、工作区文件路径、JSON 读写和数据计数集中到数据隔离层，降低邮箱库和刷新队列互相影响的风险。
- 新增 `mail_providers.py`，统一维护其他邮箱主机推断、收信模式归一化、Microsoft provider 顺序、收信错误分类和并发收信调度；`server.py` 只保留具体取信实现和薄包装。
- 新增 `refresh_state_machine.py`，先把刷新任务的细阶段拆成 `checking_mail / waiting_code / building_auth / syncing_cpa / success / failed` 等状态，同时继续兼容前端使用的 `queued / running / success / failed`。
- 清理 `server.py` 里重复的邮箱 provider 常量、错误标签和并发调度代码，为后续继续拆 `cpa_client`、`dashboard_stats` 和 `http_handlers` 留出清晰边界。

## 0.8.4

- 修复导入弹窗按邮箱服务显示错误示例的问题，临时邮箱模式不再出现 Outlook 四段格式。
- “其他邮箱”入口补充 163、QQ、iCloud、Gmail 等 IMAP/POP3 示例，避免用户误以为只支持 Outlook 和临时邮箱。
- 首页、邮箱管理页、刷新页和仪表盘统一使用“其他邮箱”命名，并修复动态导入提示被语言切换缓存回滚的风险。
- README 补充收件箱、风险仪表盘、CPA 仓管、Session 转换和部署自检等新增页面截图，并加入后续优化路线图。

## 0.8.3

- 修复首页左侧邮箱清单标题区统计重叠，改为两列来源筛选按钮。
- 邮箱清单支持按全部、Outlook、临时、其他来源点击筛选，其他会兜底普通邮箱和未知来源邮箱。
- 切换来源筛选时自动清理隐藏行的勾选状态，避免批量操作误带不可见邮箱。

## 0.8.2

- 版本号切换为语义化数字版本，后端健康检查、`package.json` 和静态资源缓存串统一使用 `0.8.2`。
- 首页收信固定走工作区隔离的 `/client-api/fetch-start` 后台任务，不再因打码凭证回退到全局 `/api/fetch`。
- CPA 仓管页移除手动 Session JSON 兜底入口，401 修复统一加入凭证刷新队列执行协议登录。
- 清理已停用的手动 OAuth 包装函数和前端旧样式，保留旧接口的明确停用响应，方便老页面得到可读错误。

## 2026-06-03 dashboard-insights

- 仪表盘新增风险摘要、缓存邮件趋势、邮件分类分布、取信来源分布、邮箱状态和邮箱错误类型统计。
- `/client-api/dashboard-stats` 增加风险级别、最新缓存时间和邮件流量统计，继续保持只读，不触发取信或删除。
- 优化仪表盘响应式布局和中英文文案，并统一静态资源版本避免浏览器缓存旧脚本。

## 2026-06-03 dashboard-stats

- 新增工作区风险仪表盘，汇总封禁邮件趋势、今日/近 7 天/周期封禁数量、涉及邮箱、域名排行和最近封禁邮件。
- 新增 `/client-api/dashboard-stats` 只读接口，基于当前工作区缓存邮件、邮箱资产和刷新结果生成统计，不触发取信或删除。
- 顶部模块导航新增“仪表盘”入口，并补充中英文切换文案。

## 2026-06-03 generic-mail-provider

- 新增普通邮箱取信入口，支持 IMAP/POP3 自动推断以及 CloudMail/LuckMail/Inbucket 类 API 取信。
- 邮箱管理页支持普通邮箱导入、同步、筛选、导出和删除。
- 凭证刷新页的邮箱预检和登录取码链路支持普通邮箱，并补充对应中文错误分类。

## 2026-06-01 server-mail-cache

- 邮件正文和 HTML 改为写入服务端工作区缓存 `data/workspaces/<workspace>/messages.json`，浏览器不再保存完整邮件数组。
- 首页邮件列表改成从 `/client-api/messages` 分页读取，筛选、分页、单封删除、批量删除都直接操作服务端缓存。
- 收信接口只返回轻量结果：邮件数量、验证码列表和首个验证码，避免大批邮件触发浏览器 `localStorage` 配额错误。
- CPA 仓管页“收取验证码”不再写 `ctgptm.mail.messages`，只使用轻量验证码摘要。
- 刷新页邮箱验证改为使用 `codes / first_code / has_verification_code / message_count`，不再依赖完整邮件正文返回。

## 2026-06-01 fetch-background

- 邮箱读取改为后台任务：前端只启动任务并轮询状态，后端继续直接连接 Outlook / 临时邮箱 API 收信，避免网页长请求被 Nginx/Cloudflare 504 截断。
- 撤销整批 45 秒截止线；大量邮箱会按并发池继续跑完，不会把还没排到的邮箱统一标成取信超时。
- 前端遇到 504/HTML 网关错误时显示可读提示，不再把整页错误 HTML 当作业务错误展开。

## 2026-06-01 outlook-scroll

- 修复首页左侧邮箱清单固定高度下无法滚动的问题，选择 20 / 50 条时不再裁掉后续邮箱。
- Outlook 自动收信优先走 IMAP，并保留 Graph / Outlook API 作为回退；Graph 401 不再把 IMAP 可用账号误标为失败。
- IMAP token 刷新顺序改为优先 `login.live.com`，兼容更多 Outlook 四段凭证。
- 前端收信方式统一规范为 `auto / graph / imap`，选择单一路径失败时会提示切回微软自动。

## 2026-06-01 final

- 增加轻量国际化脚本，默认中文，右上角可切换中文 / EN。
- 语言选择保存在当前浏览器，本地刷新和页面跳转后保持一致。
- 覆盖顶部导航、主要工作台按钮、筛选项、表头、常见提示和输入框占位文案。
- 国际化层只翻译界面固定文案，不处理用户邮箱、token、代理 URL 或日志里的业务数据。

## 2026-06-01

- 刷新页新增“验证邮箱”按钮，先独立检查取码邮箱是否可收件、当前是否能读到验证码邮件。
- 验证邮箱会自动使用当前工作区保存的真实取码凭证，避免把前端打码后的 Outlook/临时邮箱凭证误判为失败。
- 已验证失败或未验证的邮箱不会直接加入刷新队列，避免把坏邮箱带进 OAuth 刷新流程。
- 邮箱验证结果写回左侧邮箱状态：可收件、未发现验证码、Graph/IMAP 收信失败、临时邮箱 JWT 无效等。
- 邮箱管理页权限类型改为 `JWT`、`Graph/IMAP`、`Graph+IMAP+密码`，导入类型下拉只保留邮箱名称，不再误写成 OAuth。
- README 增加脱敏界面截图，关键邮箱、token、代理信息已打码。
- 邮箱管理页继续打磨：左侧邮箱管家改为浅色高对比，不再被全局玻璃主题冲淡。
- 邮箱管理页移除异常主分类；异常邮箱只在邮箱名旁标红“（错误）”。
- 新增独立“邮箱管理”页面：左侧分类统计，右侧表格管理，支持搜索、来源/分组筛选、分页、批量复制、批量分组、导出备份和批量删除。
- 邮箱管理页支持 Outlook 邮箱和临时邮箱导入；临时邮箱导入新增工作空间级接口，导入后刷新页也能同步到。
- 顶部功能导航增加“邮箱管理”入口，避免把邮箱资产管理继续堆在凭证刷新页里。
- 刷新队列顶部统计改成可点击筛选：队列、等待、执行中、成功、失败都能直接切换列表。
- 失败账号清理改为按“已选账号 / 当前失败筛选 / 全部失败”批量处理，不再只限制封禁、账号不存在等确定失败类型。
- 左侧已导入邮箱增加“移除所选”，可在成功/失败/需要接码筛选后批量移除对应取码资料和队列记录。
- 邮箱验证码、手机验证码都改为按需弹窗输入，默认继续自动收码，不再在页面常驻输入框。
- 正在执行或排队的账号增加“终止”，后端轮询邮箱码/手机码时会响应终止并停止等待。
- 长效手机池进一步压缩为折叠内紧凑布局，手动手机验证码改为弹窗填写。
- 凭证刷新改为队列优先：单个账号按钮只加入队列，统一由刷新页顺序执行，避免手动点击时绕过排队。
- CPA 异常扫描台和仓管页的刷新动作改为“加入刷新队列”，不再在原页面直接启动登录任务。
- 协议登录默认走邮箱验证码路径，避免把 Outlook/临时邮箱的取码凭证误当成 OpenAI 登录密码提交。
- 优化邮箱验证码链路：支持 passwordless 发码接口，按真实收信时间过滤旧验证码，并修正验证码提取误识别英文单词的问题。
- 增加 OAuth 手机二次验证状态机：识别 `phone_otp_select_channel` / `/phone-otp/select-channel`，进入短信通道后等待长效手机 API 或手动手机验证码。
- 长效手机接码池支持批量导入、1 对 1 绑定、按手机号尾号匹配账号，并把手动输入的手机验证码回传给正在运行的登录任务。
- 代理处理增加粘性会话：支持 `{session}` 占位符，并对部分代理服务自动追加 session；同一账号执行前会复检出口 IP 是否稳定。
- 网络错误分类细化为 DNS 失败、代理超时、代理 TLS 中断、代理连接失败、代理出口不稳定等大类，减少“登录失败”这类笼统提示。
- 刷新失败自动重试扩展到可恢复的代理、DNS、风控和 OAuth 步骤异常；确定失败类账号继续保持不可重试。
- sub2api / CPA 导出继续保持成功结果里的 `auth_file` 结构，成功刷新记录保存到工作区 `refresh_results.json`。

## 2026-05-31

- 增加 Dockerfile、docker-compose.yml 和 Docker 部署说明，开源部署可以直接构建容器。
- 增加旧 systemd 部署迁移到 Docker 的脚本，保留原 data 和环境变量，健康检查失败时回滚旧服务。
- Docker Compose 增加显式 DNS；容器健康检查改为 `/network-health`，更早发现凭证刷新所需域名解析失败。
- 顶部自定义外链入口改为运行时配置：默认隐藏，通过环境变量填写 URL 后显示。
- 自检页增加“同步升级”入口，配合宿主机 upgrade agent 可点击请求 `git pull + docker compose` 重建重启。
- 刷新页上方配置区改为可展开/收起的小段，压缩代理、CPA、取码邮箱和长效手机池占用空间。
- 刷新页增加“清理确定失败”动作，可把封禁/不存在/地区不支持的账号从 CPA、工作区邮箱池和刷新队列一起移除。
- 新增长效手机接码池，支持手机号 + API URL、本地绑定账号、手动轮询验证码并记录状态。
- 开源版临时邮箱 Worker 默认值改成空配置和示例占位，避免把个人部署域名写进公开仓库。
- README 改为中文主体，删除中英文重复介绍。
- 去掉页面顶部非默认自定义展示外链，默认只保留 GitHub 入口。
- CPA 仓管巡检增加深度诊断：RT 失效、会话失效、封禁/停用、风控/地区受限、额度耗尽、非 OpenAI 凭证、探测失败等。
- 增加普通用户工作区隔离：服务端辅助数据按 `X-Workspace-Id` 写入 `data/workspaces/<workspace-id>/`。
- 修复中文文案乱码残留，并加入本地存储旧乱码值的前端修复。

## 2026-05-30

- 优化刷新工作台布局，右侧日志改成更紧凑的终端风格。
- 登录失败原因改成更清楚的中文分类，避免直接展示大段英文错误。
- sub2api 导出修正 `expires_at` 类型，避免导入时报 `int64` 解析错误。
- 成功账号、失败账号、需要接码账号在刷新池里分组展示。

## 2026-05-28

- 修复前端脚本语法问题，恢复邮箱刷新。
- 增加当前筛选结果的本地批量删除。
- 刷新失败时展示更具体的请求和错误原因。
- 压缩邮箱列表和邮件列表头部，让标题和计数更整齐。
- 隐藏笨重滚动条，同时保留列表滚动能力。
- 恢复 Microsoft IMAP HTML 邮件详情渲染。
- 增加浏览器本地备份和恢复。
- 导入 Outlook / 临时邮箱时增加预检摘要。
- 增加管理员登录页和 cookie 管理员会话。
- 设置 `MAIL_PICKUP_ADMIN_TOKEN` 后，自检页改为私有入口。
