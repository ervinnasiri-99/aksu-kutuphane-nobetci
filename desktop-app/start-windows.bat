@echo off
title Aksu Ucak Bakim Teknolojileri MTAL - Kutuphane Nobetci
cd /d "%~dp0\.."
if not exist "server\.venv\Scripts\python.exe" (
    echo [1/2] Python ortami hazirlaniyor...
    python -m venv server\.venv
    server\.venv\Scripts\pip.exe install -r server\requirements.txt pywebview
)
echo [2/2] Masaustu uygulamasi baslatiliyor...
start "" /B server\.venv\Scripts\pythonw.exe desktop-app\launcher.py
