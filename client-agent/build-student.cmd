@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --windowed --onedir --distpath dist\student --workpath build\student --name AksuOgrenci --log-level WARN launch_student.py
if errorlevel 1 exit /b %errorlevel%
copy /Y "Alti-Masa-Kontrol.html" "dist\student\AksuOgrenci\Alti-Masa-Kontrol.html" >nul
exit /b %errorlevel%
