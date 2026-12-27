@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv || exit /b 1
)
".venv\Scripts\python.exe" -m pip install -e ".[voice]" || exit /b 1
if not defined PRONTUS_HOME set "PRONTUS_HOME=%~dp0.venv\data"
if exist "%PRONTUS_HOME%\config.toml" (
    call prontus.cmd voice-setup || exit /b 1
) else (
    call prontus.cmd init --planner none || exit /b 1
    call prontus.cmd language both || exit /b 1
)
call prontus.cmd app --no-open || exit /b 1
call prontus.cmd doctor || exit /b 1
echo Ready. Double-click prontus.cmd to start.
