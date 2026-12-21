@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "CONDA_BIN="
if defined CONDA_EXE if exist "%CONDA_EXE%" set "CONDA_BIN=%CONDA_EXE%"
for %%D in ("%USERPROFILE%\miniconda3" "%LOCALAPPDATA%\miniconda3" "%ProgramData%\miniconda3" "C:\miniconda3") do if not defined CONDA_BIN if exist "%%~D\Scripts\conda.exe" set "CONDA_BIN=%%~D\Scripts\conda.exe"
if not defined CONDA_BIN for %%C in (conda.exe) do set "CONDA_BIN=%%~$PATH:C"
if defined CONDA_BIN goto conda
if exist ".vk-conda\python.exe" goto ready
where py.exe >nul 2>nul || goto missing
py -3.12 -m venv .venv || goto fail
goto ready
:conda
if exist ".vk-conda\python.exe" goto ready
"%CONDA_BIN%" create --yes --override-channels --channel https://conda.anaconda.org/conda-forge --prefix "%CD%\.vk-conda" python=3.12 pip || goto fail
:ready
call Runtime.cmd || goto fail
"%VK_PY%" -m pip install mcp==1.30.0 || goto fail
"%VK_PY%" test_phone.py || goto fail
"%VK_PY%" install_tools.py || goto fail
echo Ready. Run Start.cmd
pause
exit /b 0
:missing
echo Please run Install.cmd from the Miniconda Prompt.
:fail
echo Installation failed. See README.md
pause
exit /b 1
