@echo off
cd /d "%~dp0"
py -3.12 -m venv .venv || goto fail
".venv\Scripts\python.exe" -m pip install mcp==1.30.0 || goto fail
".venv\Scripts\python.exe" install_tools.py || goto fail
echo Ready. Run Start.cmd
pause
exit /b
:fail
echo Installation failed. See README.md
pause
