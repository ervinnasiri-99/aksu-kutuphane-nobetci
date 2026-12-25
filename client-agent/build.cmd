@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --windowed --onedir --name AksuOgrenci --log-level WARN launch.py
exit /b %errorlevel%
