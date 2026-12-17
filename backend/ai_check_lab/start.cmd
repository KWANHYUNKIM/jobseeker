@echo off
setlocal
cd /d "%~dp0" || exit /b 1
"..\..\catch_capture\.venv\Scripts\python.exe" -B deploy.py
exit /b %errorlevel%
