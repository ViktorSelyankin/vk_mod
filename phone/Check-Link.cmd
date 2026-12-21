@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call Runtime.cmd || goto setup
"%VK_PY%" check_link.py
pause
exit /b
:setup
echo Put both files next to Start.cmd in the installed VK Phone folder.
pause
