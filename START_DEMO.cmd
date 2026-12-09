@echo off
setlocal
cd /d "%~dp0"
py -3.14 -c "import sys; sys.exit(sys.version_info[:3] != (3, 14, 10))"
if errorlevel 1 goto python_missing
if not exist ".venv\Scripts\python.exe" (
  py -3.14 -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info[:3] != (3, 14, 10))"
if errorlevel 1 goto python_missing
".venv\Scripts\python.exe" -c "import django, docx, openpyxl"
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" run_local.py %*
if errorlevel 1 goto failed
exit /b 0

:python_missing
echo Python 3.14.10 with Windows Python Launcher is required.
pause
exit /b 1

:failed
echo Startup stopped. See the diagnostic above or open README.md.
pause
exit /b 1
