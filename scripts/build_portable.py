from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST_PORTABLE = ROOT / "dist-portable"
PYI_DIST = ROOT / "dist"
PYI_BUILD = ROOT / "build"

README_PORTABLE = """GPT 账号管理助手（Windows 免安装便携版）
==========================================

使用方法：
1. 将本压缩包完整解压到一个普通文件夹（不要直接在压缩包内双击）。
2. 双击 gpt-account-manager.exe。
3. 程序会自动在浏览器打开 http://127.0.0.1:8765/（若端口被占用会自动顺延）。
4. 你的所有邮箱、邮件缓存与刷新记录都会保存在当前目录的 data/ 文件夹下，不会上传到任何第三方服务器。

搭配云端版切换使用：
- 打开任意基于本项目部署的 Cloudflare 云端版页面，点击右上角「运行引擎」->「本机便携引擎」，即可在不迁移任何账号的前提下无缝解锁：
  * Gmail / QQ / 163 / Outlook IMAP 兜底收信
  * OpenAI OAuth 协议刷新（可选安装 Node.js 以启用 Sentinel token 辅助）
  * 连接本机 127.0.0.1:8317 CPA 管理端点

可选命令行参数：
  gpt-account-manager.exe --port 8765 --no-browser
"""


def main() -> None:
    for folder in (DIST_PORTABLE, PYI_DIST, PYI_BUILD):
        if folder.exists():
            shutil.rmtree(folder)

    sep = ";" if sys.platform.startswith("win") else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "gpt-account-manager",
        "--add-data",
        f"{ROOT / 'static'}{sep}static",
        "--add-data",
        f"{ROOT / 'package.json'}{sep}.",
        "--add-data",
        f"{ROOT / 'openai_sentinel_token.cjs'}{sep}.",
        "--hidden-import",
        "socks",
        "--hidden-import",
        "storage.account_store",
        "--hidden-import",
        "storage.activity_sqlite_store",
        "--hidden-import",
        "storage.activity_store",
        "--hidden-import",
        "storage.file_lock",
        "--hidden-import",
        "storage.login_job_store",
        "--hidden-import",
        "storage.message_sqlite_store",
        "--hidden-import",
        "storage.message_store",
        "--hidden-import",
        "storage.workspace",
        str(ROOT / "server.py"),
    ]
    subprocess.run(cmd, cwd=str(ROOT), check=True)

    app_dir = PYI_DIST / "gpt-account-manager"
    if not app_dir.exists():
        raise RuntimeError(f"PyInstaller output missing: {app_dir}")

    (app_dir / "使用说明.txt").write_text(README_PORTABLE, encoding="utf-8")
    (app_dir / "data").mkdir(exist_ok=True)
    (app_dir / "data" / ".keep").write_text("", encoding="utf-8")

    DIST_PORTABLE.mkdir(parents=True, exist_ok=True)
    zip_path = DIST_PORTABLE / "gpt-account-manager-win-x64.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(app_dir.rglob("*")):
            if file_path.is_file():
                arcname = Path("gpt-account-manager") / file_path.relative_to(app_dir)
                zf.write(file_path, arcname)

    print(f"Built portable archive: {zip_path} ({zip_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
