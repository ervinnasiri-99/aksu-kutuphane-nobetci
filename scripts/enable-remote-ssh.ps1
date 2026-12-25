#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Windows 11 yerleşik OpenSSH Server'ı açar, güvenlik duvarında 22 portunu açar,
  varsayılan kabuğu PowerShell yapar ve yönetim bilgisayarının SSH açık anahtarını ekler.
#>
param(
    [string]$DeployUrl = "http://192.168.1.120:8090"
)

$ErrorActionPreference = "Continue"
Write-Host "=== Aksu Kütüphane — Uzaktan SSH Yönetim Kurulumu ===" -ForegroundColor Cyan

# 1. OpenSSH Server kur (yoksa) ve otomatik başlat
$cap = Get-WindowsCapability -Online | Where-Object Name -like 'OpenSSH.Server*'
if ($cap -and $cap.State -ne 'Installed') {
    Write-Host "[1/4] OpenSSH.Server yükleniyor..."
    Add-WindowsCapability -Online -Name $cap.Name | Out-Null
}
Start-Service sshd -ErrorAction SilentlyContinue
Set-Service -Name sshd -StartupType Automatic

# 2. Güvenlik duvarı kuralı (TCP 22)
Write-Host "[2/4] Güvenlik duvarı (TCP 22) açılıyor..."
if (-not (Get-NetFirewallRule -Name "Aksu-SSH-In" -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name "Aksu-SSH-In" -DisplayName "Aksu Kutuphane SSH" -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 | Out-Null
}

# 3. Varsayılan SSH kabuğunu PowerShell yap
Write-Host "[3/4] Varsayılan SSH kabuğu PowerShell olarak ayarlanıyor..."
New-ItemProperty -Path "HKLM:\SOFTWARE\OpenSSH" -Name DefaultShell -Value "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" -PropertyType String -Force | Out-Null

# 4. Yönetim makinesinin açık anahtarını administrators_authorized_keys içine ekle
Write-Host "[4/4] Yönetim SSH anahtarı ekleniyor..."
$keyPath = "C:\ProgramData\ssh\administrators_authorized_keys"
New-Item -ItemType Directory -Path "C:\ProgramData\ssh" -Force | Out-Null
try {
    $pubKey = (Invoke-WebRequest -Uri "$DeployUrl/fleet_key.pub" -UseBasicParsing).Content.Trim()
    if ($pubKey) {
        if (-not (Test-Path $keyPath) -or -not ((Get-Content $keyPath -Raw) -like "*$pubKey*")) {
            Add-Content -Path $keyPath -Value $pubKey -Encoding ASCII
        }
        icacls.exe $keyPath /inheritance:r /grant "Administrators:F" /grant "SYSTEM:F" | Out-Null
    }
} catch {
    Write-Warning "SSH açık anahtarı indirilemedi ($DeployUrl/fleet_key.pub): $_"
}

Restart-Service sshd -ErrorAction SilentlyContinue
$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -like '192.168.*' } | Select-Object -First 1).IPAddress
Write-Host "TAMAM! Bu PC ($env:COMPUTERNAME / $ip) artık uzaktan yönetime hazır." -ForegroundColor Green
