from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "static"
DOCS_DIR = ROOT / "docs"
DIST_DIR = ROOT / "dist-pages"
REPO_URL = "https://github.com/margetrp-hub/gpt-account-manager"


def load_version() -> str:
    pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    return str(pkg.get("version") or "2.4.1").strip()


SCREENSHOT_LABELS = {
    "account-workbench-masked.png": "收件箱工作台",
    "cf-fleet-masked.png": "邮箱池配置（Workers / DNS / 临时邮箱）",
    "mailbox-manager-masked.png": "邮箱管理与并发测活",
    "cpa-warehouse-masked.png": "CPA 仓管与 401 修复复测",
    "refresh-workbench-masked.png": "凭证刷新与手机接码",
    "converter-workbench-masked.png": "Session 12 格式转换",
    "dashboard-overview-masked.png": "风险与资产仪表盘",
    "settings-center-masked.png": "统一设置与加密备份",
}
SCREENSHOT_ORDER = list(SCREENSHOT_LABELS.keys())


def build_index_html(version: str, screenshots: list[str]) -> str:
    portable_url = f"{REPO_URL}/releases/latest"
    deploy_doc_url = f"{REPO_URL}/blob/main/DEPLOY.md"
    changelog_url = f"{REPO_URL}/blob/main/CHANGELOG.md"
    cards = [
        ("收件箱 & 验证码提取", "支持 Outlook（Graph/IMAP）、CFMail、iCloud API/分享链接、外部接码 API、CloudMail 及 Gmail/QQ/163，自动提取验证码并标记封禁邮件。"),
        ("邮箱管理 & 并发测活", "支持 4 并发测活与诊断分桶筛选（存活可用 / 需本地处理 / 授权异常 / 待测活），内置常用邮箱导入预设。"),
        ("一键推池 & 导出", "支持将账号与刷新凭证推送至 CPA、Sub2API 或自定义 Webhook，并支持本地备份与导出。"),
        ("设置中心 & 加密备份", "支持深浅色主题、界面密度、iCloud / CFMail 一键建址与 AES-256-GCM 口令加密备份。"),
        ("订阅权益 & 折扣试用检测", "识别 FREE / PLUS / PRO / TEAM / GO 套餐权益（到期/续费/工作区/features）与 Plus 折扣、0 元试用资格。"),
        ("CPA 仓管 & 刷新后测活", "直连公网或本机 CPA 管理端点，扫描 401/失效凭证并支持刷新/上传后自动 200/401 测活。"),
        ("邮箱池配置 & 一键建址", "集中管理 Cloudflare Workers、环境变量、域名 DNS 与 iCloud / CFMail 临时邮箱建址。"),
        ("Session 转换 & 仪表盘", "完整工作台内置 12 种 Session 格式互转与风险仪表盘统计。"),
    ]
    cards_html = "\n".join(
        f'<article class="glass-card"><h3>{title}</h3><p>{desc}</p></article>'
        for title, desc in cards
    )
    ordered_shots = sorted(
        screenshots,
        key=lambda item: SCREENSHOT_ORDER.index(item) if item in SCREENSHOT_ORDER else len(SCREENSHOT_ORDER),
    )
    shots_html = "\n".join(
        f'<figure class="shot"><img src="./screenshots/{name}" alt="{SCREENSHOT_LABELS.get(name, name)}" loading="lazy"><figcaption>{SCREENSHOT_LABELS.get(name, name)}</figcaption></figure>'
        for name in ordered_shots
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GPT账号管理助手 v{version}</title>
  <link rel="icon" href="./favicon.svg" type="image/svg+xml" sizes="any">
  <link rel="stylesheet" href="./forge-theme.css?v={version}">
  <style>
    :root {{
      --glg-bg-a: #dff0ff;
      --glg-bg-b: #f4f8ff;
      --glg-bg-c: #eceaff;
      --glg-surface: rgba(255, 255, 255, 0.72);
      --glg-card: rgba(255, 255, 255, 0.78);
      --glg-border: rgba(255, 255, 255, 0.68);
      --glg-line: rgba(118, 152, 198, 0.24);
      --glg-text: #14223b;
      --glg-muted: #556887;
      --glg-accent: #2563eb;
      --glg-accent-2: #0ea5e9;
      --glg-soft: rgba(37, 99, 235, 0.10);
      --glg-shadow: 0 24px 60px rgba(37, 74, 130, 0.12), inset 0 1px 0 rgba(255, 255, 255, 0.85);
    }}
    :root[data-theme="dark"] {{
      --glg-bg-a: #071122;
      --glg-bg-b: #0b1830;
      --glg-bg-c: #151435;
      --glg-surface: rgba(17, 29, 52, 0.72);
      --glg-card: rgba(23, 38, 66, 0.76);
      --glg-border: rgba(148, 187, 255, 0.18);
      --glg-line: rgba(148, 187, 255, 0.16);
      --glg-text: #e6eefc;
      --glg-muted: #9eb3d6;
      --glg-accent: #60a5fa;
      --glg-accent-2: #38bdf8;
      --glg-soft: rgba(96, 165, 250, 0.16);
      --glg-shadow: 0 24px 60px rgba(2, 6, 23, 0.55), inset 0 1px 0 rgba(255, 255, 255, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      font-family: "Inter", "PingFang SC", "Noto Sans SC", system-ui, sans-serif;
      color: var(--glg-text);
      background:
        radial-gradient(960px 540px at 8% -4%, rgba(56, 189, 248, 0.22), transparent 62%),
        radial-gradient(880px 520px at 94% 6%, rgba(99, 102, 241, 0.18), transparent 60%),
        linear-gradient(145deg, var(--glg-bg-a) 0%, var(--glg-bg-b) 52%, var(--glg-bg-c) 100%);
      line-height: 1.6;
    }}
    .wrap {{
      width: min(1140px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 28px 0 56px;
    }}
    .glass-panel {{
      background: var(--glg-surface);
      border: 1px solid var(--glg-border);
      border-radius: 24px;
      padding: 28px;
      margin-bottom: 20px;
      box-shadow: var(--glg-shadow);
      backdrop-filter: blur(22px) saturate(165%);
      -webkit-backdrop-filter: blur(22px) saturate(165%);
    }}
    .hero-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }}
    .badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 14px;
      border-radius: 9999px;
      background: var(--glg-soft);
      border: 1px solid var(--glg-line);
      color: var(--glg-accent);
      font-size: 13px;
      font-weight: 600;
    }}
    .theme-btn {{
      appearance: none;
      border: 1px solid var(--glg-line);
      background: var(--glg-card);
      color: var(--glg-text);
      border-radius: 9999px;
      padding: 7px 14px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }}
    h1 {{ margin: 14px 0 10px; font-size: clamp(28px, 4.2vw, 40px); line-height: 1.18; letter-spacing: -0.02em; }}
    h2 {{ margin: 0 0 12px; font-size: 20px; }}
    p {{ margin: 0 0 12px; color: var(--glg-muted); }}
    .cta-row {{ display: flex; flex-wrap: wrap; gap: 12px; margin-top: 20px; }}
    .btn {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 11px 18px;
      border-radius: 9999px;
      text-decoration: none;
      font-weight: 600;
      font-size: 14px;
      border: 1px solid var(--glg-line);
      color: var(--glg-text);
      background: var(--glg-card);
      transition: transform .18s ease, box-shadow .18s ease;
    }}
    .btn:hover {{ transform: translateY(-1px); }}
    .btn.primary {{
      background: linear-gradient(135deg, var(--glg-accent), var(--glg-accent-2));
      border-color: transparent;
      color: #fff;
      box-shadow: 0 10px 24px rgba(37, 99, 235, 0.25);
    }}
    .engine-grid, .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 14px;
    }}
    .glass-card {{
      background: var(--glg-card);
      border: 1px solid var(--glg-line);
      border-radius: 18px;
      padding: 18px;
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.5);
    }}
    .glass-card h3 {{ margin: 0 0 8px; font-size: 16px; }}
    .glass-card p {{ margin: 0; font-size: 14px; }}
    pre {{
      margin: 12px 0 0;
      padding: 14px 16px;
      border-radius: 16px;
      background: #0f172a;
      color: #e2e8f0;
      overflow-x: auto;
      font-size: 13px;
    }}
    .shots {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 14px;
    }}
    .shot {{
      margin: 0;
      background: var(--glg-card);
      border: 1px solid var(--glg-line);
      border-radius: 18px;
      overflow: hidden;
    }}
    .shot img {{ width: 100%; display: block; }}
    .shot figcaption {{ padding: 10px 14px; font-size: 12px; color: var(--glg-muted); }}
  </style>
