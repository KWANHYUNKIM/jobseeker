@echo off
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
catch_capture\.venv\Scripts\python.exe -B salary_lab\main.py build || exit /b 1
curl.exe -fsS http://127.0.0.1:8775/ -o NUL && exit /b 0
catch_capture\.venv\Scripts\python.exe -B -u salary_lab\main.py serve
