@echo off
setlocal
if not defined PRONTUS_HOME set "PRONTUS_HOME=%~dp0.venv\data"
if "%~1"=="" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" -X utf8 -m prontus up
) else (
    "%~dp0.venv\Scripts\python.exe" -X utf8 -m prontus %*
)
