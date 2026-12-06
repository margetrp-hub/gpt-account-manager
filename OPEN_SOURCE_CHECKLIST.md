# 开源发布检查清单

每次提交或发布新版（打 `v*` tag）前，按本清单执行核验。

---

## 1. 应保留的核心文件

- **后端主服务与模块**：`server.py`、`http_handlers.py`、`cpa_client.py`、`refresh_lifecycle_service.py`、各支撑 `.py` 与 `storage/` 模块
- **Token 辅助脚本**：`openai_sentinel_token.cjs`
- **前端界面与静态资源**：`static/`（9 个功能页面与 `static/shared/`、`static/vendor/`）
- **可选 Workers 兼容目录**：`worker/`、`wrangler.jsonc`
- **构建与验证脚本**：`scripts/build_pages.py`、`scripts/build_portable.py`、`scripts/ci-container-smoke.sh`
- **启动与容器配置**：`start.bat`、`start.sh`、`Dockerfile`、`docker-compose.yml`
- **说明与包元数据**：`.env.example`、`.gitignore`、`README.md`、`DEPLOY.md`、`SECURITY.md`、`CHANGELOG.md`、`OPEN_SOURCE_CHECKLIST.md`、`docs/`、`package.json`、`package-lock.json`、`pyproject.toml`、`requirements.txt`

---

## 2. 禁止提交的目录与产物

- 运行数据与缓存：`data/`（仅保留 `data/.keep`）、`.cache/`（仅保留 `.cache/.keep`）
- 构建与验证临时产物：`dist-pages/`、`dist-portable/`、`build/`、`.playwright-cli/`
- 本地依赖与环境：`.ssh/`、`node_modules/`、`output/`、`release/`、`extensions/`
- 杂项与敏感文件：`__pycache__/`、`*.zip`、`*.log`、真实 `.env` 文件

---

## 3. 密钥与敏感信息扫描

推送前执行扫描：

```bash
rg -n "refresh_token|access_token|id_token|Bearer |rt_|eyJ|password" .
```

预期命中**只能**是文档占位符（例如 `eyJ...` / `your-temp-worker.example`）、字段名或测试夹具；任何真实邮箱凭证、JWT、Cloudflare Token、Sub2API Token、CPA management key 与代理密码均不得进入仓库。

---

## 4. 发版前本地校验

```bash
python -m unittest discover -s tests -v
node --test tests/test_*.js tests/test_*.mjs
python scripts/build_pages.py
python -m compileall -q .
```
