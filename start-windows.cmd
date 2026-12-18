@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
chcp 65001 >nul
if exist "%~dp0runtime\python.exe" goto portable
where py.exe >nul 2>nul
if errorlevel 1 goto system
py.exe -3 -X utf8 scripts\start.py --windows %*
goto result
:system
where python.exe >nul 2>nul
if errorlevel 1 goto missing
python.exe -X utf8 scripts\start.py --windows %*
goto result
:portable
"%~dp0runtime\python.exe" -I -B -X utf8 "%~dp0scripts\start.py" --windows %*
:result
if errorlevel 1 goto failed
exit /b 0
:missing
echo [财宝] 请下载 Windows x64 完整运行包，解压后双击启动财宝.cmd。源码版需要 Python 3.11 以上版本。
:failed
echo [财宝] 启动未完成，详情见上方提示或 docs\windows.txt。
if not "%CAIBAO_NO_PAUSE%"=="1" pause
exit /b 1
