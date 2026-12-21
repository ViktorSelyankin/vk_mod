@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call Runtime.cmd || goto setup
if not exist "platform-tools\adb.exe" goto setup
if not exist "tunnel-client-runtime.exe" goto setup
"%VK_PY%" app.py
if errorlevel 1 pause
exit /b
:setup
echo Run Install.cmd first. Check README.md.
pause
