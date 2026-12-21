@echo off
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "VK_PY=%~dp0.venv\Scripts\python.exe"
if not exist "%~dp0.vk-conda\python.exe" goto check
set "CONDA_PREFIX=%~dp0.vk-conda"
set "VK_PY=%CONDA_PREFIX%\python.exe"
set "PATH=%CONDA_PREFIX%;%CONDA_PREFIX%\Library\bin;%CONDA_PREFIX%\Scripts;%PATH%"
:check
if not exist "%VK_PY%" exit /b 1
exit /b 0