</head>
<body>
  <main class="wrap">
    <section class="glass-panel">
      <div class="hero-head">
        <span class="badge">v{version} · 本地部署 / 服务器部署</span>
        <button class="theme-btn" id="toggleTheme" type="button">切换深色 / 浅色</button>
      </div>
      <h1>GPT 账号管理助手</h1>
      <p>面向个人使用的 GPT 账号与邮箱工作台，支持 <strong>本地部署</strong>（Windows 免安装便携版 / 源码）与 <strong>服务器部署</strong>（Docker Compose）。</p>
      <div class="cta-row">
        <a class="btn primary" href="{portable_url}" target="_blank" rel="noreferrer">下载 Windows 便携版</a>
        <a class="btn" href="{REPO_URL}" target="_blank" rel="noreferrer">GitHub 源码</a>
        <a class="btn" href="{deploy_doc_url}" target="_blank" rel="noreferrer">部署文档</a>
        <a class="btn" href="{changelog_url}" target="_blank" rel="noreferrer">更新记录</a>
      </div>
    </section>

    <section class="glass-panel">
      <h2>两种部署形式：本地部署 / 服务器部署（云端自建）</h2>
      <div class="engine-grid">
        <article class="glass-card">
          <h3>本地部署</h3>
          <p>下载 <code>gpt-account-manager-win-x64.zip</code> 解压即用，免装 Python；支持直连本机 <code>127.0.0.1</code> 代理、Outlook Graph/IMAP、Gmail/QQ/163 IMAP、OpenAI OAuth 刷新与本机 CPA。</p>
        </article>
        <article class="glass-card">
          <h3>服务器部署（云端自建）</h3>
          <p>通过 <code>docker compose up -d --build</code> 部署到个人服务器，数据持久化在 <code>./data</code> 与 <code>./.cache</code>，支持多端浏览器访问、工作区隔离与服务器出口代理。</p>
        </article>
      </div>
      <pre># 本地源码运行
