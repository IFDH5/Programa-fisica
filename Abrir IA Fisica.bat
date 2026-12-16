@echo off
setlocal
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0chat_fisica.py"
) else (
    python "%~dp0chat_fisica.py"
)
if errorlevel 1 pause
