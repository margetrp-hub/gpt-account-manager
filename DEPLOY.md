# 个人运行与部署说明

从 `2.0.0` 起，本项目只保留个人单机 / Docker 运行方式，不再提供多人站长后台、`nginx` / `systemd` 自动升级服务或公共池配置。完整多租户运营版代码保留在 Git tag `legacy/v1.3.6`。

## 1. 本机运行（Windows / macOS / Linux）

前置要求：

- Python 3.10+（核心收信、查码、订阅管理、CPA 仓管与仪表盘**无需任何第三方 Python 包**）
- 可选：Node.js + `npm install --omit=dev`（仅在使用“凭证刷新”页面生成 OpenAI Sentinel token 时需要）
- 可选：`pip install PySocks`（仅在使用 `socks4://` / `socks5://` 代理时需要）

启动：

- Windows：双击 `start.bat` 或运行 `python server.py`
- macOS / Linux：运行 `./start.sh` 或 `python3 server.py`

访问地址：

```text
http://127.0.0.1:8765/
http://127.0.0.1:8765/mailboxes.html
http://127.0.0.1:8765/accounts.html
http://127.0.0.1:8765/warehouse.html
http://127.0.0.1:8765/refresh.html
http://127.0.0.1:8765/converter.html
http://127.0.0.1:8765/dashboard.html
```

健康检查：`GET http://127.0.0.1:8765/healthz` 返回 `{"ok": true, "mode": "personal", ...}`。

## 2. Docker Compose 一键运行

无需创建 `.env` 即可直接启动：

```bash
git clone https://github.com/margetrp-hub/gpt-account-manager.git
cd gpt-account-manager
docker compose up -d --build
```

容器默认只监听本机 `127.0.0.1:8765`，并将个人数据持久化到当前目录的 `./data` 与 `./.cache`。

升级：

```bash
git pull --ff-only origin main
docker compose up -d --build --force-recreate
```

## 3. GitHub Pages 静态站点

仓库已内置 `.github/workflows/pages.yml` 与 `scripts/build_pages.py`：

- 推送到 `main` 后会自动构建纯静态主页 `index.html` 与纯浏览器离线 `converter.html`。
- 本地预构建命令：`python scripts/build_pages.py`（输出在已忽略的 `dist-pages/` 目录）。

## 4. 导入格式

临时邮箱：

```text
邮箱----JWT----分类(可选)
```

Microsoft / Outlook 邮箱：

```text
email----password----client_id----refresh_token----分类(可选)
```