git clone {REPO_URL}.git
cd gpt-account-manager
start.bat   # Windows
./start.sh  # macOS / Linux

# 服务器（云端自建）Docker Compose 部署
docker compose up -d --build</pre>
    </section>

    <section class="glass-panel">
      <h2>三层结构 &amp; 核心能力</h2>
      <div class="grid">
        {cards_html}
      </div>
    </section>

    <section class="glass-panel">
      <h2>界面预览</h2>
      <div class="shots">
        {shots_html}
      </div>
    </section>

    <section class="glass-panel">
      <h2>交流群与反馈</h2>
      <p>欢迎加入交流群：QQ 群 <code>260789529</code>，交流部署经验、邮箱接码通道与问题反馈。</p>
      <img src="./images/qq-group-qrcode.jpg" alt="AI 分享群 QQ 群二维码" loading="lazy" style="max-width:220px;border-radius:14px;display:block;margin-top:12px;">
    </section>
  </main>
  <script>
    (function () {{
      var root = document.documentElement;
      var saved = localStorage.getItem("gam.theme");
      if (saved === "dark") root.dataset.theme = "dark";
      var btn = document.getElementById("toggleTheme");
      if (btn) {{
        btn.addEventListener("click", function () {{
          var next = root.dataset.theme === "dark" ? "light" : "dark";
          root.dataset.theme = next;
          localStorage.setItem("gam.theme", next);
        }});
      }}
    }})();
  </script>
</body>
</html>
"""


def main() -> None:
    version = load_version()
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    for filename in ("favicon.svg", "forge-theme.css"):
        src = STATIC_DIR / filename
        if src.exists():
            shutil.copy2(src, DIST_DIR / filename)

    screenshots_src = DOCS_DIR / "screenshots"
    screenshots_dst = DIST_DIR / "screenshots"
    copied_shots: list[str] = []
    if screenshots_src.exists():
        screenshots_dst.mkdir(parents=True, exist_ok=True)
        for png in sorted(screenshots_src.glob("*.png")):
            shutil.copy2(png, screenshots_dst / png.name)
            copied_shots.append(png.name)

    qr_src = DOCS_DIR / "images" / "qq-group-qrcode.jpg"
    if qr_src.exists():
        images_dst = DIST_DIR / "images"
        images_dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(qr_src, images_dst / qr_src.name)

    index_html = build_index_html(version, copied_shots)
    if "{{APP_VERSION}}" in index_html:
        raise RuntimeError("Unreplaced template placeholder in index.html")
    (DIST_DIR / "index.html").write_text(index_html, encoding="utf-8")

    print(f"Built GitHub Pages bundle v{version} at {DIST_DIR}")


if __name__ == "__main__":
    main()
