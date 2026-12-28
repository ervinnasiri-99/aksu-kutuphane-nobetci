#Requires -RunAsAdministrator
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern("^PC-0[1-8]$")]
    [string]$PcId,
    [Parameter(Mandatory = $true)]
    [string]$ServerUrl,
    [string]$AgentSecret = "aksu-agent-shared-key-2026",
    [string]$EmergencyPin = "2026"
)

$ErrorActionPreference = "Stop"
$InstallDir = "C:\Program Files\AksuKutuphane\client-agent"
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
New-Item -ItemType Directory -Path "C:\ProgramData\AksuKutuphane" -Force | Out-Null

Copy-Item -Path "$PSScriptRoot\*" -Destination $InstallDir -Recurse -Force
Set-Location $InstallDir
if (-not (Test-Path ".venv\Scripts\python.exe")) { python -m venv .venv }
& ".venv\Scripts\pip.exe" install -r requirements.txt

[Environment]::SetEnvironmentVariable("AKSU_PC_ID", $PcId, "Machine")
[Environment]::SetEnvironmentVariable("AKSU_SERVER", $ServerUrl, "Machine")
# Gizli anahtar ve acil PIN artik genel ortam degiskeninde tutulmaz (Ogrenci hesabi okuyamaz)
[Environment]::SetEnvironmentVariable("AKSU_AGENT_SECRET", $null, "Machine")
[Environment]::SetEnvironmentVariable("AKSU_EMERGENCY_PIN", $null, "Machine")
[Environment]::SetEnvironmentVariable("AKSU_ALLOW_INSECURE", "1", "Machine")
[Environment]::SetEnvironmentVariable("AKSU_ALLOW_CLEANUP", "1", "Machine")

# PBKDF2-SHA256 (120.000 iterasyon) ile Acil PIN ozeti uret ve ACL korumali secret.json'a yaz
$saltBytes = New-Object byte[] 16
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($saltBytes)
$pbkdf2 = New-Object System.Security.Cryptography.Rfc2898DeriveBytes(
    $EmergencyPin, $saltBytes, 120000, [System.Security.Cryptography.HashAlgorithmName]::SHA256
)
$dkHex = ([System.BitConverter]::ToString($pbkdf2.GetBytes(32)) -replace '-', '').ToLowerInvariant()
$saltHex = ([System.BitConverter]::ToString($saltBytes) -replace '-', '').ToLowerInvariant()
$pinHash = "pbkdf2_sha256`$$saltHex`$$dkHex"

$DataDir = "C:\ProgramData\AksuKutuphane"
$SecretFile = Join-Path $DataDir "secret.json"
@{
    agent_secret = $AgentSecret
    emergency_pin_hash = $pinHash
} | ConvertTo-Json | Set-Content -Path $SecretFile -Encoding UTF8

# C:\ProgramData\AksuKutuphane klasorunu ve secret.json dosyasini yalnizca SYSTEM + Administrators erisimine kilitle
# (Standart Ogrenci kullanicisi secret.json okuyamaz ve clean_exit.flag olusturup Watchdog'u durduramaz)
icacls.exe $DataDir /inheritance:r /grant "SYSTEM:(OI)(CI)F" /grant "Administrators:(OI)(CI)F" | Out-Null
icacls.exe $SecretFile /inheritance:r /grant "SYSTEM:F" /grant "Administrators:F" | Out-Null

$usbReg = "HKLM:\SYSTEM\CurrentControlSet\Control\StorageDevicePolicies"
New-Item -Path $usbReg -Force | Out-Null
Set-ItemProperty -Path $usbReg -Name "WriteProtect" -Value 1 -Type DWord

$Action = New-ScheduledTaskAction -Execute "$InstallDir\.venv\Scripts\pythonw.exe" -Argument "$InstallDir\service\watchdog_service.py" -WorkingDirectory $InstallDir
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Principal = New-ScheduledTaskPrincipal -GroupId "BUILTIN\Users" -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "AksuKutuphaneWatchdog" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null

Write-Host "Kurulum tamamlandı ($PcId -> $ServerUrl)!" -ForegroundColor Green
