@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "platform-tools\adb.exe" goto setup
if not exist "tunnel-client-runtime.exe" goto setup
".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
exit /b
:setup
echo Run Install.cmd first. Check README.md.
pause
