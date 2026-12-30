@echo off
cd /d "%~dp0"
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import flask,pymysql,cryptography" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check
  if errorlevel 1 goto fail
)
if not exist bookstore.local.json (
  ".venv\Scripts\python.exe" setup_db.py
  if errorlevel 1 goto fail
)
set BOOKSTORE_OPEN_BROWSER=1
".venv\Scripts\python.exe" app.py
:fail
pause
