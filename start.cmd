@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if "%~1"=="" if exist "%~dp0runtime\python.exe" "%~dp0start-windows.cmd"
if /i "%~1"=="native" goto native
set "QQ_ARGS="
if /i "%~1"=="qq" goto hosted
docker compose version >nul 2>nul
if errorlevel 1 goto native
docker info >nul 2>nul
if errorlevel 1 goto native
goto compose
:hosted
docker compose version >nul 2>nul
if errorlevel 1 goto dockerrequired
docker info >nul 2>nul
if errorlevel 1 goto dockerrequired
set "CAIBAO_QQ_COUNT=1"
set "QQ_ARGS=-f compose.yaml -f compose.qq.yaml"
if "%~2"=="" goto image
if "%~2"=="1" goto image
if "%~2"=="2" goto two
if "%~2"=="3" goto three
echo [Caibao] Usage: start.cmd qq [1^|2^|3]
exit /b 2
:two
set "CAIBAO_QQ_COUNT=2"
set "QQ_ARGS=%QQ_ARGS% --profile qq2"
goto image
:three
set "CAIBAO_QQ_COUNT=3"
set "QQ_ARGS=%QQ_ARGS% --profile qq2 --profile qq3"
:image
set "QQ_IMAGE="
for /f "delims=" %%I in ('docker compose %QQ_ARGS% config --images qq1') do if not "%%I"=="caibao-console:local" set "QQ_IMAGE=%%I"
if not defined QQ_IMAGE goto noimage
docker image inspect "%QQ_IMAGE%" >nul 2>nul
if errorlevel 1 goto noimage
:compose
if defined COMPOSE_PROJECT_NAME goto runcompose
if exist .env findstr /i /r "^[ ]*COMPOSE_PROJECT_NAME[ ]*= ^[ ]*export[ ]*COMPOSE_PROJECT_NAME[ ]*=" .env >nul 2>nul && goto runcompose
docker volume inspect caibao_console_data >nul 2>nul
if not errorlevel 1 goto runcompose
for /f "delims=" %%P in ('docker volume ls --filter "label=com.docker.compose.project=yunqiao" --format "{{.Name}}" 2^>nul') do if "%%P"=="yunqiao_console_data" set "COMPOSE_PROJECT_NAME=yunqiao"
if defined COMPOSE_PROJECT_NAME echo [Caibao] Reusing the previous installation and its data volumes.
:runcompose
echo [Caibao] Starting Docker Compose...
docker compose %QQ_ARGS% up -d --build --wait
if errorlevel 1 goto error
echo [Caibao] Service ready. Open the published local port below.
docker compose %QQ_ARGS% port console 3000
docker compose %QQ_ARGS% exec -T console python -c "from pathlib import Path; p=Path('/app/data/setup-code'); print('One-time setup code: '+p.read_text().strip() if p.exists() else 'Sign in using your existing administrator account.')"
if not defined PORT set PORT=3000
if not exist .env start "" "http://127.0.0.1:%PORT%/"
pause
exit /b 0
:native
echo [Caibao] Native mode requires Python 3.11+ and built web assets or Node.js 22.12+.
where py >nul 2>nul
if errorlevel 1 goto python
py -3 scripts\start.py
if errorlevel 1 goto error
exit /b 0
:python
python scripts\start.py
if errorlevel 1 goto error
exit /b 0
:dockerrequired
echo [财宝] 服务器 QQ 模式需要 Docker Desktop 的 Linux 容器和 Compose v2。
goto error
:noimage
echo [财宝] 本机没有指定的 NapCat-Docker 镜像，未改动现有服务。请先导入获许可的镜像。
echo [财宝] 请查看 docs\server-qq.md，由部署人员设置 NAPCAT_IMAGE。
:error
echo [Caibao] Could not start. See the preceding error and README.md.
pause
exit /b 1
