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
[Environment]::SetEnvironmentVariable("AKSU_AGENT_SECRET", $AgentSecret, "Machine")
[Environment]::SetEnvironmentVariable("AKSU_EMERGENCY_PIN", $EmergencyPin, "Machine")
[Environment]::SetEnvironmentVariable("AKSU_ALLOW_INSECURE", "1", "Machine")

$usbReg = "HKLM:\SYSTEM\CurrentControlSet\Control\StorageDevicePolicies"
New-Item -Path $usbReg -Force | Out-Null
Set-ItemProperty -Path $usbReg -Name "WriteProtect" -Value 1 -Type DWord

$Action = New-ScheduledTaskAction -Execute "$InstallDir\.venv\Scripts\pythonw.exe" -Argument "$InstallDir\service\watchdog_service.py" -WorkingDirectory $InstallDir
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Principal = New-ScheduledTaskPrincipal -GroupId "BUILTIN\Users" -RunLevel Highest
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "AksuKutuphaneWatchdog" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings -Force | Out-Null

Write-Host "Kurulum tamamlandı ($PcId -> $ServerUrl)!" -ForegroundColor Green
