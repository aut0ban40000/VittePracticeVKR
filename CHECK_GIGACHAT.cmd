@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -X utf8 check_gigachat.py
) else (
  py -3.14 -X utf8 check_gigachat.py
)
set "result=%ERRORLEVEL%"
pause
exit /b %result%
