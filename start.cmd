@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if /i "%~1"=="native" goto native
docker compose version >nul 2>nul
if errorlevel 1 goto native
docker info >nul 2>nul
if errorlevel 1 goto native
echo [Yunqiao] Starting Docker Compose...
docker compose up -d --build --wait
if errorlevel 1 goto error
echo [Yunqiao] Service ready. Open the published local port below.
docker compose port console 3000
docker compose exec -T console python -c "from pathlib import Path; p=Path('/app/data/setup-code'); print('One-time setup code: '+p.read_text().strip() if p.exists() else 'Sign in using your existing administrator account.')"
if not defined PORT set PORT=3000
if not exist .env start "" "http://127.0.0.1:%PORT%/"
pause
exit /b 0
:native
echo [Yunqiao] Native mode requires Python 3.11+ and built web assets or Node.js 22.12+.
where py >nul 2>nul
if errorlevel 1 goto python
py -3 scripts\start.py
if errorlevel 1 goto error
exit /b 0
:python
python scripts\start.py
if errorlevel 1 goto error
exit /b 0
:error
echo [Yunqiao] Could not start. See the preceding error and README.md.
pause
exit /b 1
