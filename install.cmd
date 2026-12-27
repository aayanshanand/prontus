@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv || exit /b 1
)
".venv\Scripts\python.exe" -m pip install -e . || exit /b 1
call prontus.cmd init --planner none || exit /b 1
call prontus.cmd doctor || exit /b 1
echo Ready. Double-click prontus.cmd to start.
