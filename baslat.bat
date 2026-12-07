@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul || (echo Python bulunamadi. https://www.python.org/downloads/ adresinden kurun ve "Add to PATH" kutusunu isaretleyin. & pause & exit /b 1)
if not exist .venv (
  echo Ilk calistirma: kurulum yapiliyor...
  python -m venv .venv
  .venv\Scripts\python -m pip install -q -r requirements.txt
)
.venv\Scripts\python run.py
pause
