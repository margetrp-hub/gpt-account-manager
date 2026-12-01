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
    return str(pkg.get("version") or "2.0.0").strip()


def build_converter_html(version: str) -> str:
    raw = (STATIC_DIR / "converter.html").read_text(encoding="utf-8")
    html_text = raw.replace("{{APP_VERSION}}", version)
    html_text = html_text.replace('href="/favicon.svg"', 'href="./favicon.svg"')
    html_text = html_text.replace(f'href="/forge-theme.css?v={version}"', f'href="./forge-theme.css?v={version}"')
    html_text = html_text.replace(f'src="/i18n.js?v={version}"', f'src="./i18n.js?v={version}"')
    html_text = re.sub(
        r'\s*<script src="/shared/app-shell\.js\?v=[^"]*" defer></script>\s*',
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
    cards = [
        ("收件箱 & 查码", "Outlook（Graph 优先 / IMAP）、临时邮箱、163/QQ/Gmail/Yahoo 一键收信与 6 位验证码提取。"),
        ("邮箱资产管理", "批量导入、分组筛选、活跃度统计、TXT/JSON 导出与本地备份恢复。"),
        ("订阅状态核验", "统一整理 FREE / PLUS / PRO / 封禁状态，并支持在线核验。"),
        ("CPA 仓管", "直连个人 CLIProxyAPI / CPA 管理端点，扫描 401/失效凭证并快速修复。"),
        ("OAuth 凭证刷新", "本地协议刷新 OpenAI OAuth 凭证，并支持长效手机接码池。"),
        ("Session 转换器", "纯前端解析并转换 sub2api、CPA、Cockpit、9router、AxonHub、Codex-Manager 格式。"),
        ("风险仪表盘", "汇总封禁邮件趋势、缓存邮件规模、邮箱资产与刷新结果。"),
    ]
    cards_html = "\n".join(
        f'<article class="card"><h3>{title}</h3><p>{desc}</p></article>'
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
  <title>GPT账号管理助手 v{version} · 个人轻量版</title>
  <link rel="icon" href="./favicon.svg" type="image/svg+xml" sizes="any">
  <link rel="stylesheet" href="./forge-theme.css?v={version}">
  <style>
    :root {{
      --bg: #eef5ff;
      --surface: rgba(255, 255, 255, 0.88);
      --line: rgba(125, 155, 198, 0.28);
      --text: #16233a;
      --muted: #596b88;
      --accent: #2563eb;
      --accent-soft: #e6f0ff;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Inter", "PingFang SC", "Noto Sans SC", system-ui, sans-serif;
      color: var(--text);
      background: linear-gradient(145deg, #dfeeff 0%, #f5f9ff 50%, #f1edff 100%);
      line-height: 1.6;
    }}
    .wrap {{
      width: min(1120px, calc(100vw - 32px));
      margin: 0 auto;
      padding: 28px 0 56px;
    }}
    .hero, .section {{
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 26px 28px;
      margin-bottom: 20px;
      backdrop-filter: blur(12px);
    }}
    .badge {{
      display: inline-block;
      padding: 4px 10px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
      font-size: 13px;
      font-weight: 600;
    }}
    h1 {{ margin: 12px 0 8px; font-size: clamp(26px, 4vw, 36px); line-height: 1.2; }}
    h2 {{ margin: 0 0 12px; font-size: 20px; }}
    p {{ margin: 0 0 12px; color: var(--muted); }}
    .cta-row {{ display: flex; flex-wrap: wrap; gap: 12px; margin-top: 18px; }}
    .btn {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 11px 18px;
      border-radius: 10px;
      text-decoration: none;
      font-weight: 600;
      border: 1px solid var(--line);
      color: var(--text);
      background: #fff;
    }}
    .btn.primary {{
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 14px;
    }}
    .card {{
      background: rgba(255, 255, 255, 0.8);
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 16px;
    }}
    .card h3 {{ margin: 0 0 6px; font-size: 16px; }}
    .card p {{ margin: 0; font-size: 14px; }}
    pre {{
      margin: 10px 0 0;
      padding: 14px 16px;
      border-radius: 10px;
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
      background: #fff;
      border: 1px solid var(--line);
      border-radius: 10px;
      overflow: hidden;
    }}
    .shot img {{ width: 100%; display: block; }}
    .shot figcaption {{ padding: 8px 12px; font-size: 12px; color: var(--muted); }}
  </style>
</head>
<body>
  <main class="wrap">
    <section class="hero">
      <span class="badge">个人轻量版 v{version} · 无站长后台 · 零服务器费用</span>
      <h1>GPT 账号管理助手</h1>
      <p>专注于个人自用的 GPT 账号与邮箱工作台：去掉了站长后台、公共池、自动升级代理与鉴权配置，所有数据只留在你自己的电脑或浏览器里。</p>
      <div class="cta-row">
        <a class="btn primary" href="./converter.html">在线使用 Session 转换器（纯浏览器离线）</a>
        <a class="btn" href="{REPO_URL}/releases" target="_blank" rel="noreferrer">下载个人完整版（Releases）</a>
        <a class="btn" href="{REPO_URL}" target="_blank" rel="noreferrer">查看 GitHub 源码</a>
      </div>
    </section>

    <section class="section">
      <h2>为什么采用「GitHub Pages 在线工具 + 本机 0 元完整版」？</h2>
      <p>GitHub Pages 可以免费托管纯静态页面（如上方 <strong>Session 转换器</strong>，数据完全不出浏览器）；而完整的收信查码（IMAP/POP3 需要原生 TCP/TLS）、微软 OAuth 刷新（受浏览器 CORS 限制）和本地 CPA 仓管（常访问 <code>127.0.0.1:8317</code>）需要本机或单容器转发，因此推荐拉取仓库后在本机一键启动完整版。</p>
      <pre># Windows（双击 start.bat 或执行）
git clone {REPO_URL}.git
cd gpt-account-manager
start.bat

# macOS / Linux
./start.sh

# 或者使用 Docker（无需任何必填环境变量）
docker compose up -d</pre>
    </section>

    <section class="section">
      <h2>7 大个人核心功能</h2>
      <div class="grid">
        {cards_html}
      </div>
    </section>

    <section class="section">
      <h2>界面预览</h2>
      <div class="shots">
        {shots_html}
      </div>
    </section>
  </main>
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

    screenshots_src = DOCS_DIR / "screenshots"
    screenshots_dst = DIST_DIR / "screenshots"
    copied_shots: list[str] = []
    if screenshots_src.exists():
        screenshots_dst.mkdir(parents=True, exist_ok=True)
        for png in sorted(screenshots_src.glob("*.png")):
            shutil.copy2(png, screenshots_dst / png.name)
            copied_shots.append(png.name)

    converter_html = build_converter_html(version)
    index_html = build_index_html(version, copied_shots)
    for name, content in (("converter.html", converter_html), ("index.html", index_html)):
        if "{{APP_VERSION}}" in content:
            raise RuntimeError(f"Unreplaced template placeholder in {name}")
        (DIST_DIR / name).write_text(content, encoding="utf-8")

    print(f"Built GitHub Pages bundle v{version} at {DIST_DIR}")


if __name__ == "__main__":
    main()
