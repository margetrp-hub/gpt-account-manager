(() => {
  const STORAGE_KEY = "gptAccountManager.lang";
  const DEFAULT_LANG = "zh";
  const TARGET_LANG = "en";
  const SKIP_SELECTOR = "script,style,noscript,textarea,[data-i18n-skip]";
  const ATTRS = ["placeholder", "aria-label", "title", "value"];
  const originals = new WeakMap();
  const lastApplied = new WeakMap();
  let memoryLang = DEFAULT_LANG;
  let storageWriteFailed = false;

  const en = {
    "GPT账号管理助手": "GPT Account Manager",
    "GPT账号管理助手 管理员提取器": "GPT Account Manager Admin Extractor",
    "账号仓管 / 邮件验证码 / 凭证刷新": "Account warehouse / email codes / credential refresh",
    "邮箱资产 / 取码凭证 / 批量整理": "Mailbox assets / code credentials / batch cleanup",
    "凭证刷新 / 邮件验证码 / CPA 同步": "Credential refresh / email codes / CPA sync",
    "本地解析 · CPA / sub2api / Cockpit / AxonHub / Codex-Manager": "Local parsing · CPA / sub2api / Cockpit / AxonHub / Codex-Manager",
    "本地解析 · 12 种格式（CPA / sub2api / Codex / OpenCode / New API / TXT / CSV / .env 等）": "Local parsing · 12 formats (CPA / sub2api / Codex / OpenCode / New API / TXT / CSV / .env)",
    "错误账号扫描 · 选中删除 · 本地保存": "Bad account scan · selected delete · local storage",
    "版本 · 配置 · 数据计数 · 服务状态": "Version · config · data counts · service status",
    "本机记住令牌，后续进入管理员页和自检页不用再拼 URL": "Remember the token on this browser; no URL token needed next time",
    "账号管理": "Accounts",
    "订阅管理": "Subscriptions",
    "插件中心": "Plugin Center",
    "API 文档": "API Docs",
    "CDK 取码": "CDK Code",
    "主线": "Core",
    "插件": "Plugins",
    "收件箱工作台": "Inbox Workspace",
    "订阅管理台": "Subscriptions Workspace",
    "仪表盘": "Dashboard",
    "风险仪表盘": "Risk Dashboard",
    "封禁邮件 / 邮箱资产 / 凭证刷新 / 缓存概览": "Banned mail / mailbox assets / credential refresh / cache overview",
    "工作区风险仪表盘": "Workspace Risk Dashboard",
    "读取当前工作区缓存数据。": "Reading cached data for the current workspace.",
    "统计周期": "Stats Range",
    "近 7 天": "Last 7 Days",
    "近 30 天": "Last 30 Days",
    "近 90 天": "Last 90 Days",
    "刷新": "Refresh",
    "关键指标": "Key Metrics",
    "风险摘要": "Risk Summary",
    "当前风险": "Current Risk",
    "等待数据": "Waiting",
    "正在读取缓存统计。": "Reading cached statistics.",
    "今日缓存邮件": "Cached Mail Today",
    "当天已写入缓存的邮件数量": "Mail cached today",
    "近 7 天缓存邮件": "Cached Mail in 7 Days",
    "用于判断取信是否持续有数据": "Helps verify mail fetching is still producing data",
    "最新缓存时间": "Latest Cache Time",
    "按邮件接收/缓存时间统计": "Based on received or cached time",
    "今日封禁邮件": "Banned Mail Today",
    "当天收到的停用/封禁通知": "Deactivation or ban notices received today",
    "近 7 天封禁": "Banned Mail in 7 Days",
    "最近一周累计封禁邮件": "Total banned mail in the last week",
    "周期封禁总数": "Banned Mail in Range",
    "涉及邮箱": "Affected Mailboxes",
    "去重后的收件邮箱数": "Unique recipient mailboxes",
    "封禁邮件趋势": "Banned Mail Trend",
    "按本机时区汇总每日收到的 Access Deactivated / 封禁 / 停用邮件。": "Daily Access Deactivated / banned / disabled mail, grouped by local timezone.",
    "每日封禁邮件趋势": "Daily banned mail trend",
    "收件域名排行": "Recipient Domain Ranking",
    "用于判断某个邮箱域是否集中出现封禁通知。": "Helps spot whether one mailbox domain is receiving concentrated ban notices.",
    "暂无封禁域名统计": "No banned domain stats",
    "缓存邮件趋势": "Cached Mail Trend",
    "按本机时区汇总当前工作区已缓存邮件，用来确认取信是否持续进入系统。": "Cached mail in the current workspace, grouped by local timezone, to verify mail is still entering the system.",
    "每日缓存邮件趋势": "Daily cached mail trend",
    "暂无缓存趋势数据": "No cached mail trend",
    "邮件分类分布": "Mail Type Distribution",
    "封禁、验证码、安全提醒等缓存邮件类型的占比。": "Distribution of cached mail such as banned notices, verification codes, and security alerts.",
    "暂无邮件分类统计": "No mail type stats",
    "资产概览": "Asset Overview",
    "当前工作区邮箱池、刷新结果和邮件缓存。": "Mailbox pools, refresh results, and cached mail in the current workspace.",
    "邮箱总数": "Total Mailboxes",
    "普通邮箱": "Generic Mail",
    "其他邮箱": "Other Mail",
    "异常邮箱": "Error Mailboxes",
    "缓存邮件": "Cached Mail",
    "暂无邮箱状态统计": "No mailbox status stats",
    "刷新结果": "Refresh Results",
    "已保存 auth_file 的结果和账号类型分布。": "Saved auth_file results and account plan distribution.",
    "保存结果": "Saved Results",
    "今日刷新": "Refreshed Today",
    "暂无账号类型统计": "No plan stats",
    "取信来源分布": "Mail Source Distribution",
    "Outlook、临时邮箱、普通邮箱等来源的缓存邮件数量。": "Cached mail counts by source such as Outlook, temp mail, and generic mail.",
    "Outlook、临时邮箱、其他邮箱等来源的缓存邮件数量。": "Cached mail counts by source such as Outlook, temp mail, and other mail.",
    "暂无取信来源统计": "No mail source stats",
    "邮箱错误类型": "Mailbox Error Types",
    "展示当前邮箱资产上最近记录的错误代码，便于先清理坏邮箱。": "Recent mailbox asset error codes, useful for cleaning bad mailboxes first.",
    "暂无邮箱错误统计": "No mailbox error stats",
    "最近封禁邮件": "Recent Banned Mail",
    "只展示当前工作区已缓存的封禁/停用邮件，不触发重新取信。": "Shows only cached banned/deactivated mail in this workspace; no new fetch is triggered.",
    "查看邮件": "View Mail",
    "日期": "Date",
    "收件邮箱": "Recipient",
    "主题": "Subject",
    "暂无封禁邮件": "No banned mail",
    "高频收件邮箱": "High-Frequency Recipients",
    "同一邮箱多次收到停用通知时会排在前面。": "Mailboxes with repeated deactivation notices appear first.",
    "暂无收件邮箱统计": "No recipient stats",
    "暂无趋势数据": "No trend data",
    "高风险": "High Risk",
    "需要关注": "Watch",
    "邮箱异常": "Mailbox Issues",
    "数据不足": "Not Enough Data",
    "正常": "Normal",
    "封禁": "Banned",
    "安全提醒": "Security",
    "邀请": "Invite",
    "普通邮件": "Normal Mail",
    "未知": "Unknown",
    "错误": "Error",
    "失败": "Failed",
    "未检查": "Unchecked",
    "今天已收到封禁/停用邮件，建议优先查看最近封禁邮件和涉及邮箱。": "Banned or deactivated mail arrived today. Review affected recipients first.",
    "近 7 天出现过封禁/停用邮件，建议观察是否集中在某个邮箱域。": "Banned mail appeared in the last 7 days. Check whether it clusters by domain.",
    "当前邮箱池存在异常取信记录，建议先处理错误邮箱再执行批量刷新。": "Some mailboxes have fetch errors. Clean those up before bulk refresh.",
    "当前工作区还没有缓存邮件，仪表盘只能显示资产和刷新结果。": "No cached mail yet in this workspace. The dashboard can only show assets and refresh results.",
    "当前周期内未发现封禁邮件，邮箱缓存仍在正常统计。": "No banned mail found in this range. Cached mail is still being tracked.",
    "无主题": "No subject",
    "正在读取当前工作区缓存数据。": "Reading cached data for the current workspace.",
    "仪表盘数据": "Dashboard data",
    "仪表盘数据读取失败": "Failed to load dashboard data",
    "邮箱管理": "Mailboxes",
    "凭证刷新": "Credential Refresh",
    "Session 转换": "Session Converter",
    "CPA 仓管": "CPA Warehouse",
    "客户页": "Client",
    "转换器": "Converter",
    "邮箱清单": "Mailbox List",
    "邮箱取件": "Mail Pickup",
    "异常扫描台": "Exception Scanner",
    "运行日志": "Run Logs",
    "邮件列表": "Message List",
    "邮件详情": "Message Detail",
    "全部服务": "All Services",
    "其他服务": "Other Services",
    "全部活跃度": "All Activity",
    "近 30 天有邮件": "Mail in Last 30 Days",
    "30 天未见邮件": "No Mail for 30 Days",
    "缓存无邮件": "No Cached Mail",
    "近 30 天活跃": "Active in 30 Days",
    "低活跃": "Low Activity",
    "搜索主题、正文、发件人或对应邮箱": "Search subject, body, sender, or mailbox",
    "连接平台": "Connect Provider",
    "同步号码": "Sync Numbers",
    "绑定账号": "Bind Account",
    "接收验证码": "Receive Code",
    "连接并同步": "Connect & Sync",
    "仅验证连接": "Verify Only",
    "高级设置": "Advanced Settings",
    "号码与绑定": "Numbers & Bindings",
    "手动添加号码": "Add Number Manually",
    "手动添加已有订单": "Add Existing Order",
    "添加自定义 API 号码": "Add Custom API Number",
    "立即取码": "Get Code Now",
    "邮箱管家": "Mailbox Keeper",
    "统一管理取码邮箱": "Manage code mailboxes in one place",
    "工作空间": "Workspace",
    "导入和删除会同步到当前工作空间。": "Imports and deletes sync to the current workspace.",
    "Mailbox Management": "Mailbox Management",
    "管理所有取码邮箱，按 Outlook 邮箱和临时邮箱分开整理。": "Manage all code mailboxes, separated by Outlook and temp mailboxes.",
    "总览": "Overview",
    "总数": "Total",
    "临时": "Temp",
    "临时邮箱": "Temp Mail",
    "Outlook 邮箱": "Outlook Mail",
    "全部来源": "All Sources",
    "全部分组": "All Groups",
    "全部状态": "All Status",
    "成功": "Success",
    "失败": "Failed",
    "等待": "Waiting",
    "刷新中": "Refreshing",
    "执行中": "Running",
    "队列": "Queue",
    "异常": "Exceptions",
    "需要接码": "Needs Code",
    "未发现验证码": "No Code Found",
    "可收件": "Reachable",
    "邮箱": "Email",
    "账号": "Account",
    "邮箱地址": "Email",
    "邮箱名": "Mailbox",
    "密码": "Password",
    "分组": "Group",
    "令牌": "Token",
    "权限类型": "Access Type",
    "状态": "Status",
    "错误": "Error",
    "操作": "Actions",
    "动作": "Action",
    "来源": "Source",
    "名称": "Name",
    "过期时间": "Expires",
    "选择": "Select",
    "选": "Select",
    "关闭": "Close",
    "取消": "Cancel",
    "同步": "Sync",
    "全选": "Select All",
    "取消全选": "Unselect All",
    "备份": "Backup",
    "恢复": "Restore",
    "清空": "Clear",
    "清空本地": "Clear Local",
    "必填": "Required",
    "可选": "Optional",
    "导入": "Import",
    "接码": "SMS",
    "验证码": "Code",
    "10 / 页": "10 / page",
    "20 / 页": "20 / page",
    "50 / 页": "50 / page",
    "100 / 页": "100 / page",
    "添加分组": "Add Group",
    "删除分组": "Delete Group",
    "导入邮箱": "Import Mailboxes",
    "导入并同步": "Import and Sync",
    "批量复制": "Copy Selected",
    "批量设置分组": "Set Group",
    "导出备份": "Export Backup",
    "导出邮箱 TXT": "Export Mailbox TXT",
    "导出 JSON 备份": "Export JSON Backup",
    "批量删除": "Batch Delete",
    "批量导入": "Batch Import",
    "批量提取": "Batch Extract",
    "复制结果": "Copy Results",
    "推送公益池": "Push Public Pool",
    "清空结果": "Clear Results",
    "提取结果": "Extraction Results",
    "公益池推送": "Public Pool Push",
    "导入类型": "Import Type",
    "自动识别": "Auto Detect",
    "临时邮箱 API URL": "Temp Mail API URL",
    "临时邮箱站点密钥": "Temp Mail Site Key",
    "选择 TXT / CSV / JSON 文件": "Choose TXT / CSV / JSON File",
    "邮箱数据": "Mailbox Data",
    "已导入邮箱": "Imported Mailboxes",
    "验证邮箱": "Verify Mailbox",
    "加入刷新队列": "Add to Queue",
    "移除所选": "Remove Selected",
    "邮箱登录账号": "Email Login Accounts",
    "队列账号自动打开 OAuth、收取邮箱验证码、提取新的 AT/RT。": "Queued accounts open OAuth, collect email codes, and extract new AT/RT.",
    "执行选中": "Run Selected",
    "重试失败": "Retry Failed",
    "清理失败": "Clean Failed",
    "下载 CPA JSON": "Download CPA JSON",
    "下载 sub2 JSON": "Download sub2 JSON",
    "清空队列": "Clear Queue",
    "代理设置": "Proxy Settings",
    "刷新必填；单账号执行": "Required for refresh; single-account execution",
    "代理必填": "Proxy Required",
    "VPS 部署时不要填自己电脑的 127.0.0.1；这里要填 VPS 能连到的代理地址。": "On a VPS, do not use your local 127.0.0.1; enter a proxy address reachable from the VPS.",
    "单账号执行": "Single Account",
    "CPA 同步": "CPA Sync",
    "成功后自动写回仓管": "Write back after success",
    "成功后同步 CPA": "Sync CPA after success",
    "取码邮箱补充": "Code Mailbox Supplement",
    "Outlook 四段或临时邮箱 JWT 同步": "Outlook 4-part or temp mailbox JWT sync",
    "先自动匹配账号管理页已有取码资料。": "Existing code mailbox credentials are matched first.",
    "只有匹配不到时，Outlook 在下方补四段；临时邮箱从 Worker 同步 JWT。": "Only unmatched Outlook accounts need the 4-part data below; temp mailboxes sync JWT from the Worker.",
    "导入 Outlook 取码": "Import Outlook Code Mailbox",
    "临时邮箱同步": "Temp Mail Sync",
    "同步队列 JWT": "Sync Queue JWT",
    "长效手机池": "Persistent Phone Pool",
    "批量池 / 1 对 1 绑定": "Batch pool / 1-to-1 binding",
    "手机号 + 接码 API": "Phone + SMS API",
    "{phone} / {email} 可用": "{phone} / {email} supported",
    "批量池": "Batch Pool",
    "1 对 1 绑定": "1-to-1 Binding",
    "加入/更新": "Add / Update",
    "手动填码": "Manual Code",
    "为选中账号取码": "Fetch Code for Selected",
    "验证码 / 操作": "Code / Actions",
    "当前刷新日志": "Current Refresh Log",
    "等待执行。": "Waiting.",
    "等待操作。": "Waiting for action.",
    "请先在账号管理页导入邮箱": "Import mailboxes from Accounts first.",
    "请先在订阅管理页导入邮箱": "Import mailboxes from Subscriptions first.",
    "先自动匹配订阅管理页已有取码资料。": "Existing code mailbox credentials from Subscriptions are matched first.",
    "扫描 CPA/CLIProxyAPI 异常账号，选中后直接删除。地址和密钥只保存在当前浏览器 localStorage，不写入服务器文件。": "Scan abnormal CPA/CLIProxyAPI accounts and delete selected rows directly. The address and management key stay only in this browser localStorage and are never written to the server.",
    "从左侧选择邮箱加入刷新队列。": "Select mailboxes on the left to add them to the refresh queue.",
    "邮箱数量": "Mailbox Count",
    "搜索邮箱": "Search mailboxes",
    "搜索邮箱、分组、权限类型": "Search email, group, or access type",
    "搜索主题、正文、验证码、链接、邮箱": "Search subject, body, code, link, or email",
    "发件人": "Sender",
    "新分组": "New Group",
    "收取邮件": "Fetch Mail",
    "加入选中队列": "Add Selected to Queue",
    "失败加入队列": "Add Failed to Queue",
    "导出 CPA JSON": "Export CPA JSON",
    "导出 sub2api JSON": "Export sub2api JSON",
    "CPA 地址": "CPA URL",
    "管理密钥": "Management Key",
    "扫描数量": "Scan Limit",
    "扫描 CPA 401": "Scan CPA 401",
    "加入选中邮箱": "Add Selected Mailboxes",
    "清空异常": "Clear Exceptions",
    "复制验证码": "Copy Code",
    "推送刷新池": "Push to Refresh Pool",
    "删除邮件": "Delete Message",
    "删除选中": "Delete Selected",
    "扫描错误账号": "Scan Bad Accounts",
    "加入凭证刷新": "Add to Credential Refresh",
    "刷新并推送": "Refresh and Push",
    "自动刷新并推送": "Auto Refresh and Push",
    "间隔分钟": "Interval Minutes",
    "刷新登录使用代理": "Use Proxy for Refresh Login",
    "代理 URL": "Proxy URL",
    "单账号兜底授权": "Single Account Fallback Auth",
    "当前重点先做扫描和清理；不能稳定登录的账号先放着不处理。": "Focus on scan and cleanup first; unstable login accounts can be left aside.",
    "OpenAI 登录密码": "OpenAI Login Password",
    "复制邮箱": "Copy Email",
    "收验证码": "Fetch Code",
    "打开登录": "Open Login",
    "单独导入错误账号": "Import Bad Accounts",
    "导入到列表": "Import to List",
    "导出 CPA JSON": "Export CPA JSON",
    "导出 sub2 JSON": "Export sub2 JSON",
    "部署自检": "Deployment Health",
    "读取中": "Loading",
    "正在检查当前服务版本和运行配置。": "Checking current service version and runtime configuration.",
    "重新检测": "Recheck",
    "核心状态": "Core Status",
    "功能配置": "Feature Config",
    "不显示密钥": "Secrets Hidden",
    "数据计数": "Data Counts",
    "服务端文件": "Server Files",
    "同步升级": "Sync Upgrade",
    "点击后会写入升级请求；宿主机 upgrade agent 会执行 git pull、重建 Docker 并重启服务。": "Click to create an upgrade request; the host upgrade agent will run git pull, rebuild Docker, and restart the service.",
    "刷新状态": "Refresh Status",
    "请求升级并重启": "Request Upgrade and Restart",
    "原始 JSON": "Raw JSON",
    "管理员登录": "Admin Login",
    "管理令牌": "Admin Token",
    "进入": "Enter",
    "令牌只保存在当前浏览器和本工具的登录 Cookie 中。": "The token is stored only in this browser and this tool's login cookie.",
    "本工具管理令牌": "Tool Admin Token",
    "临时邮箱 Worker 后台地址": "Temp Mail Worker Admin URL",
    "管理员口令": "Admin Password",
    "站点口令": "Site Password",
    "邮箱名，一行一个": "Mailbox names, one per line",
    "公益池 API": "Public Pool API",
    "公益池口令": "Public Pool Token",
    "手动加入公益池（邮箱----JWT，一行一个）": "Manually add to public pool (email----JWT, one per line)",
    "Session 数据从这里获取": "Get Session Data Here",
    "Session JSON": "Session JSON",
    "粘贴 ChatGPT Web session，或拖入一个或多个 JSON 文件。": "Paste a ChatGPT Web session, or drop one or more JSON files.",
    "这段 JSON 包含 accessToken 和 sessionToken，等同敏感登录凭证，不要发给别人。": "This JSON contains accessToken and sessionToken; treat it as sensitive login credentials.",
    "选择文件": "Choose Files",
    "填入示例结构": "Use Example",
    "Session JSON / 文本批量输入": "Session JSON / Batch Text Input",
    "支持 ChatGPT Web session、Codex / AxonHub / Codex-Manager / 9router / OpenCode / sub2api JSON，或 email----access_token----... 批量行，也可拖入文件。": "Paste ChatGPT Web session, Codex / AxonHub / Codex-Manager / 9router / OpenCode / sub2api JSON, or email----access_token----... lines, or drop files.",
    "转换结果": "Converted Result",
    "当前输出为 sub2api 导入 JSON。": "Current output is sub2api import JSON.",
    "当前输出为 CPA 导入 JSON。": "Current output is CPA import JSON.",
    "当前输出为 Cockpit Tools 导入 JSON。": "Current output is Cockpit Tools import JSON.",
    "当前输出为 9router OAuth 导入 JSON。": "Current output is 9router OAuth import JSON.",
    "当前输出为原生 Codex CLI (~/.codex/auth.json) JSON。": "Current output is native Codex CLI (~/.codex/auth.json) JSON.",
    "当前输出为 AxonHub Codex auth.json。": "Current output is AxonHub Codex auth.json.",
    "当前输出为 Codex-Manager 批量导入 JSON。": "Current output is Codex-Manager batch import JSON.",
    "当前输出为 OpenCode (~/.local/share/opencode/auth.json) OAuth JSON。": "Current output is OpenCode (~/.local/share/opencode/auth.json) OAuth JSON.",
    "当前输出为 New API / One API 渠道导入 JSON。": "Current output is New API / One API channel import JSON.",
    "当前输出为 email----access_token----refresh_token----account_id----plan_type 批量行文本。": "Current output is email----access_token----refresh_token----account_id----plan_type batch text.",
    "当前输出为 RFC 4180 CSV 表格文本，可直接导入 Excel / 飞书表格 / 归档对账。": "Current output is RFC 4180 CSV table text for spreadsheets and auditing.",
    "当前输出为 .env 环境变量配置文本。": "Current output is .env environment variables.",
    "复制输出": "Copy Output",
    "一键推池": "Push to Pool",
    "下载 JSON": "Download JSON",
    "下载 TXT": "Download TXT",
    "下载 CSV": "Download CSV",
    "下载 .env": "Download .env",
    "TXT 批量": "TXT Batch",
    "CSV 表格": "CSV Table",
    ".env 变量": ".env Vars",
    "转换后会显示 JSON。": "Converted JSON will appear here.",
    "商城": "Store",
    "中转站": "Relay",
    "公益站": "Public Pool"
  };

  const titleMap = {
    "GPT账号管理助手": "GPT Account Manager",
    "GPT账号管理助手 - 仪表盘": "GPT Account Manager - Dashboard",
    "GPT账号管理助手 - 订阅管理": "GPT Account Manager - Subscriptions",
    "GPT账号管理助手 - 插件中心": "GPT Account Manager - Plugin Center",
    "GPT账号管理助手 - 邮箱管理": "GPT Account Manager - Mailboxes",
    "GPT账号管理助手 - 凭证刷新": "GPT Account Manager - Credential Refresh",
    "GPT账号管理助手 - 部署自检": "GPT Account Manager - Deployment Health",
    "GPT账号管理助手 - 管理员登录": "GPT Account Manager - Admin Login",
    "GPT账号管理助手 - 管理员提取器": "GPT Account Manager - Admin Extractor",
    "GPT账号管理助手 - Session 转换": "GPT Account Manager - Session Converter",
    "GPT账号管理助手 - Session 转换 (12 种格式)": "GPT Account Manager - Session Converter (12 Formats)",
    "GPT账号管理助手 - CF 舰队": "GPT Account Manager - CF Fleet",
    "CF 舰队": "CF Fleet",
    "刷新后测活": "Probe Refreshed",
    "刷新成功后自动测活": "Auto-probe after refresh",
    "同时检测权益详情与 Plus 折扣 / 0 元试用资格。": "Also check entitlements and Plus discount / free trial eligibility.",
    "权益详情": "Entitlements",
    "Plus 折扣 / 0元试用": "Plus Promo / Trial",
    "0元试用 / 折扣": "Trial / Promo",
    "GPT账号管理助手 - CPA 仓管": "GPT Account Manager - CPA Warehouse",
    "GPT账号管理助手 - CPA 错误账号仓管": "GPT Account Manager - CPA Warehouse"
  };

  const attrMap = {
    ...en,
    "http://user:pass@host:port 或 socks5://user:pass@host:port": "http://user:pass@host:port or socks5://user:pass@host:port",
    "CPA 地址，例如 http://127.0.0.1:8317": "CPA URL, e.g. http://127.0.0.1:8317",
    "Outlook 取码四段：邮箱----密码----client_id----refresh_token，可一次粘贴多行": "Outlook 4-part code mailbox: email----password----client_id----refresh_token; multiple lines supported",
    "Temp API，例如 https://your-temp-worker.example": "Temp API, e.g. https://your-temp-worker.example",
    "站点密钥，可选": "Site key, optional",
    "手机号，例如 +12025550123": "Phone number, e.g. +12025550123",
    "接码 API URL，例如 https://api.example.com/sms?phone={phone}": "SMS API URL, e.g. https://api.example.com/sms?phone={phone}",
    "批量导入：手机号----接码 API----绑定邮箱(可选)，不填邮箱进入批量池": "Batch import: phone----SMS API----bound email(optional); omit email for batch pool",
    "每行一个邮箱，直接粘贴从邮箱助手或临时邮箱池导出的内容": "One mailbox per line; paste content exported from the mailbox helper or temp pool",
    "没有可留空": "Leave empty if not needed",
    "只保存在本地浏览器": "Stored only in this browser",
    "默认读取本地导入邮箱的第二段密码": "Defaults to the second field from local mailbox import",
    "粘贴 https://chatgpt.com/api/auth/session 返回的 JSON": "Paste JSON returned by https://chatgpt.com/api/auth/session",
    "留空则生成 JSON，不直接推送": "Leave empty to generate JSON without pushing",
    "可选 Bearer token": "Optional Bearer token",
    "公益池 JSON 会出现在这里": "Public pool JSON appears here",
    "邮箱----JWT": "email----JWT",
    "上一页": "Previous Page",
    "下一页": "Next Page",
    "选择全部行": "Select all rows",
    "GitHub 开源项目": "GitHub repository",
    "顶部导航": "Top navigation",
    "功能导航": "Feature navigation",
    "GPT账号管理助手": "GPT Account Manager",
    "客户端首页": "Client home",
    "管理员页": "Admin page"
  };

  function getLanguage() {
    if (storageWriteFailed) {
      return memoryLang === TARGET_LANG ? TARGET_LANG : DEFAULT_LANG;
    }
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (stored === TARGET_LANG || stored === DEFAULT_LANG) {
        memoryLang = stored;
      }
    } catch {
      // Keep language switching usable even if browser storage is full or blocked.
    }
    return memoryLang === TARGET_LANG ? TARGET_LANG : DEFAULT_LANG;
  }

  function setLanguage(lang) {
    memoryLang = lang === TARGET_LANG ? TARGET_LANG : DEFAULT_LANG;
    try {
      localStorage.setItem(STORAGE_KEY, memoryLang);
      storageWriteFailed = false;
    } catch {
      storageWriteFailed = true;
      // In-memory fallback is enough for the current page session.
    }
    applyI18n(document);
  }

  function translate(value, lang, dictionary = en) {
    if (lang !== TARGET_LANG) return value;
    return dictionary[value] || value;
  }

  function preserveWhitespace(original, replacement) {
    const prefix = original.match(/^\s*/)?.[0] || "";
    const suffix = original.match(/\s*$/)?.[0] || "";
    return `${prefix}${replacement}${suffix}`;
  }

  function shouldSkipElement(element) {
    return Boolean(element && element.nodeType === Node.ELEMENT_NODE && element.closest(SKIP_SELECTOR));
  }

  function translateTextNode(node, lang) {
    const parent = node.parentElement;
    if (shouldSkipElement(parent)) return;
    if (lastApplied.has(node) && node.nodeValue !== lastApplied.get(node)) {
      originals.set(node, node.nodeValue);
    } else if (!originals.has(node)) {
      originals.set(node, node.nodeValue);
    }
    const original = originals.get(node) || "";
    const trimmed = original.trim();
    if (!trimmed) return;
    const translated = translate(trimmed, lang);
    const next = preserveWhitespace(original, translated);
    if (node.nodeValue !== next) node.nodeValue = next;
    lastApplied.set(node, next);
  }

  function originalAttrKey(attr) {
    return `i18nOriginal${attr.replace(/[^a-z0-9]/gi, "_")}`;
  }

  function translateAttributes(element, lang) {
    if (!element || element.nodeType !== Node.ELEMENT_NODE || element.closest("script,style,noscript,[data-i18n-skip]")) return;
    ATTRS.forEach((attr) => {
      if (!element.hasAttribute(attr)) return;
      if (attr === "value" && !["BUTTON", "INPUT"].includes(element.tagName)) return;
      if (element.tagName === "INPUT" && !["button", "submit", "reset"].includes(String(element.type || "").toLowerCase()) && attr === "value") return;
      const key = originalAttrKey(attr);
      if (!element.dataset[key]) element.dataset[key] = element.getAttribute(attr) || "";
      const original = element.dataset[key] || "";
      const translated = translate(original, lang, attrMap);
      if (element.getAttribute(attr) !== translated) element.setAttribute(attr, translated);
    });
  }

  function translateTree(root, lang) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        return shouldSkipElement(node.parentElement) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
      }
    });
    let node = walker.nextNode();
    while (node) {
      translateTextNode(node, lang);
      node = walker.nextNode();
    }
    const elements = root.nodeType === Node.ELEMENT_NODE ? [root, ...root.querySelectorAll("*")] : [...document.querySelectorAll("*")];
    elements.forEach((element) => translateAttributes(element, lang));
  }

  function ensureStyle() {
    if (document.querySelector("#i18n-switch-style")) return;
    const style = document.createElement("style");
    style.id = "i18n-switch-style";
    style.textContent = `
      .language-switch {
        min-height: 28px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 5px;
        border: 1px solid rgba(142, 165, 199, 0.32);
        border-radius: 8px;
        background: rgba(255,255,255,0.78);
        color: #28506e;
        font-size: 11px;
        font-weight: 850;
        line-height: 1;
        padding: 4px 8px;
        cursor: pointer;
      }
      .language-switch:hover {
        color: #0b62d8;
        border-color: rgba(47,117,255,0.42);
        background: rgba(255,255,255,0.96);
      }
      .language-switch i {
        font-style: normal;
        color: #7a8ba6;
      }
      .language-switch span {
        opacity: 0.62;
      }
      .language-switch span.is-active {
        color: #0b62d8;
        opacity: 1;
      }
      .login-language-switch {
        position: fixed;
        top: 18px;
        right: 18px;
        z-index: 30;
      }
    `;
    document.head.appendChild(style);
  }

  function ensureSwitcher() {
    ensureStyle();
    let button = document.querySelector(".language-switch");
    if (!button) {
      button = document.createElement("button");
      button.type = "button";
      button.className = "language-switch";
      button.dataset.i18nSkip = "true";
      const nav = document.querySelector(".topnav");
      if (nav) {
        nav.appendChild(button);
      } else {
        button.classList.add("login-language-switch");
        document.body.appendChild(button);
      }
    }
    if (!button.dataset.i18nBound) {
      button.addEventListener("click", () => {
        setLanguage(getLanguage() === TARGET_LANG ? DEFAULT_LANG : TARGET_LANG);
      });
      button.dataset.i18nBound = "true";
    }
    const lang = getLanguage();
    const isEnglish = lang === TARGET_LANG;
    button.innerHTML = `<span class="${isEnglish ? "" : "is-active"}">中文</span><i>/</i><span class="${isEnglish ? "is-active" : ""}">EN</span>`;
    button.setAttribute("aria-label", "切换界面语言 / Switch language");
    button.title = "切换界面语言 / Switch language";
  }

  let applying = false;
  let scheduled = false;

  function applyI18n(root = document) {
    if (applying || !document.body) return;
    applying = true;
    const lang = getLanguage();
    document.documentElement.lang = lang === TARGET_LANG ? "en" : "zh-CN";
    document.body.dataset.lang = lang;
    if (!document.documentElement.dataset.i18nOriginalTitle) {
      document.documentElement.dataset.i18nOriginalTitle = document.title;
    }
    const originalTitle = document.documentElement.dataset.i18nOriginalTitle || document.title;
    document.title = translate(originalTitle, lang, titleMap);
    ensureSwitcher();
    translateTree(root === document ? document.body : root, lang);
    ensureSwitcher();
    applying = false;
  }

  function scheduleApply() {
    if (scheduled || applying) return;
    scheduled = true;
    window.setTimeout(() => {
      scheduled = false;
      applyI18n(document);
    }, 60);
  }

  function boot() {
    applyI18n(document);
    const observer = new MutationObserver(scheduleApply);
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    window.GptAccountManagerI18n = {
      getLanguage,
      setLanguage,
      apply: () => applyI18n(document),
    };
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot, { once: true });
  } else {
    boot();
  }
})();
