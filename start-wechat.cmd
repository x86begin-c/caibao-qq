@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
if not exist "runtime\python.exe" (
 echo 请下载并解压财宝 Windows x64 完整包后再启动微信助手。
 if not "%CAIBAO_NO_PAUSE%"=="1" pause
 exit /b 1
)
set "mode="
if /I "%~1"=="--check" set "mode=--check"
if /I "%~1"=="--diagnostic" set "mode=--diagnostic"
"runtime\python.exe" -I -B -X utf8 "scripts\wechat_desktop.py" %mode%
set "rc=%ERRORLEVEL%"
if not "%CAIBAO_NO_PAUSE%"=="1" pause
exit /b %rc%
