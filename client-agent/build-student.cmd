@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --windowed --onedir --distpath dist\student --workpath build\student --name AksuOgrenci --log-level WARN launch_student.py
exit /b %errorlevel%
