@echo off
setlocal
cd /d "%~dp0" || exit /b 1
rem Temporary VK Phone settings for networks that drop long HTTP waits.
set "CONTROL_PLANE_POLL_TIMEOUT=15s"
set "CONTROL_PLANE_INITIAL_POLL_TIMEOUT=10s"
set "CONTROL_PLANE_POLL_DEADLINE_GUARDRAIL=25s"
echo VK Phone network test: wait 15s, first wait 10s, deadline 40s.
echo To restore normal settings, end the session and run Start.cmd.
call "%~dp0Start.cmd"
exit /b %errorlevel%
