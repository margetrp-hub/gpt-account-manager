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
    return str(pkg.get("version") or "2.4.0").strip()


def build_converter_html(version: str) -> str:
    raw = (STATIC_DIR / "converter.html").read_text(encoding="utf-8")
    html_text = raw.replace("{{APP_VERSION}}", version)
    html_text = html_text.replace('href="/favicon.svg"', 'href="./favicon.svg"')
    html_text = html_text.replace('href="/vendor/ai-design-system/', 'href="./vendor/ai-design-system/')
    html_text = html_text.replace(f'href="/forge-theme.css?v={version}"', f'href="./forge-theme.css?v={version}"')
    html_text = html_text.replace(f'src="/i18n.js?v={version}"', f'src="./i18n.js?v={version}"')
    html_text = re.sub(
        r'\s*<script src="/shared/(?:local-store|user-settings|engine-runtime|ux-enhancements|app-shell)\.js\?v=[^"]*" defer></script>\s*',
        "\n",
        html_text,
    )
    html_text = html_text.replace('<a class="brand" href="/"', '<a class="brand" href="./index.html"')
    offline_banner = (
        '<nav class="module-tabs" aria-label="Pages 离线模式">\n'
        '        <a class="module-tab active" href="./converter.html" aria-current="page">'
        '<span>⇄</span><strong>Session 转换（纯浏览器离线运行）</strong></a>\n'
        '        <a class="module-tab" href="./index.html">'
        '<span>⌂</span><strong>返回个人版主页 / 本机完整版下载</strong></a>\n'
        '      </nav>'
    )
    html_text = html_text.replace(
        '<nav class="module-tabs" aria-label="功能导航" data-app-nav></nav>',
        offline_banner,
    )
    return html_text


def build_index_html(version: str, screenshots: list[str]) -> str:
    deploy_cf_url = f"https://deploy.workers.cloudflare.com/?url={REPO_URL}"
    portable_url = f"{REPO_URL}/releases/latest"
    cards = [
        ("收件箱 & 极速查码", "顶部极速查码卡一键复制验证码/打开验证链接，支持 Outlook（Graph/IMAP）、CFMail、iCloud API/分享链接、外部接码 API、CloudMail 及 Gmail/QQ/163。"),
        ("一键测活 & 邮箱管理", "4 并发一键测活与 4 格诊断分桶（存活可用/需切本机/授权异常/待测活），内置 8 枚常用邮箱预设芯片。"),
        ("一键推池 & 导出", "支持从邮箱管理或凭证刷新一键推池至个人 CPA、Sub2API、reg-factory 邮箱池或自定义 Webhook，并可零配置一键复制。"),
        ("设置中心 & 加密备份", "基于 AI-Design-System 1.1.0 统一设计系统，集中配置外观密度字号、iCloud/CFMail 一键建址与 AES-256-GCM 口令加密备份。"),
        ("订阅权益 & 折扣试用检测", "支持检测 FREE / PLUS / PRO / TEAM / GO 权益详情（到期/续费/工作区/features）与 Plus 折扣、0 元试用资格。"),
        ("CPA 仓管 & 刷新后测活", "直连公网或本机 CPA 管理端点，扫描 401/失效凭证并支持刷新/上传后自动 200/401 测活。"),
        ("CF 多账号舰队总控台", "本地加密保存多个 Cloudflare Scoped API Token，集中管理 Workers、环境变量与域名 DNS 解析。"),
        ("Session 转换器 & 仪表盘", "纯前端离线互转 12 种格式：sub2api、CPA、Cockpit、9router、Codex auth.json、AxonHub、Codex-Manager、OpenCode、New API、TXT 批量、CSV、.env，并聚合风险仪表盘。"),
    ]
    cards_html = "\n".join(
        f'<article class="glass-card"><h3>{title}</h3><p>{desc}</p></article>'
        for title, desc in cards
    )
    shots_html = "\n".join(
        f'<figure class="shot"><img src="./screenshots/{name}" alt="{name}" loading="lazy"><figcaption>{name}</figcaption></figure>'
        for name in screenshots
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GPT账号管理助手 v{version} · 双引擎个人轻量版</title>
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
        <span class="badge">Glacier Liquid Glass 2.2 · v{version} · Cloudflare 云端 + 本机双引擎</span>
        <button class="theme-btn" id="toggleTheme" type="button">切换深色 / 浅色</button>
      </div>
      <h1>GPT 账号管理助手</h1>
      <p>零服务端存库的双引擎个人工作台：群友可通过 <strong>Cloudflare Workers</strong> 免费在线使用浏览器本地收信、查码与管理（数据保存在 IndexedDB + localStorage）；需要 IMAP、协议 OAuth 刷新或连接本机 <code>127.0.0.1:8317</code> CPA 时，可随时解压运行 Windows 免安装便携版并无感切换。</p>
      <div class="cta-row">
        <a class="btn primary" href="{deploy_cf_url}" target="_blank" rel="noreferrer">Deploy to Cloudflare（一键免费部署）</a>
        <a class="btn" href="{portable_url}" target="_blank" rel="noreferrer">下载 Windows 免安装便携版（Releases）</a>
        <a class="btn" href="./converter.html">在线使用 Session 转换器（纯浏览器离线）</a>
        <a class="btn" href="{REPO_URL}" target="_blank" rel="noreferrer">GitHub 源码</a>
      </div>
    </section>

    <section class="glass-panel">
      <h2>L1 云端免费引擎 + L2 本机便携引擎</h2>
      <div class="engine-grid">
        <article class="glass-card">
          <h3>L1 · Cloudflare Workers 云端引擎</h3>
          <p>一键部署至个人 Cloudflare Workers，零数据库与零 VPS 费用；支持 Outlook Graph、CFMail、iCloud 外部 API、通用外部接码 API、CloudMail、公网 CPA 与长效手机接码，且可按需配置顶部群聊/教程/引流位与公告条。</p>
        </article>
        <article class="glass-card">
          <h3>L2 · Windows 免安装便携版</h3>
          <p>下载 <code>gpt-account-manager-win-x64.zip</code> 解压双击即开浏览器，免装 Python；支持端口自动顺延、Gmail / QQ / 163 / Outlook IMAP、OpenAI OAuth 刷新与本地 CPA，云端页也可通过右上角「运行引擎」直接连回本机。</p>
        </article>
      </div>
      <pre># Windows / macOS / Linux 源码一键运行
git clone {REPO_URL}.git
cd gpt-account-manager
start.bat   # Windows
./start.sh  # macOS / Linux

# 或者使用 Docker（零必填环境变量）
docker compose up -d</pre>
    </section>

    <section class="glass-panel">
      <h2>8 大个人核心能力</h2>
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

    for filename in ("favicon.svg", "forge-theme.css", "i18n.js"):
        src = STATIC_DIR / filename
        if src.exists():
            shutil.copy2(src, DIST_DIR / filename)

    vendor_src = STATIC_DIR / "vendor" / "ai-design-system"
    vendor_dst = DIST_DIR / "vendor" / "ai-design-system"
    if vendor_src.exists():
        shutil.copytree(vendor_src, vendor_dst, dirs_exist_ok=True)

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

    converter_html = build_converter_html(version)
    index_html = build_index_html(version, copied_shots)
    for name, content in (("converter.html", converter_html), ("index.html", index_html)):
        if "{{APP_VERSION}}" in content:
            raise RuntimeError(f"Unreplaced template placeholder in {name}")
        (DIST_DIR / name).write_text(content, encoding="utf-8")

    print(f"Built GitHub Pages bundle v{version} at {DIST_DIR}")


if __name__ == "__main__":
    main()
