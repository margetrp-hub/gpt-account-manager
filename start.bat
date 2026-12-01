@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if %errorlevel%==0 (
  echo Starting GPT Account Manager ^(Personal^) at http://127.0.0.1:8765
  python server.py
  goto :end
)

where py >nul 2>nul
if %errorlevel%==0 (
  echo Starting GPT Account Manager ^(Personal^) at http://127.0.0.1:8765
  py -3 server.py
  goto :end
)

echo Python 3.10+ not found. Please install Python from https://www.python.org/
exit /b 1

:end
endlocal
