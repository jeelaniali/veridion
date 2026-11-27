@echo off
REM Start the Veridion backend on http://localhost:8000
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python
"%PY%" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 %*
