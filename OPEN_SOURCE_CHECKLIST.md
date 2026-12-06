# 开源发布检查清单

推送到 GitHub 前，按这个清单过一遍。

## 应该保留

- `server.py`、`http_handlers.py` 及后端 Python 模块
- `openai_sentinel_token.cjs`
- `static/`（9 个前端页面与共享静态资源）
- `scripts/build_pages.py`、`scripts/build_portable.py`、`scripts/ci-container-smoke.sh`
- `worker/`、`wrangler.jsonc`、`docs/`
- `start.bat`、`start.sh`、`Dockerfile`、`docker-compose.yml`
- `.env.example`、`.gitignore`、`README.md`、`DEPLOY.md`、`SECURITY.md`、`CHANGELOG.md`
- `package.json`、`package-lock.json`、`pyproject.toml`、`requirements.txt`

## 不应该提交

- `data/`（最多保留 `data/.keep`）
- `.cache/`（最多保留 `.cache/.keep`）
- `dist-pages/`、`dist-portable/`、`build/`、`.playwright-cli/`
- `.ssh/`、`node_modules/`、`output/`、`release/`、`extensions/`
- `__pycache__/`、`*.zip`、`*.log`、真实 `.env` 文件

## 密钥扫描

推送前扫描：

```bash
rg -n "refresh_token|access_token|id_token|Bearer |rt_|eyJ|password" .
```

预期命中只应该是占位符、字段名、测试夹具或文档示例。真实邮箱凭证、JWT、CPA management key 和代理密码都不得进入仓库。
