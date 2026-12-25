#Requires -Version 5.1
<#
.SYNOPSIS
  Windows 11 Nöbetçi PC için tek-dosya masaüstü uygulaması (AksuKutuphaneNobetci.exe) derler.
  WebView2 (pywebview) + gömülü FastAPI sunucusu + LUMOS arayüzü tek .exe içine paketlenir.
#>
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path "server\.venv\Scripts\python.exe")) {
    python -m venv server\.venv
}
& "server\.venv\Scripts\pip.exe" install -r server\requirements.txt pywebview pyinstaller

& "server\.venv\Scripts\pyinstaller.exe" `
    --noconfirm --onefile --windowed `
    --name "AksuKutuphaneNobetci" `
    --add-data "admin-ui;admin-ui" `
    --paths "server" `
    desktop-app\launcher.py

Write-Host "`nDerleme tamamlandı: dist\AksuKutuphaneNobetci.exe" -ForegroundColor Green
