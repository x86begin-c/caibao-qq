@echo off
if not exist "%~dp0runtime\python.exe" goto docker
if "%~1"=="" "%~dp0start-windows.cmd"
if "%~1"=="1" "%~dp0start-windows.cmd" --slots 1
if "%~1"=="2" "%~dp0start-windows.cmd" --slots 2
if "%~1"=="3" "%~dp0start-windows.cmd" --slots 3
echo [Caibao] Usage: start-qq.cmd [1^|2^|3]
exit /b 2
:docker
call "%~dp0start.cmd" qq %*
exit /b %errorlevel%
